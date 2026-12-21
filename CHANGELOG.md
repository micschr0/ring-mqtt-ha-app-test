# Changelog

All dates are UTC and correspond to the source commit dates in this repository where available. The current app version remains `2026.12.8`; documentation date `2026-12-21`; candidate source base `integration/v6-main` commit `0c4585f` plus current T1/T7/T11 changes (not final local `main`, no current-HEAD acceptance run claimed).

## 2026.12.8 (2026-12-07; documentation consolidation 2026-12-21)

- Switched the AMD64 source package to the pinned Ring-MQTT v6 fork `960b199afd02e36aa1d8c4badbde92807a92fe54`, which includes the `ws` `8.23.1` fix. The repository URL, app slug and configuration schema identity remain unchanged.
- Builds the Go `ringstream` helper from the same verified fork archive and uses system FFmpeg (`ffmpeg=9.1-r0`, `ffmpeg-libs=9.1-r0`) with pinned `aom-doc=3.15.3-r0`/`rav1e-doc=0.8.1-r0` license documents instead of bundled go2rtc. Removed the standalone go2rtc companion and the retired `branch: dev` payload.
- Requires stable Supervisor `2026.12.0` or newer and AMD64 only; AArch64, armhf and armv7 are retired. [`supervisor_api_tcp`](ring-mqtt/DOCS.md#manifest-fields) is `false`, `init: true` and `boot: manual`.
- Restricted MQTT to local plaintext `core-mosquitto:1883` or external `mqtts://` with verifying TLS; removed `allow_insecure_mqtt`, `branch`, `legacy_ingress_password` and `legacy_ingress_admin_ids`.
- Retired the old automatic RTSP password default: empty or incomplete `livestream_user`/`livestream_pass` keeps `ringstream` on loopback only; network RTSP requires an explicit pair. `stream_Source` is credential-free since `2026.12.7`.
- v6 alarm discovery no longer stores a literal `disarm_code`; the app ignores retained command deliveries and validates non-retained JSON disarm commands.
- Current image metadata emits `io.hass.type="app"`, `io.hass.name="Ring-MQTT"`, `io.hass.description`, `io.hass.version`, `io.hass.arch="amd64"` and OCI title/description/version/licenses/source/revision labels; `ports_description` documents the optional RTSP port. App-side [`ring-mqtt/web-hardening.mjs`](ring-mqtt/web-hardening.mjs) disables `X-Powered-By` and adds `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: SAMEORIGIN` and `Permissions-Policy`, covered by fork-fixture tests and `verify-amd64` assertions.
- The multi-stage Dockerfile installs manifests before app source, uses BuildKit cache mounts for APK, npm and Go, verifies the fork archive and enforces a **400 MiB** AMD64 image size budget check in `verify-amd64` (actual local image build/size unverified). CI has pull-request-only concurrency cancellation, restored npm cache and the pinned Renovate validator; [`renovate.json`](renovate.json) covers all documented pin surfaces without automerge. Old-test disposition and fork follow-ups are mapped in [Security Parity](docs/SECURITY-PARITY.md).
- Repository license/notice cleanup and non-publishing release-evidence groundwork landed locally: [`LICENSE`](LICENSE) keeps MIT and the upstream copyright line and adds `Copyright (c) 2026 micschr0 contributors`; obsolete go2rtc MIT license notice under `LICENSES/` was removed (`LICENSES/Apache-2.0.txt` remains for Apache-2.0 test/schema material); [`docs/RELEASE-ARTIFACTS.md`](docs/RELEASE-ARTIFACTS.md), the non-publishing [release-evidence workflow](.github/workflows/release-evidence.yml) with pinned tools covered by Renovate and `test/verify-pins.py` (including consistent Cosign pins across release-evidence and both manual E2E workflows and Buildx version/SHA-256 in `run-metadata.json`), the [license/notice collector](test/collect-licenses.py) that verifies and archives repository `LICENSE`, `LICENSES/Apache-2.0.txt` and `LICENSES/rav1e-BSD-2-Clause.txt` and enforces AOM/rav1e custom-license evidence, and its [10 unit tests](test/test_collect_licenses.py) exist and pass locally. No actual OCI/release-evidence workflow run, SBOM/provenance/signature artifact or real built-image license/notice archive has been generated or verified, and distribution remains separately gated.
- **2026-12-21 release-evidence and E2E pin hardening:** the release-evidence OCI build output now sets `name=ring-mqtt-app:${APP_VERSION}` so BuildKit emits SPDX/SLSA attestation subjects matching the platform manifest, with strict empty/mismatch subject rejection and OCI verifier plus workflow policy regression tests; both manual E2E workflows now use workflow-level `COSIGN_VERSION`/`COSIGN_SHA256` env pins (installer via `env.COSIGN_VERSION`, binary check via `$COSIGN_SHA256`), and the Renovate E2E Cosign manager uses a small adjacent-line env-pair pattern with no arbitrary middle capture, covered by synthetic pin-parser tests and an offline replacement regression test. No external workflow run is claimed for these changes.
- **2026-12-21 documentation consolidation and T1/T11 acceptance preparation:** rewrote versioned documentation in English for the `2026.12.8` consolidation candidate; added complete options/manifest reference, [Operations](docs/OPERATIONS.md), [Architecture](docs/ARCHITECTURE.md), [Migration](docs/MIGRATION.md), [Threat Model](docs/THREAT-MODEL.md), [Security Assessment](docs/SECURITY-ASSESSMENT.md), [Test Report](docs/TEST-REPORT.md), [Upstream Strategy](docs/UPSTREAM-STRATEGY.md), [Security Parity](docs/SECURITY-PARITY.md), private reporting guidance in [SECURITY.md](SECURITY.md), community files, `.gitleaks.toml`, `test/check-docs.py` and workflow logic tests. `verify-supervisor-app.yml` now dynamically binds the triggering candidate commit and `ring-mqtt` tree via the public GitHub API, pins the build-repaired `2026.12.1` acceptance baseline (commit `b7030f2`, tree `fba0adf`; direct child of the original authentic source baseline `0979af3`/tree `20047ef` with only `ring-mqtt/Dockerfile` `busybox=1.37.0-r32` to `1.37.0-r35` for Alpine v3.24, repaired 2026-12-21), checks in-place update/options filtering/private state/restore, and adds a separate clean-guest fresh `2026.12.8` matrix job. No current-HEAD GitHub Actions, Docker image build or Supervisor guest run is claimed; historical `2026.12.7` runs are supporting evidence only and the current candidate acceptance row remains open in [Release Evidence](docs/RELEASE.md#evidence). T7 license and release-evidence work is verified locally as recorded in [Release Artifacts](docs/RELEASE-ARTIFACTS.md) and [Test Report](docs/TEST-REPORT.md); no actual OCI/release-evidence run, SBOM/provenance/signature artifact or real image license archive has been generated or verified, and distribution remains separately gated.

## 2026.12.7 (2026-12-06)

- MQTT publishes only the RTSP address in `stream_Source`; RTSP authentication remains required. Existing live and recorded cameras need the credential-free address plus separate credentials; see [App Documentation](ring-mqtt/DOCS.md#cameras-and-recordings).

## 2026.12.6 (2026-12-06)

- Added opt-in diagnostic messages: `debug` enables selected startup and MQTT status messages in the app log. Diagnostic output remains off by default.

## 2026.12.5 (2026-12-06)

- Simplified the AMD64 build to a single Docker build stage for app and go2rtc source. That build pinned fork state `ef14c45` and checked the source archive and RTSP hardening marker.
- App identity, options and runtime dependencies remained unchanged. (Superseded by the source-only v6 recipe in `2026.12.8`.)

## 2026.12.4 (2026-12-06)

- Source-built AMD64 preview with unchanged slug; Supervisor `2026.12.0` or newer builds the pinned Ring-MQTT fork.
- Ring login runs through the HA admin ingress. Runtime used system FFmpeg and a hardened go2rtc build from the fork.
- New Supervisor and MQTT requirements; review the [upgrade notes](ring-mqtt/DOCS.md#upgrade-from-2026121) before updating an existing install.

## 2026.12.1 (2026-12-05)

- Ring-MQTT test identity with its own CalVer; upstream Ring-MQTT remains `5.9.3`.
- Ring login restricted to the Supervisor peer; RTSP authenticated by default; external host port remains off.
- No video device access for Ring-MQTT. MQTT TLS and read-only certificate mount preserved; plaintext to foreign brokers required opt-in.
- Private state files protected more restrictively, default debug disabled, build sources and npm graph pinned. Startup does not load mutable branch states.
- Removed the separate go2rtc companion and the historical HEVC patch. Integrated stable go2rtc `1.10.0` included the published HEVC fix.
- Historical migration and acceptance notes were superseded by the current [Migration](docs/MIGRATION.md) and [Release Evidence](docs/RELEASE.md) documents.
