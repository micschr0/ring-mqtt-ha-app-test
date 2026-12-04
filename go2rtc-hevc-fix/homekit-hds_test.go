package homekit

import (
	"bufio"
	"io"
	"net"
	"testing"
	"time"

	"github.com/AlexxIT/go2rtc/pkg/hap"
	"github.com/AlexxIT/go2rtc/pkg/hap/hds"
)

type testTransferProxy struct{}

func (testTransferProxy) AddConn(any) {}
func (testTransferProxy) DelConn(any) {}

func TestRevokingTransferClosesBothActiveHDSSockets(t *testing.T) {
	listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	_ = listener.SetDeadline(time.Now().Add(2 * time.Second))
	raw, err := net.Dial("tcp", listener.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer raw.Close()
	control, err := hap.NewConn(raw, bufio.NewReadWriter(bufio.NewReader(raw), bufio.NewWriter(raw)), make([]byte, 32), true)
	if err != nil {
		t.Fatal(err)
	}
	controlPeer, err := listener.Accept()
	if err != nil {
		t.Fatal(err)
	}
	defer controlPeer.Close()
	var revoke func()
	p := &Proxy{acc: control, con: control, track: func(_ net.Conn, stop func()) (func(), bool) {
		revoke = stop
		return func() {}, true
	}}
	const salt = "synthetic-hds-salt"
	port, err := p.listenHDS(testTransferProxy{}, listener.Addr().(*net.TCPAddr).Port, salt)
	if err != nil {
		t.Fatal(err)
	}
	defer revoke()
	clientSocket, err := net.DialTCP("tcp4", nil, &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1), Port: port})
	if err != nil {
		t.Fatal(err)
	}
	defer clientSocket.Close()
	upstreamSocket, err := listener.Accept()
	if err != nil {
		t.Fatal(err)
	}
	defer upstreamSocket.Close()
	_ = clientSocket.SetDeadline(time.Now().Add(2 * time.Second))
	_ = upstreamSocket.SetDeadline(time.Now().Add(2 * time.Second))
	client, err := hds.NewConn(clientSocket, control.SharedKey, salt, true)
	if err != nil {
		t.Fatal(err)
	}
	upstream, err := hds.NewConn(upstreamSocket, control.SharedKey, salt, false)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := client.Write([]byte("synthetic transfer")); err != nil {
		t.Fatal(err)
	}
	payload := make([]byte, len("synthetic transfer"))
	if _, err := io.ReadFull(upstream, payload); err != nil || string(payload) != "synthetic transfer" {
		t.Fatal("encrypted HDS transfer was not active", err)
	}
	revoke()
	for _, peer := range []io.Reader{client, upstream} {
		if _, err := peer.Read(make([]byte, 1)); err != io.EOF {
			t.Fatalf("HDS socket was not closed on revocation: %v", err)
		}
	}
}
