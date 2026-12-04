package homekit

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha512"
	"encoding/hex"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/AlexxIT/go2rtc/internal/app"
	"github.com/AlexxIT/go2rtc/pkg/hap"
	"github.com/AlexxIT/go2rtc/pkg/homekit"
)

func TestPrivateIdentityMigration(t *testing.T) {
	var persisted []byte
	save := func(key []byte) error { persisted = key; return nil }
	first, err := devicePrivate("", "camera", false, save)
	if err != nil || len(first) != ed25519.PrivateKeySize || !bytes.Equal(first, persisted) {
		t.Fatal("new identity was not privately persisted", err)
	}
	second, err := devicePrivate("", "camera", false, save)
	if err != nil || bytes.Equal(first, second) {
		t.Fatal("matching stream names must not share a key", err)
	}
	restored, err := devicePrivate(hex.EncodeToString(first), "camera", true, save)
	if err != nil || !bytes.Equal(first, restored) {
		t.Fatal("existing explicit key must be preserved", err)
	}
	if _, err = devicePrivate("", "camera", true, save); err == nil {
		t.Fatal("an existing paired identity was silently regenerated")
	}
	legacy := sha512.Sum512([]byte("camera"))
	if _, err = devicePrivate(hex.EncodeToString(ed25519.NewKeyFromSeed(legacy[:ed25519.SeedSize])), "camera", true, save); err == nil {
		t.Fatal("an exported predictable key was accepted as an explicit private key")
	}
	if _, err = devicePrivate("", "camera", false, func([]byte) error { return errors.New("unwritable") }); err == nil {
		t.Fatal("used a new identity without persisting it")
	}
}

func TestPairingAuthorizationAndPersistence(t *testing.T) {
	previous := app.ConfigPath
	t.Cleanup(func() { app.ConfigPath = previous })
	app.ConfigPath = filepath.Join(t.TempDir(), "go2rtc.yaml")
	if err := os.WriteFile(app.ConfigPath, []byte("homekit:\n  camera:\n    pin: \"41293579\"\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	s := &server{stream: "camera"}
	s.setupMu.Lock()
	busy := httptest.NewRecorder()
	s.Handle(busy, httptest.NewRequest(http.MethodPost, hap.PathPairSetup, nil))
	s.setupMu.Unlock()
	if !bytes.Equal(busy.Body.Bytes(), []byte{6, 1, hap.StateM2, 7, 1, 7}) {
		t.Fatal("parallel setup was not blocked")
	}
	adminPublic, _, _ := ed25519.GenerateKey(nil)
	if err := s.saveFirstPairing("admin", adminPublic); err != nil {
		t.Fatal(err)
	}
	unavailable := httptest.NewRecorder()
	s.Handle(unavailable, httptest.NewRequest(http.MethodPost, hap.PathPairSetup, nil))
	if !bytes.Equal(unavailable.Body.Bytes(), []byte{6, 1, hap.StateM2, 7, 1, 6}) {
		t.Fatal("already paired export accepted first setup")
	}

	public, _, _ := ed25519.GenerateKey(nil)
	add := homekit.PairCommand{Method: hap.MethodAddPairing, Identifier: "admin+viewer", PublicKey: string(public)}
	if _, code := s.managePairings("ad", add); code != 2 {
		t.Fatal("partial controller ID granted admin role")
	}
	if _, code := s.managePairings("admin", add); code != 0 {
		t.Fatal("admin could not add pairing", code)
	}
	if _, code := s.pairingManager(&hap.Conn{}, "admin")(add); code != 2 {
		t.Fatal("admin ID alone did not prove an active session")
	}
	if _, code := s.managePairings("admin+viewer", homekit.PairCommand{
		Method: hap.MethodDeletePairing, Identifier: "admin",
	}); code != 2 {
		t.Fatal("viewer could modify pairings")
	}
	if _, code := s.managePairings("admin+viewer", homekit.PairCommand{Method: hap.MethodListPairings}); code != 2 {
		t.Fatal("viewer could read pairings")
	}
	if !bytes.Equal(s.GetPair("admin+viewer"), public) || s.GetPair("admin+view") != nil {
		t.Fatal("pairing lookup did not preserve the exact ID")
	}
	info, err := os.Stat(app.ConfigPath)
	data, readErr := os.ReadFile(app.ConfigPath)
	if err != nil || readErr != nil || info.Mode().Perm() != 0o600 || !strings.Contains(string(data), "admin%2Bviewer") {
		t.Fatal("pairing was not privately persisted", err, readErr)
	}
	if _, code := s.managePairings("admin", homekit.PairCommand{
		Method: hap.MethodDeletePairing, Identifier: "admin",
	}); code != 0 || s.GetPair("admin+viewer") != nil {
		t.Fatal("deleting last admin did not revoke all pairings")
	}
}
