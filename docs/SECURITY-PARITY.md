# Ring-MQTT v6 security and test parity

Date: 2026-12-21. App version: `2026.12.8`. Pinned fork:
`960b199afd02e36aa1d8c4badbde92807a92fe54` (`micschr0/ring-mqtt`).
Supervisor reference: tag `2026.12.0`, commit
`8ee64eb99ba042c58a0321e11d3af9f88bce7599`.

This document records what was verified locally and in CI source, what changed
from the superseded v5 overlay, and what remains a fork or runtime follow-up.
The separate fork checkout was not edited.

## T3: launcher, app metadata and health

### Image metadata and manifest

`ring-mqtt/Dockerfile` now starts with `# syntax=docker/dockerfile:1` and emits
the current Home Assistant app labels:

| Label | Value |
| --- | --- |
| `io.hass.type` | `app` |
| `io.hass.name` | `Ring-MQTT` |
| `io.hass.description` | `Connect Ring devices to Home Assistant over MQTT.` |
| `io.hass.version` | `${BUILD_VERSION}` (`2026.12.8`) |
| `io.hass.arch` | `amd64` |
| `org.opencontainers.image.title` | `Ring-MQTT` |
| `org.opencontainers.image.description` | `Connect Ring devices to Home Assistant over MQTT.` |
| `org.opencontainers.image.version` | `${BUILD_VERSION}` |
| `org.opencontainers.image.licenses` | `MIT` |
| `org.opencontainers.image.source` | `https://github.com/micschr0/ring-mqtt-ha-app-test` |
| `org.opencontainers.image.revision` | `${BUILD_REVISION}` (default `unknown`; workflow supplies `GITHUB_SHA`) |

`verify-amd64.yml` asserts this exact label set and passes `BUILD_REVISION` as
a build argument rather than overriding the label. The source-only build,
Node/Go/BuildKit/APK pins and `ARG BUILD_VERSION` stay unchanged.

`ring-mqtt/config.yaml` keeps `boot: manual` and `init: true` and adds
`ports_description` for `8554/tcp`:

> Optional LAN RTSP streaming. Use only with explicit RTSP credentials and
> restricted network access.

The Supervisor 2026.12.0 manifest schema test (`test/supervisor-schema.py`)
passes with the manifest, including the repository identity and security
rating `7`.

### `init: true` semantics (source-level verification)

Verified from the official Supervisor `2026.12.0` tree:

- `supervisor/apps/validate.py` declares
  `vol.Optional(ATTR_INIT, default=True): vol.Boolean()`.
- `supervisor/apps/model.py` exposes `default_init` as `self.data[ATTR_INIT]`.
- `supervisor/docker/app.py` passes `init=self.app.default_init` to the Docker
  SDK container run call.

The Docker `init` option inserts Docker's init process (tini) as PID 1, which
reaps zombies and forwards signals. The v6 image has no S6/Bashio; its
entrypoint is `node supervisor.mjs` and the launcher starts `ring-mqtt.js` with
the validated environment. This is a source-level verification of the manifest
and Supervisor code, not a live Supervisor run.

### Health and watchdog gap

Health supervision is deliberately manual in v6:

- `boot: manual`; the app is not required to start with Home Assistant.
- There is no `watchdog` URL in `config.yaml`, no `/healthz` endpoint, and no
  automatic HTTP liveness restart by Supervisor.
- The available observation path is the Supervisor ingress state/logs:
  the admin-gated `/get-state` response reports `connected` and `displayName`,
  and container stdout/stderr remain visible in Supervisor app logs. HTTP
  probes from outside Supervisor ingress are rejected with `403`.
- A stopped or hung Node process is not restarted by an app-level watchdog; the
  container lifecycle/process reload remains the operator's path. Adding a
  Supervisor watchdog or a bounded health endpoint is a separate design change.

## T4: container privileges and process environment

### Privilege boundaries and Protection Mode assumptions

The image intentionally runs as the base image default root: there is no
`USER` instruction in `ring-mqtt/Dockerfile`. `verify-amd64.yml` rejects a
future `USER` instruction so that the launcher's root-owned `/data` and
runtime layout assumptions stay explicit. The concrete manifest boundaries are:

- No `host_network`, `host_pid`, `host_ipc`, `host_uts`, `full_access`,
  `docker_api`, `privileged` capabilities, `devices`, `video`, `audio`,
  `gpio`, `usb`, `uart` or `kernel_modules` grants. Supervisor defaults apply
  for the omitted fields; all of these are `false`/empty in the 2026.12.0
  schema.
- No `supervisor_api_tcp`; `config.yaml` explicitly sets it to `false`.
  Supervisor does not inject `SUPERVISOR_TOKEN`/`HASSIO_TOKEN`; the launcher
  deletes those variables and `SUPERVISOR_SOCKET` before importing fork code.
- Supervisor mounts `/data` read-write and the Supervisor API socket directory
  (`/run/supervisor/api`, containing `supervisor.sock`) read-only, with
  `SUPERVISOR_SOCKET` naming that socket. `map` contains only `ssl` with
  `read_only: true`, so `/ssl` is read-only.
- `apparmor` is not disabled in the manifest (Supervisor default `true`). In
  Supervisor 2026.12.0 source, AppArmor is applied via the default profile when
  available and `apparmor=unconfined` only when the host has no AppArmor or the
  manifest disables it. Supervisor also passes its default Docker security
  options and capability set (with optional host feature-flag drops).
- Effective UID, effective Linux capabilities, seccomp/AppArmor attachment,
  mount flags and Protection Mode status must be checked on the target host
  with Protection Mode enabled. No live container was started locally (the
  local Docker daemon can build scratch images but cannot start containers
  because of the runc/session keyring restriction); external run 50904493066
  passed synthetic Supervisor guest checks on candidate `d6efb31`/tree
  `8f88ce`, but effective UID, capabilities, AppArmor/Protection Mode and mount
  flags on a target host are not live-verified here. The `/data` state file
  and HTTP controls are covered by synthetic tests.

### Environment filtering audit

| Boundary | Behavior | Executable coverage |
| --- | --- | --- |
| Launcher (`ring-mqtt/supervisor.mjs`) | Sets umask `0077`, deletes `SUPERVISOR_SOCKET`, `SUPERVISOR_TOKEN`, `HASSIO_TOKEN` before dynamically importing `mqtt-options.js` and the fork; rejects ambient `MQTTJS_SOCKS_PROXY`; validates Supervisor version and local MQTT service | `test/supervisor-startup.mjs` injects all three variables plus a synthetic `DEBUG=*` environment and asserts they are absent in the child, and an import-order probe proves `mqtt-options.js` is not loaded before cleanup/umask; fork requests are only `/info` and `/services/mqtt` over the socket |
| Fork config (`lib/config.js`) | `doMqttDiscovery()` deletes `HAMQTTUSER` and `HAMQTTPASS` after use; debug prints `<hidden>` for passwords | `test/fork-security.mjs` runs `doMqttDiscovery()` in an isolated child and asserts both variables are deleted and synthetic credentials do not appear in diagnostics; fork `test/media-environment.test.js` runs in `test/fork-tests.sh` |
| Fork media helper (`lib/utils.js`) | `mediaEnvironment()` returns `{ PATH: process.env.PATH }` only | `test/fork-security.mjs` sets unrelated secret variables and asserts the exact object |
| Ringstream launcher (`lib/streamer.js`) | Passes only `PATH` plus `RING_RTSP_USER`/`RING_RTSP_PASS` (when both configured) to the helper; credentials stay out of argv | `test/fork-security.mjs` runs a synthetic helper executable and inspects its real `process.env` and argv: no other variables and no credential in argv |
| Go FFmpeg child (`ringstream/ffmpeg.go`) | `mediaCommand` sets `cmd.Env = []string{"PATH=" + os.Getenv("PATH")}` | Fork `ringstream/auth_test.go:TestMediaChildEnvironment` runs in `test/fork-tests.sh` (`go test ./...`); `test/fork-security.mjs` also asserts the source invariant and test presence |

Local gap: container start, MQTT broker connection, RTSP listener behavior and
the full Go helper were not exercised locally because Docker cannot start
containers here. `test/fork-tests.sh` exercises the fork's Node and Go tests on
the host, and `test/fork-fixture.sh` exercises the launcher and hardened HTTP
service on the host. On candidate `d6efb31`/tree `8f88ce`, `verify-amd64` run
[50904493376](https://github.com/micschr0/ring-mqtt-ha-app-test/actions/runs/50904493376)
passed the synthetic container checks and `verify-supervisor-app` run
[50904493066](https://github.com/micschr0/ring-mqtt-ha-app-test/actions/runs/50904493066)
passed the media-helper checks; the app still did not connect to the MQTT
broker because the synthetic test used no Ring token.

## T13: app-side HTTP security parity

### What `web-hardening.mjs` adds without editing the fork

`ring-mqtt/web-hardening.mjs` is copied into the image and imported by
`ring-mqtt/supervisor.mjs` immediately before `ring-mqtt.js`. It imports the
fork's exported `./lib/web-service.js` singleton and:

1. Calls `app.disable('x-powered-by')`.
2. Wraps `app.handle` before route dispatch so every application response,
   including the fork's `403` ingress rejections, `413` body-limit responses
   and error handler responses, carries:
   - `Cache-Control: no-store`
   - `X-Content-Type-Options: nosniff`
   - `Referrer-Policy: no-referrer`
   - `X-Frame-Options: SAMEORIGIN`
   - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
3. Removes any `X-Powered-By` header before the original handler runs.

`X-Frame-Options: SAMEORIGIN` keeps the app usable in the Home Assistant
ingress iframe (same origin). No restrictive CSP was added because the fork's
login page uses inline scripts/styles; a CSP compatible with that page is a
fork follow-up. `test/fork-security.mjs` verifies the hardened singleton serves
the admin login page with `200`, the expected title and all headers, and
returns no `X-Powered-By`. `verify-amd64.yml` repeats the header assertions on
the synthetic container request.

### Security feature map from the v5 overlay to v6/fork

| Old overlay feature | v6/fork implementation | Executable v6/fork coverage |
| --- | --- | --- |
| Ingress peer only (`172.30.32.2` / IPv4-mapped) | Fork `ingressAdmin`: trusted peer, 32-hex `X-Remote-User-Id`, `system-admin` in `X-Remote-User-Groups` | `test/fork-security.mjs`: both trusted peers and comma-separated group accepted; wrong peer, loopback, `::1`, forged `X-Forwarded-For`, wrong/missing group, invalid/missing user `403`; `test/supervisor-startup.mjs` rejects old Supervisor versions |
| `Cache-Control: no-store` | Fork route middleware plus `web-hardening.mjs` wrapper for every response | `test/fork-security.mjs` checks `200`, `403` and `413`; fork `test/local-compatibility.test.js`; `verify-amd64.yml` |
| POST requires `X-Ring-Mqtt-Login` | Fork requires exact `X-Ring-Mqtt-Login: 1` on POST; browser form sends it | `test/fork-security.mjs` rejects missing and wrong values; fork `test/local-compatibility.test.js`; secret/attempt tests never return tokens |
| Body and login limits | Fork: 8kb URL-encoded/JSON parser limit; 10 login attempts per, 5-minute expiry map per ingress user; 16 concurrent attempts; 256 owner cap; login timers `.unref()` and cleaned through `finishAttempt` | `test/fork-security.mjs`: `413` for oversized forms/JSON; 10 attempts then `429`, independent other user, still `429` at 299,999 ms and allowed after 300,001 ms via mocked `Date.now`; fork `test/local-compatibility.test.js` and `login-persistence.test.js` in `test/fork-tests.sh`; timer-cleanup test remains a fork follow-up |
| Attempt isolation / 2FA ownership | Fork attempts are UUID-keyed with owner, code match and one-time completion | `test/fork-security.mjs`: wrong owner cannot complete another attempt, wrong code leaves attempt usable, replay rejected, successful token never appears in JSON; fork `test/local-compatibility.test.js` and `login-persistence.test.js` |
| State file `0600` and `O_NOFOLLOW` | Fork `lib/state.js` opens with `O_RDONLY \| O_NOFOLLOW \| O_NONBLOCK`, chmods `0600`, writes with mode `0600` | `test/fork-security.mjs`: normalizes `0644` to `0600`, saves `0600`, symlink state path rejected without touching decoy, source invariants asserted; fork state tests in `test/local-compatibility.test.js` and `test/login-persistence.test.js` |
| MQTT option denylist, proxy and TLS | Fork `lib/mqtt-options.js` rejects protocol/host/port/path/socket/ws/lookup/agent options and `rejectUnauthorized=false`; Supervisor rejects non-local plaintext, ambient proxy, plaintext SOCKS/Unix-socket/WebSocket options and requires Supervisor MQTT service match | `test/fork-security.mjs`: denylist options, positional options, non-MQTT transport, TLS verification, missing key and TLS options on plaintext rejected; `test/supervisor-startup.mjs`: foreign host, wrong port, TLS with auto credentials, plaintext proxy/Unix/WebSocket, ambient proxy, wrong service host/port/TLS/credentials; mixed-case local host accepted |
| Environment filtering | Launcher deletes token/socket; fork config deletes `HAMQTTUSER`/`HAMQTTPASS`; fork media env and Go FFmpeg are `PATH` only; streamer adds only `RING_RTSP_USER`/`PASS` | `test/supervisor-startup.mjs`, `test/fork-security.mjs`, fork `test/media-environment.test.js`, fork `ringstream/auth_test.go:TestMediaChildEnvironment` in `test/fork-tests.sh` |
| Debug/log redaction | Launcher replaces the `debug` formatter/logger with a six-message allowlist and empty strings for `ring-mqtt`; ignores other namespaces; fork config uses `<hidden>`; fork device logger prefers `maskedMessage` (`<camera_info>`, `maskedMessage`) | `test/supervisor-startup.mjs` injects raw errors, format strings and synthetic secrets with `DEBUG=*` and asserts no secret or off-allowlist namespace appears; `test/fork-security.mjs` asserts MQTT discovery diagnostics hide the password; fork `test/media-environment.test.js` asserts MQTT diagnostics omit credentials; fork `test/recording-discovery.test.js` runs in `test/fork-fixture.sh` |
| RTSP credential masking | v6 publishes credential-free `stream_Source` (`rtsp://<host>:8554/<id>_live`); ringstream receives credentials via environment, gates LAN readers with auth, and keeps the child FFmpeg environment to `PATH` | Fork `test/recording-discovery.test.js` asserts synthetic username/password and encoded forms never appear in published camera info; fork `ringstream/auth_test.go` tests loopback-only incomplete credentials, authenticated LAN reader, `401` before activation and `403` publication denial; `test/fork-security.mjs` checks helper argv/environment; `verify-amd64` run 50904493376 checked helper control/RTSP startup and `verify-supervisor-app` run 50904493066 checked the media helper on the container network |
| `X-Powered-By` and HTTP security headers | App-side `ring-mqtt/web-hardening.mjs` (see above); no fork edit | `test/fork-security.mjs` and `verify-amd64.yml` header assertions |

### Superseded prototype tests and their v6 disposition

All old test paths refer to commit `bc40211` (the closed public-source
prototype).

| Old file | v6/fork coverage or justified retirement |
| --- | --- |
| `tests/app-security.test.mjs` | Ingress peer/admin checks, MQTT option/TLS policy, state privacy, RTSP credential-free publication and env restrictions are replaced by `test/fork-security.mjs` plus fork tests (`local-compatibility.test.js`, `recording-discovery.test.js`, `ringstream/*_test.go`) and `test/supervisor-startup.mjs`. Retired pieces: `ingressOnly` (v6 requires admin identity), `allow_insecure_mqtt` remote plaintext opt-in (v6 allows only local `mqtt://core-mosquitto:1883` or TLS), go2rtc `${VAR}` file-literal test (go2rtc is gone), auto-generated `/data/rtsp-password` (v6 uses explicit `livestream_user`/`livestream_pass` and ringstream auth), legacy Supervisor Basic fallback, and `rtspUserInfo` in discovery URLs (v6 URLs omit credentials). The old `maskRtspCredentials` log test is retired because the published URL no longer contains credentials; a dedicated fork log-masking test is still a follow-up. |
| `tests/web-service.test.mjs` | Covered by `test/fork-security.mjs` (headers, peer/admin gates, POST header, 8kb limit, rate limit/expiry, attempt isolation, no token responses) and fork `local-compatibility.test.js`/`login-persistence.test.js` in `test/fork-tests.sh`. Retired: `/healthz` (no health endpoint by design, see T3 gap) and Supervisor `2025.12` Basic fallback (v6 requires `2026.12.0+`). The old per-browser 32-hex nonce map is replaced by fork UUID attempts; explicit `Origin`/preflight rejection tests remain fork follow-ups. |
| `tests/image-smoke.sh` | Replaced by `verify-amd64.yml` source-only build/label/synthetic-start smoke and by host tests `test/fork-fixture.sh`/`test/fork-security.mjs`. Retired v5-only checks: S6/Bashio caches, `/tmp/.bashio`, `/data/rtsp-password`, mosquitto CLI scripts, go2rtc and dev image. The v6 smoke passed in `verify-amd64` run 50904493376; it was not run locally because Docker cannot start containers. |
| `tests/host-images.sh` | Multi-platform/pinned build orchestration is superseded by the T5/T10 pins, `verify-amd64.yml` (pinned BuildKit v0.35.2), `test/verify-pins.py` (official registry/APK checks) and the ported `test/verify-oci.py`/`test/test_verify_oci.py`. The app is AMD64-only (`arch: [amd64]`) so the four-platform matrix is retired; full SBOM/provenance export is not part of the v6 AMD64 CI smoke (the verifier itself is unit-tested). Build-context/secret exclusion is now checked by `test/check-build-context.sh`. |
| `tests/ringstream-smoke.mjs` | Core ringstream behavior lives in fork Go tests (`go test ./...`/`go vet ./...` in `test/fork-tests.sh`) plus Node `recording-discovery.test.js` and `test/fork-security.mjs`. `verify-amd64` run 50904493376 covers helper control `hello`, RTSP `OPTIONS`, and FFmpeg encoders in the synthetic container (passed in that run; not run locally). Full event-recording/transcode end-to-end smoke is not ported to the base CI fixture; it requires the container/image runtime and remains a CI-only/lab gap. |
| `tests/supervisor-smoke.mjs` | Replaced by the Unix-socket Supervisor fixtures in `test/supervisor-startup.mjs` and `verify-amd64.yml` (no bearer token required or accepted; `SUPERVISOR_SOCKET` only). `test/supervisor-startup.mjs` asserts all legacy token env vars are deleted and requests carry no `Authorization` header. The old HTTP port-80 bearer fixture is retired. |
| `tests/supervisor-schema.py` | Adapted as standalone `test/supervisor-schema.py` pinned to Supervisor 2026.12.0 commit `8ee64eb99ba0`, run in `.github/workflows/ci.yml`; validates app/repository manifests, unknown-key rejection, version sync and security rating. The old GitHub workflow matrix assertions were retired with the old workflow. |
| `tests/test_host_smoke.py` | Retired with `image-smoke.sh` and `host-images.sh` (it stubbed their Docker CLI calls and cleanup traps). The replacement logic/coverage is in `test/check-build-context.sh`, `test/test_verify_oci.py`, `test/supervisor-app-acceptance.sh` and `test/supervisor-lab-readiness.sh`; the new `verify-amd64.yml` shell has actionlint validation but no fake-Docker unit harness. |
| `tests/test_verify_oci.py` and `tests/verify-oci.py` | Ported to `test/test_verify_oci.py` and `test/verify-oci.py`, with an executable unittest main block and agent-instruction filenames added to the excluded OCI layer names plus a focused exclusion test. Runs in `.github/workflows/ci.yml`; all 13 tests pass locally. |
| `ring-mqtt/dev/login-log.test.mjs` | Retired with the old dev image and dev-only upstream patch. The pinned v6 fork does not include that OAuth patch (see follow-ups); its `test/local-compatibility.test.js` only covers reauth/outage recovery and OAuth token rotation, not the old 2FA 303/cross-origin/cookie-scope/diagnostic scenarios. |
| `ring-mqtt/dev/upstream.patch` | Retired because v6 builds the pinned fork directly and does not build a dev image. Its OAuth hardening (same-origin redirect/callback validation, scoped cookies, 2FA 303 GET follow without resending code, diagnostics redaction) is not present in the pinned fork as a whole and is listed as a fork follow-up below. |

### Remaining fork follow-ups (separate fork work)

1. Add the equivalent HTTP hardening (`app.disable('x-powered-by')`, headers
   and CSP compatible with the inline login page) and response-header tests to
   the fork itself, so parity does not depend only on the app-side wrapper.
2. Add explicit cross-site `Origin`/preflight tests and decide whether direct
   mode should reject unexpected `Origin` values instead of relying on the
   custom POST header/CORS; the current POST header is the fixed value `1`, not
   the old per-login nonce.
3. Add login timer cleanup tests covering completion, timeout, failure and
   `stop()` (documented in `docs/FORK-AUDIT.md`).
4. Update the development dependency graph in a separate fork commit for the
   four dev-only audit findings (`cross-spawn`, `minimatch`, `eslint`,
   `@eslint/config-array`); the production graph is clean (`npm audit
   --omit=dev` and `npm audit signatures` pass in `test/fork-fixture.sh`).
5. Run and keep the browser template test with `CHROME_BIN` in CI; it is
   skipped when unset.
6. Restore the old dev OAuth hardening and its tests in the fork: reject
   cross-origin OAuth redirects/callbacks, scope cookies by domain/path/security
   attributes and expiry, follow same-origin 2FA `303` as a bodyless `GET`,
   and keep cookies/bodies/tokens out of diagnostics. Source inspection of
   `lib/ring-client/rest-client.js` at the pin shows `SimpleCookieJar` without
   scoping and manual redirects that accept arbitrary locations, and
   `verify2fa` does not use `redirect: 'manual'`.
7. Add dedicated fork tests for RTSP/debug log masking (published credential
   freedom is tested; `maskedMessage`/debug logger masking and streamer
   environment isolation are covered in v6 tests, not yet in the fork's own
   suite), state symlink rejection, and MQTT option/streamer env invariants.
8. Correct the changelog statement about `aedes` remaining a test-only
   development dependency (`docs/FORK-AUDIT.md`).

## Unverified runtime gaps

- The local Docker daemon can build scratch/tooling images but cannot start
  containers (`runc`/session keyring error). Local container startup, effective
  UID/capabilities, AppArmor/Protection Mode, `/data`/`/ssl` mount flags,
  Supervisor socket permissions on a target host, host RTSP listener behavior
  and real MQTT broker connection were **not** measured locally. External
  candidate runs 50904493376 (`verify-amd64`) and 50904493066
  (`verify-supervisor-app`) exercised the image build with `RUN`, synthetic
  container startup, Supervisor socket queries, ingress/header checks, RTSP
  helper checks, Supervisor install/start/upgrade/restore and the synthetic
  broker reachability/options path; they did not prove a real Ring login or
  app MQTT connection.
- `verify-amd64.yml` and `verify-supervisor-app.yml` runtime paths passed in
  the external runs above, while `verify-supervisor-lab.yml` was not executed.
  `actionlint` passed for all workflows; acceptance/readiness logic tests are
  synthetic shell tests. `verify-supervisor-lab.yml`, real Ring/media/hardware,
  browser (`CHROME_BIN`), hosted Renovate/branch protection, runtime
  Protection Mode/AppArmor/UID/capability measurements and separate
  publication/distribution approval remain open; see
  [Release Evidence](RELEASE.md#evidence) and [Test Report](TEST-REPORT.md).
- No live Supervisor install/start/upgrade/restore was exercised locally
  (external run 50904493066 exercised it in disposable guests); Supervisor
  behavior cited above is source-level from tag `2026.12.0`.
- The fork browser test (`test/web-template.browser.test.js`) is skipped when
  `CHROME_BIN` is unset. The fork's full test suite (including Go tests and dev
  dependency tests) is run by `test/fork-tests.sh`; `test/fork-fixture.sh`
  runs the production-dependency security subset used by base CI.
- `npm audit --omit=dev` reports zero production vulnerabilities; the full
  audit still reports the four development-only findings described in
  `docs/FORK-AUDIT.md`.
- The fork has no independent RTSP credential-masking log test and no explicit
  OAuth redirect/cookie regression tests; these are listed as follow-ups rather
  than claimed as covered.
