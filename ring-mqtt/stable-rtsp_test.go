package rtsp

import (
	"bufio"
	"fmt"
	"net"
	"testing"
	"time"
)

type testPublisherPeer struct {
	net.Conn
	ip net.IP
}

func (c testPublisherPeer) RemoteAddr() net.Addr { return &net.TCPAddr{IP: c.ip, Port: 12345} }

func TestStableRTSPPublisherRequiresLoopback(t *testing.T) {
	const sdp = "v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=synthetic\r\nt=0 0\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\n"
	for _, tc := range []struct {
		ip, auth, want string
	}{
		{"127.0.0.1", "", "RTSP/1.0 200 OK\r\n"},
		{"::1", "", "RTSP/1.0 200 OK\r\n"},
		{"192.0.2.10", "Authorization: Basic cmVhZGVyOnN5bnRoZXRpYw==\r\n", "RTSP/1.0 403 Forbidden\r\n"},
	} {
		t.Run(tc.ip, func(t *testing.T) {
			client, raw := net.Pipe()
			defer client.Close()
			_ = client.SetDeadline(time.Now().Add(time.Second))
			conn := NewServer(testPublisherPeer{Conn: raw, ip: net.ParseIP(tc.ip)})
			if tc.auth != "" {
				conn.Auth("reader", "synthetic")
			}
			go func() {
				defer raw.Close()
				_ = conn.Accept()
			}()
			_, err := fmt.Fprintf(client, "ANNOUNCE rtsp://synthetic/camera_live RTSP/1.0\r\nCSeq: 1\r\n%sContent-Type: application/sdp\r\nContent-Length: %d\r\n\r\n%s",
				tc.auth, len(sdp), sdp)
			if err != nil {
				t.Fatal(err)
			}
			status, err := bufio.NewReader(client).ReadString('\n')
			if err != nil || status != tc.want {
				t.Fatalf("status %q, want %q; error %v", status, tc.want, err)
			}
		})
	}
}
