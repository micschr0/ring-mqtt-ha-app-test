# Architecture

Documentation baseline: app `2026.12.8`, source commit `0edb41b`, consolidation date `2026-12-21`. This document describes the v6 source-only Home Assistant app. The current candidate is AMD64-only and requires stable Supervisor `2026.12.0` or newer. Verification status is tracked in [Test Report](TEST-REPORT.md) and [Release Evidence](RELEASE.md); no Docker or Supervisor guest run is claimed by this documentation consolidation.

## Current baseline

- App identity: canonical URL `https://github.com/micschr0/ring-mqtt-ha-app-test` → repository ID `0d33c41d` → full app ID `0d33c41d_ring_mqtt_test`; slug `ring_mqtt_test`; version `2026.12.8`; `stage: stable`; `boot: manual`; `arch: [amd64]`.
- Separate identities: `#amd64-preview` → `dfa6ce54_ring_mqtt_test`; local app → `local_ring_mqtt_test`. They have separate app data and require explicit migration, not a same-ID update.
- Delivery model: source-only Supervisor app. The manifest has no `image` field; Supervisor builds `ring-mqtt/` on install and update with the committed [`Dockerfile`](../ring-mqtt/Dockerfile).
- Runtime base: Docker's `init` process, Node.js `24.23.0` on Alpine `3.25`, the pinned Ring-MQTT fork `960b199afd02e36aa1d8c4badbde92807a92fe54` as the Node app, the Go `ringstream` helper built from the same fork archive, and Alpine system FFmpeg `9.1-r0`/`ffmpeg-libs=9.1-r0`.
- No S6, no Bashio, no bundled go2rtc, no standalone go2rtc companion, no `branch: dev` payload, no legacy Ingress, no bundled MQTT broker and no `mosquitto_pub`/`mosquitto_sub` tools.

## Components

| Component | Source and role |
| --- | --- |
| Supervisor | Reads `ring-mqtt/config.yaml`, validates options against `schema`, builds the source package, creates the container with `init: true`, mounts `/data` and read-only `/ssl`, starts it with `boot: manual`, exposes ingress on internal port `55123`, and provides the app-scoped Supervisor socket. |
| Docker init | Supervisor passes `init=true` from the manifest to Docker (`init=self.app.default_init` in [Supervisor `2026.12.0` `supervisor/docker/app.py`](https://github.com/home-assistant/supervisor/blob/2026.12.0/supervisor/docker/app.py)). Docker runs its small init process as PID 1, which reaps orphaned children and forwards signals to the entrypoint; the image ships no S6/Bashio or custom init. |
| Node launcher | [`ring-mqtt/supervisor.mjs`](../ring-mqtt/supervisor.mjs), entrypoint `["node","supervisor.mjs"]`. Sets umask `0077`, reads `/data/options.json`, validates options and MQTT policy, queries `/info` and optionally `/services/mqtt` over the Supervisor socket, sanitizes the environment, optionally enables the fixed allowlist debug logger, and imports the fork entrypoint. |
| Ring-MQTT fork app | Pinned commit `960b199afd02e36aa1d8c4badbde92807a92fe54` from `https://github.com/micschr0/ring-mqtt`. Production dependencies are installed with `npm ci --omit=dev --ignore-scripts --no-audit --fund=false` from the fork's `package.json`/`package-lock.json`; `ring-mqtt.js`, `lib/`, `devices/` and `LICENSE` are copied from the verified archive. Provides Ring client/WebRTC signaling, MQTT discovery/state, Express web UI and media control. |
| `ringstream` helper | Go binary built from `ringstream/` in the same verified fork archive at image build time (`CGO_ENABLED=0`, `-mod=readonly -trimpath -ldflags '-s -w'`). Serves RTSP on `:8554` or loopback-only when credentials are incomplete, starts Ring streams on demand, authenticates RTSP readers when a credential pair is configured, and manages event playback through FFmpeg. |
| System FFmpeg | Alpine packages `ffmpeg=9.1-r0` and `ffmpeg-libs=9.1-r0` at `/usr/bin/ffmpeg`. The build fails if encoders `libx264`, `libopus` or `aac` are missing. FFmpeg receives only `PATH` in its media environment; credentials are passed to the helper via environment variables, not process arguments. |
| Supervisor socket | Mounted by Supervisor for the app; `supervisor_api_tcp: false` disables TCP token provisioning. The launcher removes `SUPERVISOR_SOCKET`, `SUPERVISOR_TOKEN` and `HASSIO_TOKEN` from the process environment before importing the fork. The mounted socket remains reachable to container code; a read-only mount does not restrict socket calls. The app requests no additional Supervisor role, Core API, Docker API, host network or device access. |
| Data and TLS mounts | `/data` holds `options.json` and `ring-state.json` (mode `0600`, no-follow open and atomic writes). `/ssl` is mapped read-only for optional MQTT TLS CA, certificate, key or PFX files; it is readable by the app and is not a secret-isolation boundary. |

## Launcher and runtime

1. **Startup validation.** The launcher reads `/data/options.json`, rejects a non-boolean `debug`, parses `mqtt_url` and `mqtt_options`, and enforces the MQTT policy before importing fork code.
2. **Supervisor check.** `SUPERVISOR_SOCKET` is required (and then deleted from the environment). The launcher reads `/info` over the Unix socket with a 5-second timeout, requires a calendar version of at least `2026.12.0` (stable year-month patch format) and a non-empty hostname. Invalid, old or prerelease Supervisor responses block startup. It sets `HAHOSTNAME`, `ADDONHOSTNAME`, `RUNMODE=addon` and clears ambient `DEBUG`.
3. **MQTT policy.** Plaintext `mqtt://` is accepted only when host is `core-mosquitto` and port is `1883` (missing port means `1883`). Requests to `/services/mqtt` over the same socket must report the same host and port with `ssl: false`; automatic placeholders `auto_username`/`auto_password` are replaced from that service (and missing credentials block startup). For `mqtts://`, automatic placeholders are rejected and the broker must be explicit. `MQTTJS_SOCKS_PROXY`, SOCKS/Unix-socket/native-WebSocket options and transport-changing `mqtt_options` are rejected. The fork's `mqtt-options.js` parses `ca`, `cert`, `key`, `pfx` files (for example under `/ssl`), requires `rejectUnauthorized: true` for `mqtts`/`wss`, and refuses TLS options on non-TLS URLs.
4. **Debug logger.** Only when `debug: true`, the launcher loads `debug` and forwards exactly the fixed status messages documented in [Operations](OPERATIONS.md#logging-and-debug) from the `ring-mqtt` namespace; all other debug payloads/namespaces remain disabled. `debug` defaults to `false`.
5. **Fork app.** The fork starts the Express web UI on `55123` in addon mode. The streamer module creates a loopback control WebSocket server on `127.0.0.1:51883/ringstream`, starts `ringstream` with `-rtsp-listen :8554 -ffmpeg ffmpeg`, and passes `RING_RTSP_USER`/`RING_RTSP_PASS` only when both livestream fields are non-empty. If either field is missing, `ringstream` binds RTSP to `127.0.0.1` only and disables reader authentication for that loopback listener. With a complete pair, RTSP listens on the app network and verifies credentials before starting a camera session.

## Identity and ingress

Supervisor derives the repository ID from the first 8 hex characters of the SHA-1 of the repository URL; the full app ID is `<repository-id>_<slug>`. Keeping the canonical URL without suffix preserves `0d33c41d_ring_mqtt_test`; `#amd64-preview` and local app directories resolve to different IDs. Do not copy app data between IDs; see [Migration](MIGRATION.md#identity-matrix).

The manifest uses:

- `ingress: true`, `ingress_port: 55123`, `panel_admin: true`.
- The fork's middleware requires the ingress peer address (`172.30.32.2` or its IPv4-mapped form), a 32-hex `X-Remote-User-Id`, and `X-Remote-User-Groups` containing `system-admin`; failed checks return `403`. `POST` requests without `X-Ring-Mqtt-Login: 1` return `403`.
- Login attempts are rate-limited per ingress user (10 per 5 minutes, at most 16 concurrent attempts), have a 5-minute timer, are bound to the submitting ingress user, and only persist a refresh token after Ring profile verification. Responses include `Cache-Control: no-store`. The web service does not set `X-Powered-By` hardening or a complete security-header set; see [Fork Audit](FORK-AUDIT.md) and [Security Assessment](SECURITY-ASSESSMENT.md).
- Port `55123` is internal; do not expose it directly. `panel_admin` controls the sidebar panel only and does not replace route authorization. Older Supervisor versions and Legacy Ingress are retired; the minimum is stable `2026.12.0`.

## MQTT and RTSP

- **MQTT broker:** `services: ["mqtt:need"]` declares the Home Assistant MQTT service dependency. Local plaintext is limited to the Supervisor-reported `core-mosquitto:1883`; external brokers require `mqtts://` with certificate verification and explicit credentials. The retired `allow_insecure_mqtt` option and the retired `branch` selection are not supported.
- **Discovery and retention:** MQTT publishes discovery and ordinary states with QoS 1 and retain. Camera info, sensitive attributes, snapshot images and signed recording URLs are non-retained. Device discovery cleans stale topics for inactive devices while keeping saved settings. The MQTT client uses a clean session, re-subscribes on reconnect and ignores retained command deliveries. Alarm discovery does not contain the literal `disarm_code`; it uses `REMOTE_CODE`/`REMOTE_CODE_TEXT`, `code_disarm_required` and a command template, with non-retained JSON disarm commands.
- **Media path:** Node holds the authenticated Ring session and provides signaling tickets/recording URLs to `ringstream` over the loopback control socket. `ringstream` terminates Ring WebRTC, serves RTSP to readers, and runs system FFmpeg for event playback, publishing internally to loopback. RTSP is unencrypted. The manifest declares optional `ports: 8554/tcp: null` and a `ports_description` label; the host port is not published by default and requires explicit livestream credentials when mapped.
- **Trust boundary:** MQTT topic ACLs and RTSP credentials protect sensitive media; `/ssl` is readable by app code; backups, MQTT history, logs and Home Assistant history can contain secrets. See [Threat Model](THREAT-MODEL.md).

## Build and supply chain

The Dockerfile is the source of pins and verifies the fork before extraction:

- Fetches commit `960b199afd02e36aa1d8c4badbde92807a92fe54` from `https://github.com/micschr0/ring-mqtt.git` with `--depth=1`, verifies `FETCH_HEAD`, creates a raw Git tar with `git -c tar.umask=0002 archive --format=tar`, checks the embedded commit ID with `git get-tar-commit-id`, and checks the raw archive SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14` before extracting.
- Writes `fork-revision` and `fork-source-sha256` into the image and copies Go toolchain and module notices under `/usr/share/licenses/ringstream`. No fork source, archive or prebuilt image is stored in this repository.
- Builds `ringstream` with a bind-mounted Go toolchain image, installs system FFmpeg, verifies required encoders, and exposes `node supervisor.mjs` as entrypoint.
- Sets OCI labels `io.hass.type="addon"`, `io.hass.name="Ring-MQTT (AMD64-Vorschau)"`, `io.hass.version="${BUILD_VERSION}"` (default `2026.12.8`) and `org.opencontainers.image.source="https://github.com/micschr0/ring-mqtt-ha-app-test"`. The manual AMD64 build workflow adds `org.opencontainers.image.revision` equal to the triggering commit and checks the loaded image's OS/architecture, labels and entrypoint.

Pins as of 2026-12-21:

| Component | Pin | Check |
| --- | --- | --- |
| Node.js runtime | `24.23.0-alpine3.25` · `sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54` | `test/verify-pins.py` |
| Go build toolchain | `1.27.5-bookworm` · `sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e` | `test/verify-pins.py`, `go.dev/dl` stable |
| BuildKit (manual AMD64 build) | `v0.35.2` · `sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c` | `test/verify-pins.py` |
| Alpine / APK / Git | Alpine `3.25`; `ffmpeg=9.1-r0`, `ffmpeg-libs=9.1-r0`, `git=2.56.1-r0` | `test/verify-pins.py` |
| Ring-MQTT fork | `960b199afd02e36aa1d8c4badbde92807a92fe54` · raw Git tar SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14` | `test/fork-tests.sh`, build-time Dockerfile check |

Build matrix is **AMD64 only**. The earlier four-architecture build matrix and the `dev` payload are retired by product decision. The manual verify workflows are branch-push workflows and are not triggered by `main` or pull requests; see [Release Evidence](RELEASE.md#continuous-integration). No registry push, image publication or signature is part of this repository's authorized actions. The fork audit records remaining package and browser gaps in [FORK-AUDIT.md](FORK-AUDIT.md).

## Removed components

- Standalone go2rtc companion app: removed; it previously requested host networking, Core API access and a writable Core configuration mount. Existing HA go2rtc/Generic Camera consumers use the app's RTSP endpoint instead.
- Bundled go2rtc/stable-go2rtc and its license file references: removed from the runtime; the Go `ringstream` helper uses system FFmpeg. License/notice cleanup in the repository is handled separately; do not link obsolete license files from documentation.
- `branch: dev` payload and branch-selected runtime downloads: removed. The app always runs the pinned fork source.
- Legacy Ingress and legacy password/admin options; `branch` option; external plaintext MQTT and `allow_insecure_mqtt`: removed or rejected as described above.
- S6 Overlay, Bashio, bundled MQTT tools/broker and unused video/audio device mappings: not present in the v6 image.

## Verification gaps

This document is based on configuration, pinned source and local checks; it is not a live-system proof. Open gaps include: no current Docker/guest run for this documentation consolidation; no fresh-install acceptance of the final `2026.12.8` candidate; real Ring login/2FA, devices, audio/video, snapshots and recordings are unverified; the browser test is skipped without `CHROME_BIN`; fork audit follow-ups (security headers including `X-Powered-By`, explicit Origin/preflight tests, timer-cleanup test, development dependency findings, `govulncheck`) remain tracked in [FORK-AUDIT.md](FORK-AUDIT.md); effective AppArmor/Protection Mode/UID/capabilities depend on the target host and were not measured here. T1/T7/T11 and final candidate evidence will update release documentation later. See [Test Report](TEST-REPORT.md) and [Release Evidence](RELEASE.md).
