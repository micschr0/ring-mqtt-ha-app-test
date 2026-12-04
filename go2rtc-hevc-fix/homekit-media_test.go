package homekit

import (
	"bufio"
	"crypto/ed25519"
	"io"
	"net"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/AlexxIT/go2rtc/internal/app"
	srtp2 "github.com/AlexxIT/go2rtc/internal/srtp"
	"github.com/AlexxIT/go2rtc/internal/streams"
	"github.com/AlexxIT/go2rtc/pkg/core"
	"github.com/AlexxIT/go2rtc/pkg/hap"
	"github.com/AlexxIT/go2rtc/pkg/hap/camera"
	"github.com/AlexxIT/go2rtc/pkg/hap/tlv8"
	"github.com/AlexxIT/go2rtc/pkg/homekit"
	"github.com/AlexxIT/go2rtc/pkg/srtp"
	"github.com/pion/rtp"
	pionsrtp "github.com/pion/srtp/v3"
)

type syntheticProducer struct{ core.Connection }

func (*syntheticProducer) Start() error { return nil }

func TestUnpairStopsAnAlreadySendingSRTPConsumer(t *testing.T) {
	previous := app.ConfigPath
	t.Cleanup(func() { app.ConfigPath = previous })
	app.ConfigPath = filepath.Join(t.TempDir(), "go2rtc.yaml")
	if err := os.WriteFile(app.ConfigPath, []byte("homekit:\n  camera:\n    pin: \"41293579\"\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	side, err := net.Dial("tcp", listener.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer side.Close()
	raw, err := listener.Accept()
	if err != nil {
		t.Fatal(err)
	}
	defer raw.Close()
	controller, err := hap.NewConn(raw, bufio.NewReadWriter(bufio.NewReader(raw), bufio.NewWriter(raw)), make([]byte, 32), false)
	if err != nil {
		t.Fatal(err)
	}

	receiver, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	defer receiver.Close()
	mediaServer := srtp.NewServer("127.0.0.1:0")
	previousSRTP := srtp2.Server
	srtp2.Server = mediaServer
	t.Cleanup(func() { srtp2.Server = previousSRTP })
	stream, err := streams.New("camera")
	if err != nil {
		t.Fatal(err)
	}
	defer streams.Delete("camera")
	codec := &core.Codec{Name: core.CodecOpus, ClockRate: 24000, Channels: 1, PayloadType: 110}
	media := &core.Media{Kind: core.KindAudio, Direction: core.DirectionRecvonly, Codecs: []*core.Codec{codec}}
	track := core.NewReceiver(media, codec)
	producer := &syntheticProducer{core.Connection{Medias: []*core.Media{media}, Receivers: []*core.Receiver{track}}}
	stream.AddProducer(producer)
	defer stream.RemoveProducer(producer)

	public, _, _ := ed25519.GenerateKey(nil)
	hapServer := &server{
		stream:    "camera",
		accessory: camera.NewAccessory("Synthetic", "Camera", "Camera", "1", "1"),
		pairings:  []string{encodePairing("admin", string(public), hap.PermissionAdmin), encodePairing("viewer", string(public), hap.PermissionUser)},
		sessions:  map[*hap.Conn]string{},
	}
	if !hapServer.trackController(controller, "viewer", public) {
		t.Fatal("could not register paired media controller")
	}
	defer hapServer.untrackController(controller)

	setup := hapServer.accessory.GetCharacter(camera.TypeSetupEndpoints)
	crypto := camera.SRTPCryptoSuite{MasterKey: "synthetic-key-16", MasterSalt: "synthetic-salt"}
	port := uint16(receiver.LocalAddr().(*net.UDPAddr).Port)
	value, err := tlv8.MarshalBase64(&camera.SetupEndpointsRequest{
		SessionID:   "synthetic",
		Address:     camera.Address{IPAddr: "127.0.0.1", VideoRTPPort: port, AudioRTPPort: port},
		VideoCrypto: crypto, AudioCrypto: crypto,
	})
	if err != nil {
		t.Fatal(err)
	}
	hapServer.SetCharacteristic(controller, hap.DeviceAID, setup.IID, value)
	var offer camera.SetupEndpointsResponse
	if err := tlv8.UnmarshalBase64(hapServer.GetCharacteristic(controller, hap.DeviceAID, setup.IID), &offer); err != nil {
		t.Fatal(err)
	}
	value, err = tlv8.MarshalBase64(&camera.SelectedStreamConfiguration{
		Control:    camera.SessionControl{SessionID: "synthetic", Command: camera.SessionCommandStart},
		VideoCodec: camera.VideoCodecConfiguration{RTPParams: []camera.RTPParams{{SSRC: 41, PayloadType: 99, RTCPInterval: 30}}},
		AudioCodec: camera.AudioCodecConfiguration{
			RTPParams:   []camera.RTPParams{{SSRC: 42, PayloadType: 110, RTCPInterval: 30}},
			CodecParams: []camera.AudioCodecParameters{{RTPTime: []uint8{20}}},
		},
	})
	if err != nil {
		t.Fatal(err)
	}
	selected := hapServer.accessory.GetCharacter(camera.TypeSelectedStreamConfiguration)
	hapServer.SetCharacteristic(controller, hap.DeviceAID, selected.IID, value)
	t.Cleanup(func() { hapServer.stopPlayback(controller, "synthetic") })
	packet := &rtp.Packet{Header: rtp.Header{Version: 2, SequenceNumber: 1, Timestamp: 960, PayloadType: 110},
		Payload: []byte{0xf8, 0xff, 0xfe}}
	track.WriteRTP(packet)
	buf := make([]byte, 1500)
	_ = receiver.SetReadDeadline(time.Now().Add(time.Second))
	n, _, err := receiver.ReadFromUDP(buf)
	if err != nil {
		t.Fatal("no active SRTP packet before revocation", err)
	}
	context, err := pionsrtp.CreateContext([]byte(offer.AudioCrypto.MasterKey), []byte(offer.AudioCrypto.MasterSalt),
		pionsrtp.ProtectionProfileAes128CmHmacSha1_80)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := context.DecryptRTP(nil, buf[:n], nil); err != nil {
		t.Fatal("received packet was not valid encrypted RTP", err)
	}

	localTransfer, remoteTransfer := net.Pipe()
	defer localTransfer.Close()
	defer remoteTransfer.Close()
	releaseTransfer, ok := hapServer.trackTransfer(controller, func() { _ = localTransfer.Close() })
	if !ok {
		t.Fatal("paired controller could not register media")
	}
	defer releaseTransfer()
	// The transport is allowed to outlive a closed control connection.
	hapServer.untrackController(controller)
	hapServer.mu.Lock()
	_, code := hapServer.managePairings("admin", homekit.PairCommand{Method: hap.MethodDeletePairing, Identifier: "viewer"})
	hapServer.mu.Unlock()
	if code != 0 {
		t.Fatal("unpair failed", code)
	}
	packet.SequenceNumber++
	packet.Timestamp += 960
	track.WriteRTP(packet)
	_ = receiver.SetReadDeadline(time.Now().Add(150 * time.Millisecond))
	if _, _, err := receiver.ReadFromUDP(buf); err == nil {
		t.Fatal("revoked controller still received encrypted RTP")
	}
	if mediaServer.GetSession(41) != nil || mediaServer.GetSession(42) != nil {
		t.Fatal("revoked SRTP registrations were retained")
	}
	_ = remoteTransfer.SetReadDeadline(time.Now().Add(150 * time.Millisecond))
	if _, err := remoteTransfer.Read(make([]byte, 1)); err != io.EOF {
		t.Fatal("outliving media transport stayed open after unpair", err)
	}
}
