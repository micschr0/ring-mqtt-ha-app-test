package hap

import (
	"bufio"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

type unreadBody struct{ t *testing.T }

func (b unreadBody) Read([]byte) (int, error) {
	b.t.Fatal("body was read before validating its size")
	return 0, io.EOF
}

func TestHandshakeFollowupHeaderLimitPreservesBodyAndNextMessage(t *testing.T) {
	const prefix = "POST /pair-verify HTTP/1.1\r\nContent-Length: 3\r\nX-Synthetic: "
	const suffix = "\r\n\r\n"
	atLimit := prefix + strings.Repeat("x", maxHandshakeHeader-len(prefix)-len(suffix)) + suffix
	for name, header := range map[string]string{
		"single long line": prefix + strings.Repeat("x", maxHandshakeHeader) + suffix,
		"many short lines": prefix + "x\r\n" + strings.Repeat("X-Synthetic: x\r\n", maxHandshakeHeader/16) + suffix,
	} {
		t.Run(name, func(t *testing.T) {
			r := bufio.NewReaderSize(strings.NewReader(header+"abc"), 32)
			if _, err := readHandshakeRequest(r); err == nil {
				t.Fatal("accepted headers over the total budget")
			}
		})
	}

	r := bufio.NewReaderSize(strings.NewReader(atLimit+"\x06\x01\x03next"), 32)
	req, err := readHandshakeRequest(r)
	if err != nil {
		t.Fatal(err)
	}
	var value struct {
		State byte `tlv8:"6"`
	}
	if err := readHandshake(req, PathPairVerify, &value); err != nil || value.State != 3 {
		t.Fatal("valid TLV body was not read", value, err)
	}
	next, err := io.ReadAll(r)
	if err != nil || string(next) != "next" {
		t.Fatal("header parser consumed bytes belonging to the next message", err)
	}
}

func (unreadBody) Close() error { return nil }

func TestPairingHandshakeChecksLengthBeforeReading(t *testing.T) {
	for _, path := range []string{PathPairSetup, PathPairVerify} {
		for _, size := range []int64{-1, 0, 1025} {
			req := httptest.NewRequest(http.MethodPost, path, nil)
			req.Body = unreadBody{t}
			req.ContentLength = size
			server := &Server{}
			rw := bufio.NewReadWriter(bufio.NewReader(req.Body), bufio.NewWriter(io.Discard))
			var err error
			if path == PathPairSetup {
				_, _, err = server.PairSetup(req, rw)
			} else {
				_, _, err = server.PairVerify(req, rw)
			}
			if err == nil {
				t.Fatalf("%s accepted length %d", path, size)
			}
		}
	}
}
