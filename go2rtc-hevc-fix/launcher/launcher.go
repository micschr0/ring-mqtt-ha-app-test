package main

import (
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/netip"
	"net/url"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"time"
)

const (
	configFile   = "/config/go2rtc.yaml"
	supervisorIP = "172.30.32.2"
	ingressAddr  = "172.30.32.1:1985"
	localAPI     = "127.0.0.1:1984"
)

var (
	releaseVersion = regexp.MustCompile(`^(\d{4})\.(\d{1,2})\.\d+$`)
	userID         = regexp.MustCompile(`^[a-f0-9]{32}$`)
)

func supervisorRelease(version string) int {
	release := releaseVersion.FindStringSubmatch(version)
	if release == nil {
		return 0
	}
	year, _ := strconv.Atoi(release[1])
	month, _ := strconv.Atoi(release[2])
	return year*100 + month
}

func ingressOnly(next http.Handler, version, legacyPassword string) http.Handler {
	release := supervisorRelease(version)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		peer, err := netip.ParseAddrPort(r.RemoteAddr)
		if err != nil || peer.Addr().Unmap().String() != supervisorIP {
			http.Error(w, "Forbidden", http.StatusForbidden)
			return
		}
		w.Header().Set("Cache-Control", "no-store")
		if raw := r.Header.Get("Origin"); raw != "" {
			origin, err := url.Parse(raw)
			if err != nil || (origin.Scheme != "https" && origin.Scheme != "http") ||
				!strings.EqualFold(origin.Host, r.Host) || origin.User != nil ||
				origin.Path != "" || origin.RawQuery != "" || origin.Fragment != "" {
				http.Error(w, "Forbidden", http.StatusForbidden)
				return
			}
		}
		if !(r.Method == http.MethodGet && r.URL.Path == "/healthz") {
			switch {
			case release >= 202612:
				users := r.Header.Values("X-Remote-User-Id")
				if len(users) != 1 || !userID.MatchString(users[0]) ||
					!slices.Contains(strings.Split(r.Header.Get("X-Remote-User-Groups"), ","), "system-admin") {
					http.Error(w, "Forbidden", http.StatusForbidden)
					return
				}
			case release > 0 && len(legacyPassword) >= 24:
				if !basicMatches(r, "app-admin", legacyPassword) {
					w.Header().Set("WWW-Authenticate", `Basic realm="go2rtc app"`)
					http.Error(w, "Unauthorized", http.StatusUnauthorized)
					return
				}
			default:
				http.Error(w, "Forbidden", http.StatusForbidden)
				return
			}
		}
		next.ServeHTTP(w, r)
	})
}

func go2rtcArgs(socket, hassConfig string) []string {
	policy, _ := json.Marshal(map[string]any{
		"api": map[string]string{
			"listen": "", "tls_listen": "", "unix_listen": socket,
			"origin": "", "username": "", "password": "",
		},
		"hass": map[string]any{"config": hassConfig, "discovery": hassConfig == "/homeassistant"},
	})
	return []string{"-config", configFile, "-config", string(policy)}
}

func supervisorVersion(token string) string {
	transport := &http.Transport{}
	defer transport.CloseIdleConnections()
	client := http.Client{Transport: transport, Timeout: 3 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	req, _ := http.NewRequest(http.MethodGet, "http://supervisor/info", nil)
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := client.Do(req)
	if err != nil {
		return ""
	}
	defer resp.Body.Close()
	var info struct {
		Data struct {
			Supervisor string `json:"supervisor"`
		} `json:"data"`
	}
	if resp.StatusCode == http.StatusOK && json.NewDecoder(resp.Body).Decode(&info) == nil {
		return info.Data.Supervisor
	}
	return ""
}

func basicMatches(r *http.Request, username, password string) bool {
	want := sha256.Sum256([]byte(password))
	user, supplied, ok := r.BasicAuth()
	got := sha256.Sum256([]byte(supplied))
	return ok && user == username && subtle.ConstantTimeCompare(want[:], got[:]) == 1
}

func coreOnly(next http.Handler, password string) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if len(r.Header.Values("Origin")) != 0 {
			http.Error(w, "Forbidden", http.StatusForbidden)
			return
		}
		if !basicMatches(r, "homeassistant", password) {
			w.Header().Set("WWW-Authenticate", `Basic realm="Home Assistant go2rtc"`)
			http.Error(w, "Unauthorized", http.StatusUnauthorized)
			return
		}
		next.ServeHTTP(w, r)
	})
}

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}

func run() error {
	token := os.Getenv("SUPERVISOR_TOKEN")
	if token == "" {
		token = os.Getenv("HASSIO_TOKEN")
	}
	if token == "" {
		return errors.New("missing Supervisor token")
	}
	var options struct {
		LANStreaming   bool   `json:"lan_streaming"`
		RTSPUser       string `json:"rtsp_user"`
		RTSPPassword   string `json:"rtsp_password"`
		CorePassword   string `json:"core_api_password"`
		ImportHA       bool   `json:"import_ha_sources"`
		HomeKitListen  string `json:"homekit_listen"`
		LegacyPassword string `json:"legacy_ingress_password"`
	}
	data, err := os.ReadFile("/data/options.json")
	if err != nil || json.Unmarshal(data, &options) != nil {
		return errors.New("cannot read go2rtc app options")
	}
	syscall.Umask(0o077)
	privateDir, err := os.MkdirTemp("", "go2rtc-private-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(privateDir)
	socket := filepath.Join(privateDir, "api.sock")
	hassConfig := privateDir // No Core storage to import unless explicitly enabled.
	if options.ImportHA {
		hassConfig = "/homeassistant"
	}
	var lanPolicyFile string
	if options.LANStreaming {
		if options.HomeKitListen == "" {
			options.HomeKitListen = ":1986"
		}
		if _, _, err = net.SplitHostPort(options.HomeKitListen); err != nil {
			return errors.New("invalid HomeKit listen address")
		}
		lanPolicyFile = filepath.Join(privateDir, "lan.json")
		err = writeLANPolicy(lanPolicyFile, options.RTSPUser, options.RTSPPassword, options.HomeKitListen)
		if err != nil {
			return err
		}
	}
	config, err := os.OpenFile(configFile, os.O_RDONLY|os.O_CREATE|syscall.O_NOFOLLOW, 0o600)
	if err != nil {
		return err
	}
	if err = config.Chmod(0o600); err != nil {
		config.Close()
		return err
	}
	if err = config.Close(); err != nil {
		return err
	}

	listener, err := net.Listen("tcp4", ingressAddr)
	if err != nil {
		return err
	}
	defer listener.Close()
	transport := &http.Transport{
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "unix", socket)
		},
	}
	defer transport.CloseIdleConnections()
	proxy := &httputil.ReverseProxy{
		Transport: transport,
		Rewrite: func(r *httputil.ProxyRequest) {
			r.SetURL(&url.URL{Scheme: "http", Host: "go2rtc"})
			r.Out.Host = r.In.Host
			r.Out.Header.Del("Authorization")
			r.Out.Header.Del("Origin") // Already checked at Ingress; Core authenticates independently.
		},
	}
	ingress := http.NewServeMux()
	ingress.Handle("/", proxy)
	ingress.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		conn, err := transport.DialContext(r.Context(), "unix", socket)
		if err != nil {
			http.Error(w, "Not ready", http.StatusServiceUnavailable)
			return
		}
		conn.Close()
		w.WriteHeader(http.StatusNoContent)
	})
	server := http.Server{Handler: ingressOnly(ingress, supervisorVersion(token), options.LegacyPassword), ReadHeaderTimeout: 5 * time.Second}
	defer server.Close()

	if options.CorePassword != "" {
		if len(options.CorePassword) < 16 {
			return errors.New("Core API password must have at least 16 characters")
		}
		coreListener, err := net.Listen("tcp4", localAPI)
		if err != nil {
			return err
		}
		defer coreListener.Close()
		core := http.Server{Handler: coreOnly(proxy, options.CorePassword), ReadHeaderTimeout: 5 * time.Second}
		defer core.Close()
		go core.Serve(coreListener)
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	child := exec.CommandContext(ctx, "/usr/local/bin/go2rtc", go2rtcArgs(socket, hassConfig)...)
	child.Env = append(os.Environ(), "SUPERVISOR_TOKEN="+token, "GO2RTC_HA_LAN_POLICY="+lanPolicyFile)
	child.Stdout, child.Stderr = os.Stdout, os.Stderr
	child.WaitDelay = 5 * time.Second
	child.Cancel = func() error { return child.Process.Signal(syscall.SIGTERM) }
	if err = child.Start(); err != nil {
		return err
	}

	serveError := make(chan error, 1)
	go func() { serveError <- server.Serve(listener) }()
	childExit := make(chan error, 1)
	go func() { childExit <- child.Wait() }()
	select {
	case err = <-serveError:
		stop()
		<-childExit
		return err
	case err = <-childExit:
		if ctx.Err() != nil {
			return nil
		}
		return err
	}
}

func writeLANPolicy(path, user, password, homekitListen string) error {
	if user == "" || len(password) < 16 {
		return errors.New("LAN streaming requires an RTSP user and a password of at least 16 characters")
	}
	data, _ := json.Marshal(map[string]string{
		"username": user, "password": password, "homekit_listen": homekitListen,
	})
	return os.WriteFile(path, data, 0o600)
}
