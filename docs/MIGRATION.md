# Migration from 2026.12.1 to 2026.12.8

This guide covers the v6 transition for the Ring-MQTT Home Assistant app from the `2026.12.1` baseline (original authentic source app commit `0979af33180daa0c650c70f7ad7c4861ee608920`, package tree `20047ef79389451b5b2486fe1b0531a1a335deea`, stage `experimental`; the acceptance workflow fetches the build-repaired commit `b7030f26f3195890e3a00310bc05a0c7e62ccb5d`, `ring-mqtt` tree `fba0adf5f866b5e0df4e25dc43ce229463387113`, whose only change is `ring-mqtt/Dockerfile` `busybox=1.37.0-r32` to `busybox=1.37.0-r35` because Alpine v3.24 main removed r32 and provides r35, repaired 2026-12-21) to the current `2026.12.8` consolidation candidate, plus explicit migration from preview/local identities. The supporting historical `2026.12.7` baseline remains documented only as historical evidence. Documentation date: `2026-12-21`; candidate source base: `integration/v6-main` commit `0c4585f` plus current T1/T7/T11 changes; this is not a final local `main` claim. The acceptance workflow for the current triggering HEAD has not been run, no KVM/QEMU/sudo or Supervisor guest run was possible locally, and no push/CI run is claimed; see [Release Evidence](RELEASE.md#evidence) and [Test Report](TEST-REPORT.md).

## Identity matrix

| Entry point | Repository ID / full app ID | Relationship to `2026.12.8` |
| --- | --- | --- |
| `https://github.com/micschr0/ring-mqtt-ha-app-test` without suffix | `0d33c41d` / `0d33c41d_ring_mqtt_test` | Canonical supported identity. Updating in place from the `2026.12.1` baseline (original authentic `0979af3`/tree `20047ef`; acceptance uses build-repaired `b7030f2`/tree `fba0adf`, differing only in the busybox pin) under the same ID is the acceptance target path (and the historical `2026.12.7` path is supporting only). |
| `https://github.com/micschr0/ring-mqtt-ha-app-test#amd64-preview` | `dfa6ce54` / `dfa6ce54_ring_mqtt_test` | Separate preview identity and separate data. Not a same-ID update; explicit migration required. |
| Local app installed under slug `ring_mqtt_test` | `local_ring_mqtt_test` | Separate local identity and separate data. Not a same-ID update; explicit migration required. |
| Any `#branch` suffix or trailing `.git`/slash variation | Different repository ID | Different app identity; not the supported upgrade path. |

A Supervisor backup restore returns data to the same full app ID only. It is not a migration between identities and must not be used to move Ring tokens or MQTT state between them. Keep the repository URL unchanged for in-place updates. Never run two Ring-MQTT instances with the same Ring account and broker topic tree at the same time.

## Pre-update checks

1. Record the HA OS version, Supervisor version, Core version, architecture, current app version and full app ID. Do not record secrets in the notes.
2. Confirm **AMD64** and stable **Supervisor `2026.12.0` or newer**. Older Supervisor versions and Legacy Ingress are retired; aarch64, armhf and armv7 are deliberately retired. The original authentic `2026.12.1` baseline manifest still lists those platforms and used old S6/Bashio overlay files, but Supervisor `2026.12.0` on AMD64 installs that baseline (the build-repaired acceptance commit preserves the same manifest); the candidate is AMD64-only.
3. Create an encrypted Supervisor backup of the app and, separately when needed, Home Assistant Core configuration. Store it outside the host and confirm you know the restore key, app full ID and backup slug. Protect `options.json`, `ring-state.json`, `/ssl` key material and backup files as secrets.
4. Capture the structure (not values) of options, MQTT broker/port/TLS, topics, location filter, livestream setup, alarm usage, camera entities and referencing automations. Plan to compare entity IDs and options after the update. Note the current baseline option types: on `2026.12.1`, `debug` is a **string** and the schema contains `branch`, `legacy_ingress_password` and `allow_insecure_mqtt`; `legacy_ingress_admin_ids` was already retired in that baseline schema and is absent there. On the candidate, `debug` is a boolean and those retired keys are not in the schema.
5. Stop the old app before applying changes that alter MQTT credentials, alarm code, RTSP credentials or retained topics. Do not uninstall the canonical app when updating in place.
6. Confirm the source-build prerequisites: Supervisor needs network access to the pinned fork archive, official base images, Alpine packages, npm and Go modules during build. The app manifest has no `image` field.

## 2026.12.1 baseline upgrade semantics

The acceptance workflow pins the build-repaired `2026.12.1` app by commit `b7030f2` and package tree `fba0adf` under the canonical URL/ID `0d33c41d_ring_mqtt_test` and exercises an in-place `ha apps update` without uninstall. That commit is a direct child of the original authentic source baseline commit `0979af3`/tree `20047ef` (repaired 2026-12-21) whose only change is `ring-mqtt/Dockerfile` `busybox=1.37.0-r32` to `busybox=1.37.0-r35` because Alpine v3.24 main removed r32 and provides r35. The expected Supervisor `2026.12.0`/candidate behavior is:

- **Removed options are ignored/filtered by Supervisor.** On update, Supervisor keeps the persisted user options and writes `/data/options.json` through the candidate schema before starting the app. `AppOptions` ignores unknown keys and returns only schema keys, so `branch`, `legacy_ingress_password`, `allow_insecure_mqtt` and any legacy `legacy_ingress_admin_ids` are absent from the app-visible `/data/options.json`. Supervisor's API metadata may retain stale persisted keys until the options are saved again; do not expect an identical whole-options digest across schema changes, and resave/review options after the update if the API still shows retired keys.
- **Retained options are preserved.** Shared options (`mqtt_url`, `mqtt_options`, `enable_cameras`, `enable_modes`, `enable_panic`, `livestream_user`, `livestream_pass`, `disarm_code`, `location_ids`) keep their configured values. The old string `debug: "false"` is coerced by the candidate boolean schema to `false` in `/data/options.json`; other non-boolean legacy debug values can fail candidate validation, so set `debug` to `false`/`true` or remove the old value before updating.
- **Private state is preserved.** `/data/ring-state.json` keeps its content digest and mode `0600` across the update, and `/data` directory mode is retained. `/data/options.json` may legitimately change because of schema filtering/coercion; the workflow compares the private state file separately and records options-file and overall `/data` differences.
- **RTSP default changes.** `2026.12.1` generated a default app RTSP password. The candidate leaves `ringstream` on container loopback when `livestream_user`/`livestream_pass` are empty or incomplete; network RTSP requires an explicit credential pair, and since `2026.12.7` `stream_Source` is credential-free. Update RTSP consumers as described below.
- **Same-ID canonical path.** Update the canonical `0d33c41d_ring_mqtt_test` installation in place under `https://github.com/micschr0/ring-mqtt-ha-app-test` without suffix. The candidate store trigger is dynamically bound to the triggering HEAD commit and `ring-mqtt` tree via the public GitHub Git Data API; the baseline is pinned separately to build-repaired `b7030f2`/`fba0adf` (original authentic source `0979af3`/`20047ef` plus only the Alpine v3.24 `busybox=1.37.0-r35` Dockerfile pin update, 2026-12-21). The historical `2026.12.7` baseline (commit `1690cce`, tree `79e1208`, fork `f37a6b0`) is supporting evidence only and is not the current acceptance baseline.
- **Explicit migration for preview/local IDs.** `#amd64-preview` (`dfa6ce54_ring_mqtt_test`) and local (`local_ring_mqtt_test`) installations are separate app identities with separate data. They cannot be updated into `0d33c41d_ring_mqtt_test`; install the canonical app deliberately, set options, sign in again if needed and update broker/camera/automation consumers. Do not copy refresh tokens or restore another identity's backup into the canonical ID.
- **Fresh installation coverage.** The acceptance workflow includes a separate `fresh` matrix job on its own disposable clean HAOS guest, independent of the upgrade guest. It verifies store offer `2026.12.8` stable under the canonical URL/ID, fresh install with exact default options (`enable_cameras: false`, `debug: false`, no removed keys), retention of defaults with only the synthetic test broker URL changed, `ring-state.json` normalization to mode `0600`, start/admin-ingress readiness and the candidate fork marker. It refuses a pre-existing install or app data directory and does not uninstall a baseline in a dirty path. This path is prepared but not yet run (see gaps below).

## Option and policy changes

Review and save the options explicitly. New defaults do not rewrite stored values automatically; retired keys are removed from the schema. On update from `2026.12.1`, Supervisor filters removed keys when it writes `/data/options.json`; review saved options in the UI or API afterwards and remove stale keys if shown.

| Option / policy | Change in v6 | Action |
| --- | --- | --- |
| `branch` | Retired. There is no `dev` payload or branch selection; the app always runs the pinned v6 fork with system FFmpeg. Present in the original authentic `2026.12.1` schema (unchanged in the build-repaired acceptance tree); ignored/filtered by the candidate. | Remove the key. |
| `legacy_ingress_password` | Retired with Legacy Ingress. Present in `2026.12.1`; ignored/filtered by the candidate. | Remove the key. |
| `legacy_ingress_admin_ids` | Retired; Supervisor-supplied admin identity and `system-admin` group are authoritative. Already absent from the `2026.12.1` baseline schema (documented as no longer evaluated) and absent from the candidate. | Remove any leftover key from older installations. |
| `allow_insecure_mqtt` | Retired. External plaintext brokers and disabled TLS verification are no longer accepted. Present in `2026.12.1`; ignored/filtered by the candidate. | Remove the key; configure TLS for external brokers. |
| `debug` | Boolean on the candidate, default `false`. On `2026.12.1` this option is a string; old `"false"` coerces to boolean `false`, while invalid/non-boolean values can block startup. Enables only the fixed safe status-message allowlist. | Set/keep `false` unless diagnosing; use [Operations](OPERATIONS.md#logging-and-debug). |
| `mqtt_url` | Plaintext only to Supervisor service `core-mosquitto:1883`; external brokers require `mqtts://` with explicit credentials. `auto_hostname` is obsolete. | Replace legacy `auto_hostname` with `core-mosquitto:1883` for local Mosquitto or an explicit `mqtts://` broker. Percent-encode credentials. |
| `mqtt_options` | TLS file options (`ca`, `cert`, `key`, `pfx`) allowed with `mqtts://` only; transport-changing options, SOCKS/Unix/WebSocket proxies and disabled certificate verification rejected. | Keep empty unless needed; move TLS files under `/ssl` read-only mount and keep verification enabled. |
| `enable_cameras` | Manifest default `false`; enables cameras/chimes/intercoms, polling, snapshots, media and `ringstream`. On fresh installs the default is `false`; retained configured value is preserved on update. | Set intentionally; real login may still subscribe to Ring events. |
| `enable_modes`, `enable_panic` | Both default `false`; enable modes panel and panic switches. | Keep off during initial tests to avoid unintended commands. |
| `livestream_user` / `livestream_pass` | Old automatic default password retired. Empty/incomplete pair keeps `ringstream` on loopback only; network RTSP requires both explicit values. | Remove old generated credential assumptions; set an explicit pair if network RTSP is needed. |
| `disarm_code` | Literal code no longer written into v6 alarm discovery; validated inside non-retained command handling. | Review alarm migration below; if a previous build retained the code, rotate it. |
| `location_ids` | Discovery filter only; not a write lock. | Review list; empty means all account locations. |
| RTSP host port | `8554/tcp` is declared optional and unmapped by default (`ports: 8554/tcp: null`). | Leave unmapped unless a trusted LAN/VPN client needs it with explicit credentials. |

Removed options may remain in a restored older backup. Before starting the v6 app with restored data, remove them from the app options and save. Stored Supervisor options that are no longer in the schema are not converted into new security settings.

## RTSP and camera updates

The old automatic default RTSP password is retired. In v6:

- If `livestream_user` or `livestream_pass` is empty/incomplete, `ringstream` binds RTSP to `127.0.0.1` inside the app container and is not reachable from Home Assistant Core or other network clients.
- For network RTSP, set both `livestream_user` and `livestream_pass` explicitly, restart the app, and keep the host port `8554/tcp` unmapped unless required on a trusted network.
- Since `2026.12.7`, the `stream_Source` attribute in camera info is credential-free: `rtsp://<app-host>:8554/<deviceId>_live` for live and `rtsp://<app-host>:8554/<deviceId>_event` for recorded events. It contains no username or password.
- In Home Assistant Generic Camera, use the credential-free `stream_Source` and enter the separate username and password fields. Do not leave credentials embedded in the stream URL or templates.
- For recorded playback, first choose an event in the event selector (for example `Ding 1`), replace `_live` with `_event` in a second source, and avoid a `Transcoded` option on the first attempt because it can trigger an additional Ring job.
- Update every existing camera integration, template or automation that embeds the old URL with credentials. Restart the app after changing RTSP options and update consumers accordingly. An update cannot remove old credential copies from Home Assistant history, backups or other MQTT clients.
- Rotate the old livestream credentials after migration and remove old URLs where possible. RTSP is unencrypted; do not expose it to guests or untrusted networks.

Camera info retention changed in `2026.12.6`: camera info is published without retain in current builds. Only if an earlier build retained such messages in the broker, stop the old producer and publish an empty retained payload to each exact affected camera topic under the camera's device prefix (`info/state`, `wireless/attributes`, `motion/attributes`, `ding/attributes`, `event_select/attributes`, `snapshot/image`, `snapshot/attributes`). Leave unrelated topics intact. See [Retained MQTT cleanup](OPERATIONS.md#retained-mqtt-cleanup).

## Alarm discovery and retained topics

Older retained state can outlive an app update. The v6 fork at `960b199` publishes alarm discovery without a literal `disarm_code` (using `REMOTE_CODE`/`REMOTE_CODE_TEXT` and a command template), ignores retained command deliveries, and requires non-retained JSON disarm commands when a code is configured. However, an earlier producer may already have stored the code in a retained broker topic.

If a previously used build retained the alarm code:

1. Stop the old producer. Keep affected Home Assistant alarm controls and automations out of use until migration is verified.
2. Start the upgraded producer and inspect each affected retained alarm discovery topic for a replacement without the literal code. An offline hub can delay discovery and leave an old payload in place.
3. If safe in-place replacement cannot be confirmed, stop the upgraded producer and publish an **empty retained payload** only to each affected old `homeassistant/alarm_control_panel/<locationId>/<deviceId>_<entity>/config` topic. Leave all other topics untouched. Clearing a discovery topic can remove the Home Assistant entity and its registry settings; prefer verified in-place replacement when possible.
4. Change any code that was previously retained, then start or restart only the upgraded producer. Wait for expected alarms to rediscover with the same `unique_id`.
5. Before re-enabling controls, verify every affected topic either contains replacement discovery without a secret or, if unused, has no retained payload.

With `disarm_code` configured, Home Assistant prompts for the code and sends a non-retained command. Direct MQTT clients must send non-retained JSON with `action: DISARM` and the configured code as a string, for example `{"action":"DISARM","code":"0042"}`. Without a configured code, plain `DISARM` without retain works. Non-retained commands can still appear in MQTT debug logs.

**Rollback caution:** do not start a version that retains the literal `disarm_code` (including `55a4fa1`) while a code is configured. If rollback to such a version is required, stop the upgraded producer, unset the code before starting the older version, keep affected alarm controls out of use, and clear retained payloads only on the exact affected command topics before starting any version that processes retained commands.

## Backup restore and rollback

- **Before update:** take an encrypted Supervisor backup of the app (options, `/data`, image export) and separately of Home Assistant configuration if needed. Confirm the backup belongs to the canonical full app ID and record the restore key location. Protect snapshots, MQTT credentials, `/ssl` key material and any exported files.
- **Same-ID update:** keep the canonical repository URL, use Supervisor update/install for `0d33c41d_ring_mqtt_test`, and do not uninstall the app. A partial app restore restores the app's options and `/data` under the same ID; a full Home Assistant backup includes Core configuration and can revert Core-side entity customizations.
- **Explicit identity migration:** to move from `dfa6ce54_ring_mqtt_test` or `local_ring_mqtt_test` to the canonical identity, install the canonical app, set options deliberately, sign in again through the canonical ingress if needed, and update broker/camera/automation consumers. Do not copy refresh tokens or restore the old identity's backup into the new ID. Keep the old app stopped until the migration is verified, then remove it only after retaining any needed encrypted backup.
- **Restore:** restore through Supervisor only to the same full app ID. A partial restore of a `2026.12.1` backup restores the `2026.12.1` app package, its old-schema options (including string `debug` and retired keys) and its `/data`; re-update/clean options if you want the candidate again. A restored refresh token may be expired, rotated or revoked; if Ring rejects it, reauthenticate through ingress. Restored older options can include retired keys or an old alarm code; resolve them before re-enabling automations. Verify options, version, state file mode and entity IDs after restore.
- **Rollback:** stop the app, restore the pre-update backup/version under the same ID, and follow the alarm/command cleanup rules above if rolling back to a version that retains the code or processes retained commands. Check `/data/ring-state.json` mode `0600`, options, MQTT and RTSP consumers. Rolling back cannot undo actions already sent to Ring devices or the cloud.

## Rotation

- **Ring session:** reauthenticate the same account through administrator ingress; revoke old sessions/devices in Ring where possible. A restored token is not guaranteed to remain usable after rotation.
- **MQTT credentials:** rotate at the broker and in the app options together, restart, and verify the app reconnects. Rotate the Home Assistant MQTT integration credentials if they are separate.
- **MQTT TLS material:** replace CA/certificate/key files under `/ssl`, update `mqtt_options` if filenames change, restart, and confirm certificate verification stays enabled.
- **RTSP pair:** set a new explicit `livestream_user`/`livestream_pass` pair, restart, update every camera integration, and remove old credential-bearing URLs from consumers.
- **Alarm code:** change `disarm_code`, restart, clean any old retained discovery/command payloads, and verify alarm automations before re-enabling them.
- **Backups:** create a new encrypted backup after rotation and remove obsolete backups under your retention policy. Rotation cannot erase copies already in broker history, Home Assistant history or backups.

## Synthetic and device test checklist

Run synthetic checks first and keep real-device checks on an isolated test instance. Record only redacted evidence; never capture tokens, 2FA codes, passwords, alarm codes, private keys, real device/location IDs, private stream/recording URLs or unencrypted backups. This checklist is not evidence of completed acceptance.

**Synthetic/local checks (no real Ring account required):**

- [ ] `python3 test/check-docs.py` passes relative links, anchors and banned-term checks.
- [ ] `mise x aqua:gitleaks/gitleaks@8.30.1 -- gitleaks dir --no-banner --redact .` reports no leaks; ignored local agent paths are allowlisted by path only and tracked files remain scanned.
- [ ] `actionlint`, `hadolint ring-mqtt/Dockerfile`, `shellcheck test/*.sh` pass.
- [ ] Supervisor `2026.12.0` schema validation passes for `ring-mqtt/config.yaml` and `repository.yaml`.
- [ ] `test/verify-pins.py`, `test/fork-fixture.sh`, `test/supervisor-app-acceptance.sh`, `test/supervisor-lab-readiness.sh`, `test/test_check_image_size.py`, `test/test_verify_oci.py` and `test/fork-tests.sh` pass; note skipped browser test when `CHROME_BIN` is unset.
- [ ] Synthetic options show `debug` rejected if non-boolean, external plaintext rejected, `mqtts://` with automatic credentials rejected, missing/invalid Supervisor rejected, and safe debug log allowlist only.

**Supervisor guest / device acceptance (open, requires a pushed workflow run and real hardware for Ring/media):**

- [ ] Push `verify/supervisor-app` in `micschr0/ring-mqtt-ha-app-test` to run the matrix (`Supervisor upgrade acceptance` from `2026.12.1` build-repaired commit `b7030f2`/tree `fba0adf` — original authentic `0979af3`/tree `20047ef` plus the one-line `busybox` pin repair, 2026-12-21 — to the dynamically bound triggering `2026.12.8` HEAD, and `Supervisor fresh acceptance` on a clean guest); record run URL, candidate SHA/tree and results.
- [ ] Fresh or updated app shows `0d33c41d_ring_mqtt_test`, version `2026.12.8`, `stage: stable`; repository URL has no suffix. Fresh install shows exact defaults `enable_cameras: false`, `debug: false`, no removed keys and `ring-state.json` mode `0600`.
- [ ] App starts manually; log shows launcher validation line; authenticated ingress loads the Ring login page; unauthenticated ingress returns `403`; app-side headers (`Cache-Control: no-store`, `nosniff`, `no-referrer`, `SAMEORIGIN`, `Permissions-Policy`, no `X-Powered-By`) are present.
- [ ] Update from the `2026.12.1` baseline (original authentic `0979af3`/tree `20047ef`; acceptance build-repaired `b7030f2`/tree `fba0adf`) keeps shared options and private state (`ring-state.json` digest/mode `0600`), filters retired options from `/data/options.json`, and leaves one running container; backup restore returns the old `2026.12.1` options/version/data.
- [ ] MQTT broker is the same as Home Assistant integration; broker shows the app connection.
- [ ] Ring login and 2FA succeed only through admin ingress; token persists across a normal restart; saved state file stays mode `0600`.
- [ ] Synthetic or test MQTT discovery creates the expected entities without duplicates; motion/ding state changes reflect in Home Assistant.
- [ ] Camera info `stream_Source` is credential-free; Generic Camera live `_live` and recorded `_event` sources work with separate credentials and audio; verify on trusted network.
- [ ] Stop/start app and Home Assistant restart reconnect MQTT and Ring; entity IDs remain stable; media sessions end and restart.
- [ ] Take encrypted app and Core backups; change a harmless option and a test entity name; restore both; confirm IDs, options, state and app start. Verify whether restoring an older Ring token requires reauthentication.
- [ ] Rotate Ring token, MQTT password, TLS material, RTSP pair and alarm code one at a time; verify consumers and clean retained topics; check alarm controls require the new code.

## Open verification gaps

- **Current candidate acceptance:** no current-HEAD `verify/supervisor-app` guest run (upgrade matrix or fresh matrix) and no current-HEAD `verify-amd64` image build/size measurement has been performed. Locally there is no KVM/QEMU/sudo and no Docker `RUN`/container start capability; no push or GitHub Actions run was made for this documentation candidate. The exact needed workflow run is recorded in [Release Evidence](RELEASE.md#evidence).
- **Historical evidence:** the `2026.12.7`→`2026.12.8` run in [Release Evidence](RELEASE.md#evidence) remains supporting evidence only, bound to its original commits; it does not prove the `2026.12.1` baseline upgrade (original authentic `0979af3`/tree `20047ef`, tested via build-repaired `b7030f2`/tree `fba0adf`) or fresh `2026.12.8` install.
- **Ring and media:** real Ring login/2FA, devices, events, live/recorded audio/video, snapshots and Supervisor MQTT service discovery are open.
- **Release-evidence and distribution gate (T7):** local license/notice groundwork is verified — `LICENSE` keeps MIT/upstream attribution and adds `Copyright (c) 2026 micschr0 contributors`, obsolete go2rtc MIT license notice under `LICENSES/` is removed (`LICENSES/Apache-2.0.txt` retained and `LICENSES/rav1e-BSD-2-Clause.txt` added as the exact upstream rav1e `v0.8.1` BSD-2-Clause notice), [Release Artifacts](RELEASE-ARTIFACTS.md), non-publishing release-evidence workflow, collector (including repository `LICENSE`/`LICENSES/Apache-2.0.txt`/`LICENSES/rav1e-BSD-2-Clause.txt` verification and archiving plus AOM/rav1e custom-license evidence) and 10 passing unit tests exist. No actual OCI/release-evidence workflow run, SBOM/provenance/signature artifact or real image license archive has been generated or verified; distribution remains separately gated by explicit release approval.
- **Browser and fork follow-ups:** browser test without `CHROME_BIN`, fork-side HTTP parity/CSP and Origin/preflight tests, timer cleanup test, development dependency findings and effective AppArmor/Protection Mode/UID/capability measurements: see [Fork Audit](FORK-AUDIT.md), [Security Parity](SECURITY-PARITY.md), [Security Assessment](SECURITY-ASSESSMENT.md) and [Test Report](TEST-REPORT.md).
