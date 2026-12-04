package hass

import (
	"net/http"
	"net/http/httptest"
	"slices"
	"strings"
	"testing"
	"time"

	"github.com/gorilla/websocket"
	"github.com/pion/webrtc/v4"
)

func TestCoreWebRTCSignaling(t *testing.T) {
	for _, mode := range []string{"current", "legacy", "denied"} {
		t.Run(mode, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				upgrader := websocket.Upgrader{}
				ws, err := upgrader.Upgrade(w, r, nil)
				if err != nil {
					t.Error(err)
					return
				}
				defer ws.Close()
				send := func(message string) bool {
					if err := ws.WriteMessage(websocket.TextMessage, []byte(message)); err != nil {
						t.Error(err)
						return false
					}
					return true
				}
				expect := func(values map[string]any) bool {
					var message map[string]any
					if err := ws.ReadJSON(&message); err != nil {
						t.Error(err)
						return false
					}
					for key, value := range values {
						if message[key] != value {
							t.Errorf("unexpected value for %s", key)
							return false
						}
					}
					return true
				}
				if !send(`{"type":"auth_required"}`) ||
					!expect(map[string]any{"type": "auth", "access_token": "synthetic"}) ||
					!send(`{"type":"auth_ok"}`) ||
					!expect(map[string]any{"id": float64(1), "type": "camera/webrtc/offer", "entity_id": "camera.synthetic", "offer": "synthetic-offer"}) {
					return
				}
				switch mode {
				case "legacy":
					if send(`{"id":1,"type":"result","success":false,"error":{"code":"unknown_command"}}`) &&
						expect(map[string]any{"id": float64(2), "type": "camera/web_rtc_offer"}) {
						send(`{"id":2,"type":"result","success":true,"result":{"answer":"synthetic-answer"}}`)
					}
				case "denied":
					send(`{"id":1,"type":"result","success":false,"error":{"code":"unauthorized"}}`)
				case "current":
					for _, message := range []string{
						`{"id":1,"type":"result","success":true}`,
						`{"id":1,"type":"event","event":{"type":"session","session_id":"synthetic"}}`,
						`{"id":1,"type":"event","event":{"type":"candidate","candidate":{"candidate":"early"}}}`,
						`{"id":1,"type":"event","event":{"type":"answer","answer":"synthetic-answer"}}`,
						`{"id":1,"type":"event","event":{"type":"candidate","candidate":{"candidate":"late"}}}`,
						`{"id":1,"type":"event","event":{"type":"error","code":"webrtc_offer_failed"}}`,
					} {
						if !send(message) {
							return
						}
					}
				}
			}))
			defer server.Close()
			client, err := NewAPI("ws"+strings.TrimPrefix(server.URL, "http"), "synthetic")
			if err != nil {
				t.Fatal(err)
			}
			defer client.Close()
			var sequence []string
			answer := func(value string) error { sequence = append(sequence, value); return nil }
			candidate := func(value string) error { sequence = append(sequence, value); return nil }
			subscription, err := client.ExchangeSDP("camera.synthetic", "synthetic-offer", answer, candidate)
			if mode == "denied" {
				if err == nil || subscription || len(sequence) != 0 {
					t.Fatal("unauthorized offer was accepted")
				}
				return
			}
			if err != nil || subscription != (mode == "current") {
				t.Fatalf("unexpected result: subscription=%v, error=%v", subscription, err)
			}
			want := []string{"synthetic-answer"}
			if subscription {
				err = client.ReadCandidates(candidate)
				if err == nil || err.Error() != "hass: WebRTC session failed" {
					t.Fatalf("Core session error was not handled: %v", err)
				}
				want = append(want, "early", "late")
			}
			if !slices.Equal(sequence, want) {
				t.Fatalf("signaling order: got %v, want %v", sequence, want)
			}
		})
	}
}

func TestHassProducerKeepsCoreSubscriptionUntilStop(t *testing.T) {
	disconnected := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		upgrader := websocket.Upgrader{}
		ws, err := upgrader.Upgrade(w, r, nil)
		if err != nil {
			t.Error(err)
			return
		}
		defer ws.Close()
		if err := serveSyntheticCamera(ws); err != nil {
			t.Error(err)
			return
		}
		_, _, _ = ws.ReadMessage()
		close(disconnected)
	}))
	defer server.Close()

	source := "hass" + strings.TrimPrefix(server.URL, "http") + "?entity_id=camera.synthetic&token=synthetic"
	producer, err := NewClient(source)
	if err != nil {
		t.Fatal(err)
	}
	defer producer.Stop()
	select {
	case <-disconnected:
		t.Fatal("Core subscription closed after negotiating SDP")
	default:
	}
	if err := producer.Stop(); err != nil {
		t.Fatal(err)
	}
	select {
	case <-disconnected:
	case <-time.After(3 * time.Second):
		t.Fatal("stopping the source did not close the Core subscription")
	}
}

func TestWebRTCCameraDiscoveryCurrentAndLegacy(t *testing.T) {
	for _, mode := range []string{"current", "legacy", "denied"} {
		t.Run(mode, func(t *testing.T) {
			closed := make(chan struct{})
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				upgrader := websocket.Upgrader{}
				ws, err := upgrader.Upgrade(w, r, nil)
				if err != nil {
					t.Error(err)
					return
				}
				defer ws.Close()
				defer close(closed)
				talk := func(msg, command string) bool {
					if err := ws.WriteMessage(websocket.TextMessage, []byte(msg)); err != nil {
						t.Error(err)
						return false
					}
					if command == "" {
						return true
					}
					var request map[string]any
					if err := ws.ReadJSON(&request); err != nil || request["type"] != command {
						t.Errorf("expected %s, got %v (%v)", command, request, err)
						return false
					}
					return true
				}
				if !talk(`{"type":"auth_required"}`, "auth") || !talk(`{"type":"auth_ok"}`, "get_states") ||
					!talk(`{"id":1,"type":"result","success":true,"result":[{"entity_id":"camera.synthetic","attributes":{"friendly_name":"Synthetic"}},{"entity_id":"camera.legacy","attributes":{"frontend_stream_type":"web_rtc","friendly_name":"Legacy"}},{"entity_id":"sensor.other","attributes":{"frontend_stream_type":"web_rtc"}}]}`, "camera/capabilities") {
					return
				}
				switch mode {
				case "current":
					if talk(`{"id":2,"type":"result","success":true,"result":{"frontend_stream_types":["hls","web_rtc"]}}`, "camera/capabilities") {
						talk(`{"id":3,"type":"result","success":true,"result":{"frontend_stream_types":["hls"]}}`, "")
					}
				case "legacy":
					talk(`{"id":2,"type":"result","success":false,"error":{"code":"unknown_command"}}`, "")
				case "denied":
					talk(`{"id":2,"type":"result","success":false,"error":{"code":"unauthorized"}}`, "")
				}
			}))
			defer server.Close()
			client, err := NewAPI("ws"+strings.TrimPrefix(server.URL, "http"), "synthetic")
			if err != nil {
				t.Fatal(err)
			}
			entities, err := client.GetWebRTCEntities()
			client.Close()
			<-closed
			switch mode {
			case "current":
				if err != nil || len(entities) != 1 || entities["Synthetic"] != "camera.synthetic" {
					t.Fatalf("modern capabilities not used: %v, %v", entities, err)
				}
			case "legacy":
				if err != nil || len(entities) != 1 || entities["Legacy"] != "camera.legacy" {
					t.Fatalf("legacy fallback failed: %v, %v", entities, err)
				}
			case "denied":
				if err == nil || len(entities) != 0 {
					t.Fatalf("denied discovery did not fail: %v, %v", entities, err)
				}
			}
		})
	}
}

func serveSyntheticCamera(ws *websocket.Conn) error {
	if err := ws.WriteJSON(map[string]string{"type": "auth_required"}); err != nil {
		return err
	}
	if _, _, err := ws.ReadMessage(); err != nil {
		return err
	}
	if err := ws.WriteJSON(map[string]string{"type": "auth_ok"}); err != nil {
		return err
	}
	var request struct {
		ID    int    `json:"id"`
		Offer string `json:"offer"`
	}
	if err := ws.ReadJSON(&request); err != nil {
		return err
	}
	pc, err := webrtc.NewPeerConnection(webrtc.Configuration{})
	if err != nil {
		return err
	}
	defer pc.Close()
	if err := pc.SetRemoteDescription(webrtc.SessionDescription{Type: webrtc.SDPTypeOffer, SDP: request.Offer}); err != nil {
		return err
	}
	answer, err := pc.CreateAnswer(nil)
	if err != nil {
		return err
	}
	if err := pc.SetLocalDescription(answer); err != nil {
		return err
	}
	return ws.WriteJSON(map[string]any{
		"id": request.ID, "type": "event",
		"event": map[string]string{"type": "answer", "answer": answer.SDP},
	})
}
