package hass

import (
	"errors"
	"testing"
	"time"

	"github.com/AlexxIT/go2rtc/internal/streams"
	"github.com/AlexxIT/go2rtc/pkg/core"
)

func TestDiscoveryRetriesAfterTransientFailure(t *testing.T) {
	resetDiscovery()
	attempts := 0
	source := func() (map[string]string, error) {
		attempts++
		if attempts == 1 {
			return nil, errors.New("Core not ready")
		}
		return map[string]string{"Camera": "camera.synthetic"}, nil
	}
	if err := refreshWebRTC(source); err == nil || len(cameraLocations()) != 0 {
		t.Fatal("initial failure was cached as a successful discovery")
	}
	if err := refreshWebRTC(source); err != nil {
		t.Fatal(err)
	}
	if got := cameraLocations()["Camera"]; got != "hass://supervisor?entity_id=camera.synthetic" {
		t.Fatal("retry did not publish the discovered camera", got)
	}
	if err := refreshWebRTC(source); err != nil || attempts != 2 {
		t.Fatal("successful discovery was not cached", err, attempts)
	}
}

func TestColdProducerAccessResolvesDynamicName(t *testing.T) {
	resetDiscovery()
	t.Cleanup(resetDiscovery)
	discoveries := 0
	redirect := cameraRedirect(func() (map[string]string, error) {
		discoveries++
		return map[string]string{"Front": "camera.front"}, nil
	})
	if location, err := redirect("hass://supervisor?entity_id=camera.explicit"); err != nil || location != "" || discoveries != 0 {
		t.Fatal("explicit URI unexpectedly triggered discovery", location, err)
	}
	streams.RedirectFunc("hass", redirect)
	var got string
	streams.HandleFunc("hass", func(uri string) (core.Producer, error) {
		got = uri
		return nil, nil
	})
	if _, err := streams.GetProducer("hass:Front#backchannel=0"); err != nil ||
		got != "hass://supervisor?entity_id=camera.front#backchannel=0" || discoveries != 1 {
		t.Fatal("first stream access did not resolve the camera name", got, err)
	}
}

func resetDiscovery() {
	lastDiscovery = time.Time{}
	dynamic = nil
}
