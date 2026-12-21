# Ring-MQTT for Home Assistant

Ring-MQTT connects Ring devices to Home Assistant through MQTT and exposes live and recorded camera media through RTSP. This repository provides the v6 Home Assistant app **Ring-MQTT (AMD64-Vorschau)** version `2026.12.8` for **AMD64** with Supervisor `2026.12.0` or newer.

## Current status

- App version: `2026.12.8` (`stage: stable`, `boot: manual`).
- Consolidation candidate date `2026-12-21`: source base `integration/v6-main` commit `0c4585f` plus the current T1/T7/T11 changes. This is not a final local `main` state and no acceptance run for the current triggering HEAD is claimed.
- Build-repaired upgrade acceptance baseline: app `2026.12.1`, commit `b7030f26f3195890e3a00310bc05a0c7e62ccb5d`, package tree `fba0adf5f866b5e0df4e25dc43ce229463387113` (`stage: experimental`, old S6/Bashio overlay and upstream `tsightler` image). It is a direct child of the original authentic source baseline commit `0979af33180daa0c650c70f7ad7c4861ee608920` (tree `20047ef79389451b5b2486fe1b0531a1a335deea`) whose only change is `ring-mqtt/Dockerfile` `busybox=1.37.0-r32` to `busybox=1.37.0-r35` because Alpine v3.24 main removed r32 and provides r35 (repaired 2026-12-21); the workflow fetches this repaired commit/tree, not the unmodified original. Candidate source fork `960b199afd02e36aa1d8c4badbde92807a92fe54`.
- Canonical repository URL: `https://github.com/micschr0/ring-mqtt-ha-app-test`, without a suffix. It resolves to repository ID `0d33c41d` and full app ID `0d33c41d_ring_mqtt_test`.
- A `#amd64-preview` reference resolves to `dfa6ce54_ring_mqtt_test`; a local checkout resolves to `local_ring_mqtt_test`. Those are separate app identities with separate data and need an explicit migration, not a same-ID update.
- Only AMD64 is supported. AArch64, armhf and armv7 builds are deliberately retired.
- **Current candidate acceptance is open:** the `verify-supervisor-app` workflow now dynamically binds the triggering HEAD and runs two matrix jobs (`upgrade` from the build-repaired `2026.12.1` baseline and `fresh` `2026.12.8` install on a clean guest), but neither has been run for this candidate. Real Ring login, devices and audio/video media remain open. Historical `2026.12.7` runs are supporting evidence only, bound to their original commits. See [Release and acceptance evidence](docs/RELEASE.md#evidence) and [Test report](docs/TEST-REPORT.md).

## Source and build

This is a source-only Supervisor app: the manifest declares no `image` field, so Supervisor builds from the checked-out source package on install and update. The multi-stage [`Dockerfile`](ring-mqtt/Dockerfile) fetches the pinned fork commit from [`micschr0/ring-mqtt`](https://github.com/micschr0/ring-mqtt), verifies the commit ID and raw archive SHA-256 before extracting it, builds the Go `ringstream` helper from the same archive, installs production Node dependencies from the pinned lockfile with install scripts disabled (manifests before application source, with BuildKit cache mounts for npm, APK and Go), and installs system FFmpeg. Build tools, caches, dev dependencies, tests and the source archive stay out of the final runtime image. The image emits current app labels (`io.hass.type="app"`, `io.hass.name="Ring-MQTT"`, `io.hass.description`, `io.hass.version`, `io.hass.arch="amd64"`) and OCI metadata labels, the manifest carries `ports_description` for the optional RTSP port, and the launcher imports [`ring-mqtt/web-hardening.mjs`](ring-mqtt/web-hardening.mjs) to disable `X-Powered-By` and add `Cache-Control: no-store`, `nosniff`, `no-referrer`, `SAMEORIGIN` and `Permissions-Policy` headers; see [Security Parity](docs/SECURITY-PARITY.md). The actual image build and 400 MiB size measurement remain unverified locally.

Runtime pins: Node.js `24.23.0` on Alpine `3.25` (`sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54`), Go `1.27.5` (`sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e`), FFmpeg `9.1-r0`, Git `2.56.1-r0`, and fork commit `960b199afd02e36aa1d8c4badbde92807a92fe54` with archive SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14`. The GitHub AMD64 build pins BuildKit `v0.35.2` (`sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c`) and enforces a **400 MiB** AMD64 image size budget with `test/check-image-size.py`. Check the pins with `python3 test/verify-pins.py` and the fork with `test/fork-tests.sh`. Dependency updates are configured in [`renovate.json`](renovate.json), validated by the pinned official validator in CI, never automerged, and require maintainer branch protection for the `verify` check; CI uses a pull-request-only cancel-in-progress concurrency group and a restored npm cache. See [Architecture](docs/ARCHITECTURE.md), the [version table and APK pin rule](docs/RELEASE.md#versions-and-pins), [Upstream Strategy](docs/UPSTREAM-STRATEGY.md#pins-and-dependency-update-plan), and the [fork audit](docs/FORK-AUDIT.md).

## Requirements and install

- AMD64 Home Assistant OS with stable Supervisor `2026.12.0` or newer and the app Supervisor socket.
- A reachable MQTT broker and the Home Assistant MQTT integration using the same broker. Local plaintext is accepted only for `core-mosquitto:1883` through the Supervisor MQTT service; external brokers require `mqtts://` with certificate verification.
- For network RTSP clients, explicitly set both `livestream_user` and `livestream_pass`. Empty or incomplete credentials keep `ringstream` on loopback only.
- Add `https://github.com/micschr0/ring-mqtt-ha-app-test` under **Settings → Add-ons → Add-on Store → ⋮ → Repositories**, install **Ring-MQTT (AMD64-Vorschau)**, configure the options, start the app manually, and open its web interface as a Home Assistant administrator. The app rejects requests that do not come through Supervisor ingress with the administrator group.

Full options, manifest fields, MQTT policy, camera configuration and backup guidance are in the [app documentation](ring-mqtt/DOCS.md). Operational procedures are in [Operations](docs/OPERATIONS.md).

## Before updating

- From `2026.12.1` (original authentic source baseline commit `0979af3`/tree `20047ef`; acceptance uses the build-repaired `b7030f2`/tree `fba0adf` differing only in the `busybox` pin; and supporting historical `2026.12.7`): make an encrypted backup of the app and configuration outside the host, review the removed options (`branch`, `legacy_ingress_password`, `allow_insecure_mqtt`, and any leftover `legacy_ingress_admin_ids`), and keep the repository URL unchanged. Same-ID in-place update is the intended path for `0d33c41d_ring_mqtt_test`; `#amd64-preview` and local installations must be migrated explicitly.
- On update from `2026.12.1`, Supervisor validates and writes `/data/options.json` with the candidate schema: removed keys are ignored/filtered from the app-visible file, retained shared options are preserved, old string `debug: "false"` becomes boolean `false`, and private `/data/ring-state.json` content/mode `0600` is preserved. `/data/options.json` and whole-option digests can legitimately change; API metadata may retain stale keys until options are resaved.
- Since `2026.12.7`, `stream_Source` contains no credentials. The old automatic RTSP password default is retired: set both `livestream_user` and `livestream_pass` explicitly for network RTSP, otherwise `ringstream` stays on loopback. Update existing live and recorded cameras to use the credential-free `stream_Source` and enter the separate credentials in the camera integration.
- If an earlier build retained alarm codes or sensitive camera topics in MQTT, follow the cleanup and retained-discovery migration before using alarm controls. See [Migration](docs/MIGRATION.md), [Alarm discovery](ring-mqtt/DOCS.md#alarm-discovery-and-disarm-commands), and [Retained MQTT cleanup](docs/OPERATIONS.md#retained-mqtt-cleanup).
- The historical `2026.12.7`-to-`2026.12.8` upgrade is supporting evidence only, bound to its original commits; the current `2026.12.1` upgrade and fresh `2026.12.8` install workflow runs remain open. See [Release evidence](docs/RELEASE.md#evidence) for the exact workflow run required.

## Documentation

- [App options and manifest](ring-mqtt/DOCS.md)
- [Operations: logs, health, backup, rotation, cleanup](docs/OPERATIONS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Migration](docs/MIGRATION.md)
- [Release and acceptance evidence](docs/RELEASE.md)
- [Release artifacts and license evidence](docs/RELEASE-ARTIFACTS.md)
- [Threat model](docs/THREAT-MODEL.md)
- [Security assessment](docs/SECURITY-ASSESSMENT.md)
- [Test report](docs/TEST-REPORT.md)
- [Upstream and release strategy](docs/UPSTREAM-STRATEGY.md)
- [Security parity and test mapping](docs/SECURITY-PARITY.md)
- [Fork audit](docs/FORK-AUDIT.md)
- [Security policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Code of conduct](CODE_OF_CONDUCT.md)
- [Changelog](CHANGELOG.md)

## Security and license

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Do not post tokens, passwords, alarm codes, 2FA codes, stream URLs, device identifiers or raw logs in public issues. Keep Supervisor Protection Mode enabled, do not expose ingress port `55123`, and only publish host RTSP port `8554/tcp` on a trusted network with explicit credentials.

Ring-MQTT was created by Tom Sightler and contributors and is distributed under the MIT license; see [LICENSE](LICENSE). The repository license keeps the MIT terms, the upstream copyright line and adds `Copyright (c) 2026 micschr0 contributors`; the obsolete go2rtc MIT license notice under `LICENSES/` was removed (`LICENSES/Apache-2.0.txt` remains for Apache-2.0 test/schema material). T7 local work is verified: [Release artifacts and license evidence](docs/RELEASE-ARTIFACTS.md), the non-publishing [release-evidence workflow](.github/workflows/release-evidence.yml) with Renovate/`verify-pins.py`-covered tool pins, the [license/notice collector](test/collect-licenses.py) that verifies and archives repository `LICENSE`/`LICENSES/Apache-2.0.txt`/`LICENSES/rav1e-BSD-2-Clause.txt` and enforces AOM/rav1e custom-license evidence, and its [10 passing unit tests](test/test_collect_licenses.py) are present; see [Test report](docs/TEST-REPORT.md). No actual OCI/release-evidence workflow run, SBOM/provenance/signature artifact or real built-image license/notice archive has been generated or verified, and distribution remains separately gated by explicit approval.
