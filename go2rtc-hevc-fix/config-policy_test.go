package api

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/AlexxIT/go2rtc/internal/app"
	"go.yaml.in/yaml/v3"
)

func TestConfigPatchCanChangeValueType(t *testing.T) {
	previous := app.ConfigPath
	t.Cleanup(func() { app.ConfigPath = previous })
	app.ConfigPath = filepath.Join(t.TempDir(), "go2rtc.yaml")
	if err := os.WriteFile(app.ConfigPath, []byte("streams:\n  old: [rtsp://synthetic/a]\nlog:\n  level: info\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	w := httptest.NewRecorder()
	configHandler(w, httptest.NewRequest(http.MethodPatch, "/api/config", strings.NewReader("streams:\n  old: rtsp://synthetic/b\n")))
	data, err := os.ReadFile(app.ConfigPath)
	var got struct {
		Streams map[string]string
		Log     map[string]string
	}
	if err != nil || w.Code != 200 || yaml.Unmarshal(data, &got) != nil ||
		got.Streams["old"] != "rtsp://synthetic/b" || got.Log["level"] != "info" {
		t.Fatalf("PATCH status %d, config %s, error %v", w.Code, data, err)
	}
}

func TestConfigReplacementUsesPOST(t *testing.T) {
	previous := app.ConfigPath
	t.Cleanup(func() { app.ConfigPath = previous })
	app.ConfigPath = filepath.Join(t.TempDir(), "go2rtc.yaml")
	const original = "log:\n  level: info\n"
	const replacement = "streams:\n  new: rtsp://synthetic\n"
	if err := os.WriteFile(app.ConfigPath, []byte(original), 0o600); err != nil {
		t.Fatal(err)
	}
	for _, step := range []struct {
		method string
		status int
		want   string
	}{
		{http.MethodPut, http.StatusMethodNotAllowed, original},
		{http.MethodPost, http.StatusOK, replacement},
	} {
		w := httptest.NewRecorder()
		configHandler(w, httptest.NewRequest(step.method, "/api/config", strings.NewReader(replacement)))
		data, err := os.ReadFile(app.ConfigPath)
		if err != nil || w.Code != step.status || string(data) != step.want {
			t.Fatalf("%s: status=%d config=%q err=%v", step.method, w.Code, data, err)
		}
	}
}

func TestConfigPatchPreservesConcurrentPairingWrite(t *testing.T) {
	previous := app.ConfigPath
	t.Cleanup(func() { app.ConfigPath = previous })
	app.ConfigPath = filepath.Join(t.TempDir(), "go2rtc.yaml")
	if err := os.WriteFile(app.ConfigPath, []byte("homekit:\n  camera:\n    pairings: [old]\nlog:\n  level: info\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	entered, release := make(chan struct{}), make(chan struct{})
	saved := make(chan error, 1)
	go func() {
		saved <- app.UpdateConfig(func(current []byte) ([]byte, error) {
			close(entered)
			<-release
			return []byte(strings.Replace(string(current), "[old]", "[new]", 1)), nil
		})
	}()
	<-entered
	w := httptest.NewRecorder()
	started, finished := make(chan struct{}), make(chan struct{})
	go func() {
		request := httptest.NewRequest(http.MethodPatch, "/api/config", &notifyingReader{
			Reader: strings.NewReader("log:\n  level: debug\n"), eof: started,
		})
		configHandler(w, request)
		close(finished)
	}()
	<-started
	close(release)
	if err := <-saved; err != nil {
		t.Fatal(err)
	}
	<-finished
	data, err := os.ReadFile(app.ConfigPath)
	if err != nil || w.Code != 200 || !strings.Contains(string(data), "- new") ||
		!strings.Contains(string(data), "level: debug") {
		t.Fatalf("concurrent saves lost data: status %d, config %s, error %v", w.Code, data, err)
	}
}

type notifyingReader struct {
	*strings.Reader
	eof chan struct{}
}

func (r *notifyingReader) Read(p []byte) (int, error) {
	n, err := r.Reader.Read(p)
	if err != nil {
		close(r.eof)
	}
	return n, err
}
