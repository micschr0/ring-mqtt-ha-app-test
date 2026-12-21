# Changelog

All dates are UTC and correspond to the source commit dates in this repository where available. The current app version remains `2026.12.8`.

## 2026.12.8 (2026-12-07; documentation consolidation 2026-12-21)

- Switched the AMD64 source package to the pinned Ring-MQTT v6 fork `960b199afd02e36aa1d8c4badbde92807a92fe54`, which includes the `ws` `8.23.1` fix. The repository URL, app slug and configuration schema identity remain unchanged.
- Builds the Go `ringstream` helper from the same verified fork archive and uses system FFmpeg (`ffmpeg=9.1-r0`, `ffmpeg-libs=9.1-r0`) instead of bundled go2rtc. Removed the standalone go2rtc companion and the retired `branch: dev` payload.
- Requires stable Supervisor `2026.12.0` or newer and AMD64 only; AArch64, armhf and armv7 are retired. [`supervisor_api_tcp`](ring-mqtt/DOCS.md#manifest-fields) is `false`, `init: true` and `boot: manual`.
- Restricted MQTT to local plaintext `core-mosquitto:1883` or external `mqtts://` with verifying TLS; removed `allow_insecure_mqtt`, `branch`, `legacy_ingress_password` and `legacy_ingress_admin_ids`.
- Retired the old automatic RTSP password default: empty or incomplete `livestream_user`/`livestream_pass` keeps `ringstream` on loopback only; network RTSP requires an explicit pair. `stream_Source` is credential-free since `2026.12.7`.
- v6 alarm discovery no longer stores a literal `disarm_code`; the app ignores retained command deliveries and validates non-retained JSON disarm commands.
- **2026-12-21 documentation consolidation:** rewrote versioned documentation in English for app `2026.12.8` (source baseline `0edb41b`), added complete options/manifest reference, [Operations](docs/OPERATIONS.md), [Architecture](docs/ARCHITECTURE.md), [Migration](docs/MIGRATION.md), [Threat Model](docs/THREAT-MODEL.md), [Security Assessment](docs/SECURITY-ASSESSMENT.md), [Test Report](docs/TEST-REPORT.md), [Upstream Strategy](docs/UPSTREAM-STRATEGY.md), private reporting guidance in [SECURITY.md](SECURITY.md), community files, `.gitleaks.toml` and `test/check-docs.py`. Pins and historical evidence are preserved in [Release Evidence](docs/RELEASE.md). No new CI or guest run is claimed by this consolidation.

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
