package app

import (
	"os"
	"path/filepath"
	"testing"
)

func TestRequiredLANPolicy(t *testing.T) {
	path := filepath.Join(t.TempDir(), "lan.json")
	if err := loadHALANPolicy(path); err == nil || HALAN {
		t.Fatal("missing policy enabled LAN")
	}
	for _, invalid := range []string{`{"username":"media"}`, `{"password":"synthetic-long-password"}`, `{`} {
		if err := os.WriteFile(path, []byte(invalid), 0o600); err != nil {
			t.Fatal(err)
		}
		if err := loadHALANPolicy(path); err == nil || HALAN {
			t.Fatal("incomplete policy enabled LAN")
		}
	}
	if err := os.WriteFile(path, []byte(`{"username":"media","password":"synthetic-${PASS}-password","homekit_listen":":1986"}`), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := loadHALANPolicy(path); err != nil || !HALAN || HARTSPPass != "synthetic-${PASS}-password" {
		t.Fatal("valid policy not loaded literally", err)
	}
}

func TestPrivateMediaPreservesDisabledAndCustomPorts(t *testing.T) {
	HALAN = false
	for address, want := range map[string]string{
		"": "", ":8645": "127.0.0.1:8645", "[::]:9720": "127.0.0.1:9720",
		"192.0.2.1:10700": "127.0.0.1:10700", "invalid": "",
	} {
		if got := HAMediaListen(address); got != want {
			t.Errorf("%q => %q, want %q", address, got, want)
		}
	}
}
