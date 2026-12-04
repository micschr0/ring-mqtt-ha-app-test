package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestIngressOnly(t *testing.T) {
	const admin = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	handler := ingressOnly(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	}), "2026.12.0", "")
	for _, peer := range []struct {
		addr string
		want int
	}{
		{"172.30.32.2:47000", http.StatusNoContent},
		{"[::ffff:172.30.32.2]:47000", http.StatusNoContent},
		{"172.30.32.7:47000", http.StatusForbidden},
		{"127.0.0.1:47000", http.StatusForbidden},
		{"malformed", http.StatusForbidden},
	} {
		t.Run(peer.addr, func(t *testing.T) {
			recorder := httptest.NewRecorder()
			request := httptest.NewRequest(http.MethodGet, "/api/config", nil)
			request.RemoteAddr = peer.addr
			request.Header.Set("X-Forwarded-For", supervisorIP)
			request.Header.Set("X-Remote-User-Id", admin)
			request.Header.Set("X-Remote-User-Groups", "system-admin")
			handler.ServeHTTP(recorder, request)
			if recorder.Code != peer.want {
				t.Fatalf("got %d, want %d", recorder.Code, peer.want)
			}
		})
	}
}

func TestWebSocketOriginAndAdmin(t *testing.T) {
	handler := ingressOnly(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusSwitchingProtocols)
	}), "2026.12.0", "")
	for _, tt := range []struct {
		origin string
		user   string
		want   int
	}{
		{"https://ha.example:8123", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", http.StatusSwitchingProtocols},
		{"https://outside.example", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", http.StatusForbidden},
		{"https://ha.example:8123", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", http.StatusForbidden},
	} {
		recorder := httptest.NewRecorder()
		request := httptest.NewRequest(http.MethodGet, "http://ha.example:8123/api/ws", nil)
		request.RemoteAddr = "172.30.32.2:47000"
		request.Header.Set("Upgrade", "websocket")
		request.Header.Set("Origin", tt.origin)
		request.Header.Set("X-Remote-User-Id", tt.user)
		if tt.user == "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" {
			request.Header.Set("X-Remote-User-Groups", "system-admin")
		}
		handler.ServeHTTP(recorder, request)
		if recorder.Code != tt.want {
			t.Errorf("%s %s: got %d, want %d", tt.origin, tt.user, recorder.Code, tt.want)
		}
	}
}

func TestLegacyIngressIgnoresIdentityHeaders(t *testing.T) {
	const secret = "synthetic-legacy-secret-password"
	next := http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	})
	for _, tt := range []struct {
		version, configured, supplied string
		want                          int
	}{
		{"2025.12.2", "", "", http.StatusForbidden},
		{"2025.12.2", secret, "", http.StatusUnauthorized},
		{"2025.12.2", secret, "incorrect", http.StatusUnauthorized},
		{"2025.12.2", secret, secret, http.StatusNoContent},
		{"unknown", secret, secret, http.StatusForbidden},
	} {
		recorder := httptest.NewRecorder()
		request := httptest.NewRequest(http.MethodGet, "/api", nil)
		request.RemoteAddr = "172.30.32.2:47000"
		request.Header.Set("X-Remote-User-Id", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
		request.Header.Set("X-Remote-User-Groups", "system-admin")
		if tt.supplied != "" {
			request.SetBasicAuth("app-admin", tt.supplied)
		}
		ingressOnly(next, tt.version, tt.configured).ServeHTTP(recorder, request)
		if recorder.Code != tt.want {
			t.Errorf("%s: got %d, want %d", tt.version, recorder.Code, tt.want)
		}
	}
}

func TestCoreAuthentication(t *testing.T) {
	const secret = "synthetic-core-password"
	handler := coreOnly(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	}), secret)
	for password, want := range map[string]int{"": http.StatusUnauthorized, "incorrect": http.StatusUnauthorized, secret: http.StatusNoContent} {
		recorder := httptest.NewRecorder()
		request := httptest.NewRequest(http.MethodGet, "/api", nil)
		if password != "" {
			request.SetBasicAuth("homeassistant", password)
		}
		handler.ServeHTTP(recorder, request)
		if recorder.Code != want {
			t.Errorf("got %d, want %d", recorder.Code, want)
		}
	}
	recorder := httptest.NewRecorder()
	request := httptest.NewRequest(http.MethodGet, "/api", nil)
	request.SetBasicAuth("homeassistant", secret)
	request.Header.Set("Origin", "https://browser.example")
	handler.ServeHTTP(recorder, request)
	if recorder.Code != http.StatusForbidden {
		t.Fatal("authenticated cross-origin browser request reached the Core API")
	}
}

func TestListenerPolicyPrecedence(t *testing.T) {
	args := go2rtcArgs("/tmp/private/api.sock", "/homeassistant")
	if len(args) != 4 || args[1] != configFile || !strings.Contains(args[3], `"listen":""`) ||
		!strings.Contains(args[3], `"unix_listen":"/tmp/private/api.sock"`) ||
		!strings.Contains(args[3], `"config":"/homeassistant"`) {
		t.Fatal("management API policy must follow the persistent configuration")
	}
	if strings.Contains(args[3], `"rtsp"`) || strings.Contains(args[3], `"webrtc"`) || strings.Contains(args[3], `"srtp"`) {
		t.Fatal("launcher overwrites operator media listener settings")
	}
}

func TestLANPolicyRequiresPrivateCredentials(t *testing.T) {
	path := filepath.Join(t.TempDir(), "lan.json")
	if err := writeLANPolicy(path, "media", "short", ":1986"); err == nil {
		t.Fatal("short credentials enabled LAN streaming")
	}
	if err := writeLANPolicy(path, "${USER:}", "synthetic-${PASS:}-password", ":1986"); err != nil {
		t.Fatal(err)
	}
	info, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	if info.Mode().Perm() != 0o600 {
		t.Fatalf("LAN configuration mode is %o", info.Mode().Perm())
	}
	data, err := os.ReadFile(path)
	var policy map[string]string
	if err != nil || json.Unmarshal(data, &policy) != nil ||
		policy["username"] != "${USER:}" || policy["password"] != "synthetic-${PASS:}-password" {
		t.Fatal("RTSP credentials are not literal")
	}
}
