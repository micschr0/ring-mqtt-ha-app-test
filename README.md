# Ring-MQTT for Home Assistant

Ring-MQTT connects Ring devices to Home Assistant through MQTT and exposes live and recorded camera media through RTSP. This repository provides the v6 Home Assistant app **Ring-MQTT (AMD64-Vorschau)** version `2026.12.8` for **AMD64** with Supervisor `2026.12.0` or newer.

## Current status

- App version: `2026.12.8` (`stage: stable`, `boot: manual`).
- Documentation baseline: source commit `0edb41b`; consolidation date `2026-12-21`.
- Canonical repository URL: `https://github.com/micschr0/ring-mqtt-ha-app-test`, without a suffix. It resolves to repository ID `0d33c41d` and full app ID `0d33c41d_ring_mqtt_test`.
- A `#amd64-preview` reference resolves to `dfa6ce54_ring_mqtt_test`; a local checkout resolves to `local_ring_mqtt_test`. Those are separate app identities with separate data and need an explicit migration, not a same-ID update.
- Only AMD64 is supported. AArch64, armhf and armv7 builds are deliberately retired.
- Acceptance for real Ring login, devices, audio/video media, a fresh `2026.12.8` install and final candidate evidence is still open. See [Release and acceptance evidence](docs/RELEASE.md) and [Test report](docs/TEST-REPORT.md).

## Source and build

This is a source-only Supervisor app: the manifest declares no `image` field, so Supervisor builds from the checked-out source package on install and update. The multi-stage [`Dockerfile`](ring-mqtt/Dockerfile) fetches the pinned fork commit from [`micschr0/ring-mqtt`](https://github.com/micschr0/ring-mqtt), verifies the commit ID and raw archive SHA-256 before extracting it, builds the Go `ringstream` helper from the same archive, installs production Node dependencies from the pinned lockfile with install scripts disabled (manifests before application source, with BuildKit cache mounts for npm, APK and Go), and installs system FFmpeg. Build tools, caches, dev dependencies, tests and the source archive stay out of the final runtime image.

Runtime pins: Node.js `24.23.0` on Alpine `3.25` (`sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54`), Go `1.27.5` (`sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e`), FFmpeg `9.1-r0`, Git `2.56.1-r0`, and fork commit `960b199afd02e36aa1d8c4badbde92807a92fe54` with archive SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14`. The GitHub AMD64 build pins BuildKit `v0.35.2` (`sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c`) and enforces a **400 MiB** AMD64 image size budget with `test/check-image-size.py`. Check the pins with `python3 test/verify-pins.py` and the fork with `test/fork-tests.sh`. Dependency updates are configured in [`renovate.json`](renovate.json), validated by the pinned official validator in CI, never automerged, and require maintainer branch protection for the `verify` check. See [Architecture](docs/ARCHITECTURE.md), the [version table and APK pin rule](docs/RELEASE.md#versions-and-pins), [Upstream Strategy](docs/UPSTREAM-STRATEGY.md#pins-and-dependency-update-plan), and the [fork audit](docs/FORK-AUDIT.md).

## Requirements and install

- AMD64 Home Assistant OS with stable Supervisor `2026.12.0` or newer and the app Supervisor socket.
- A reachable MQTT broker and the Home Assistant MQTT integration using the same broker. Local plaintext is accepted only for `core-mosquitto:1883` through the Supervisor MQTT service; external brokers require `mqtts://` with certificate verification.
- For network RTSP clients, explicitly set both `livestream_user` and `livestream_pass`. Empty or incomplete credentials keep `ringstream` on loopback only.
- Add `https://github.com/micschr0/ring-mqtt-ha-app-test` under **Settings → Add-ons → Add-on Store → ⋮ → Repositories**, install **Ring-MQTT (AMD64-Vorschau)**, configure the options, start the app manually, and open its web interface as a Home Assistant administrator. The app rejects requests that do not come through Supervisor ingress with the administrator group.

Full options, manifest fields, MQTT policy, camera configuration and backup guidance are in the [app documentation](ring-mqtt/DOCS.md). Operational procedures are in [Operations](docs/OPERATIONS.md).

## Before updating

- From `2026.12.1` or `2026.12.7`: make an encrypted backup of the app and configuration outside the host, review the removed options, and keep the repository URL unchanged. Same-ID in-place update is the intended path for `0d33c41d_ring_mqtt_test`; `#amd64-preview` and local installations must be migrated explicitly.
- Since `2026.12.7`, `stream_Source` contains no credentials. Update existing live and recorded cameras to use the credential-free `stream_Source` and enter the separate credentials in the camera integration.
- If an earlier build retained alarm codes or sensitive camera topics in MQTT, follow the cleanup and retained-discovery migration before using alarm controls. See [Migration](docs/MIGRATION.md), [Alarm discovery](ring-mqtt/DOCS.md#alarm-discovery-and-disarm-commands), and [Retained MQTT cleanup](docs/OPERATIONS.md#retained-mqtt-cleanup).
- The `2026.12.7`-to-`2026.12.8` upgrade is recorded as supporting evidence only; see [Release evidence](docs/RELEASE.md#evidence) for the pinned historical run and open gaps.

## Documentation

- [App options and manifest](ring-mqtt/DOCS.md)
- [Operations: logs, health, backup, rotation, cleanup](docs/OPERATIONS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Migration](docs/MIGRATION.md)
- [Release and acceptance evidence](docs/RELEASE.md)
- [Threat model](docs/THREAT-MODEL.md)
- [Security assessment](docs/SECURITY-ASSESSMENT.md)
- [Test report](docs/TEST-REPORT.md)
- [Upstream and release strategy](docs/UPSTREAM-STRATEGY.md)
- [Fork audit](docs/FORK-AUDIT.md)
- [Security policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Code of conduct](CODE_OF_CONDUCT.md)
- [Changelog](CHANGELOG.md)

## Security and license

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Do not post tokens, passwords, alarm codes, 2FA codes, stream URLs, device identifiers or raw logs in public issues. Keep Supervisor Protection Mode enabled, do not expose ingress port `55123`, and only publish host RTSP port `8554/tcp` on a trusted network with explicit credentials.

Ring-MQTT was created by Tom Sightler and contributors and is distributed under the MIT license; see [LICENSE](LICENSE). Third-party component notices and source obligations apply to built outputs and must be reviewed before any distribution.
