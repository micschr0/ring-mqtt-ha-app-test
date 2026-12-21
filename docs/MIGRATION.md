# Migration from 2026.12.1 to 2026.12.8

This guide covers the v6 transition for the Ring-MQTT Home Assistant app from `2026.12.1` (and supporting baseline `2026.12.7`) to `2026.12.8`, plus explicit migration from preview/local identities. Documentation baseline: app `2026.12.8`, source commit `0edb41b`, consolidation date `2026-12-21`. Real Ring, media, fresh-install and final candidate acceptance remain open; see [Release Evidence](RELEASE.md#v6-acceptance).

## Identity matrix

| Entry point | Repository ID / full app ID | Relationship to `2026.12.8` |
| --- | --- | --- |
| `https://github.com/micschr0/ring-mqtt-ha-app-test` without suffix | `0d33c41d` / `0d33c41d_ring_mqtt_test` | Canonical supported identity. Updating in place from `2026.12.1` or `2026.12.7` under the same ID is the target path. |
| `https://github.com/micschr0/ring-mqtt-ha-app-test#amd64-preview` | `dfa6ce54` / `dfa6ce54_ring_mqtt_test` | Separate preview identity and separate data. Not a same-ID update; explicit migration required. |
| Local app installed under slug `ring_mqtt_test` | `local_ring_mqtt_test` | Separate local identity and separate data. Not a same-ID update; explicit migration required. |
| Any `#branch` suffix or trailing `.git`/slash variation | Different repository ID | Different app identity; not the supported upgrade path. |

A Supervisor backup restore returns data to the same full app ID only. It is not a migration between identities and must not be used to move Ring tokens or MQTT state between them. Keep the repository URL unchanged for in-place updates. Never run two Ring-MQTT instances with the same Ring account and broker topic tree at the same time.

## Pre-update checks

1. Record the HA OS version, Supervisor version, Core version, architecture, current app version and full app ID. Do not record secrets in the notes.
2. Confirm **AMD64** and stable **Supervisor `2026.12.0` or newer**. Older Supervisor versions and Legacy Ingress are retired; aarch64, armhf and armv7 are deliberately retired.
3. Create an encrypted Supervisor backup of the app and, separately when needed, Home Assistant Core configuration. Store it outside the host and confirm you know the restore key, app full ID and backup slug. Protect `options.json`, `ring-state.json`, `/ssl` key material and backup files as secrets.
4. Capture the structure (not values) of options, MQTT broker/port/TLS, topics, location filter, livestream setup, alarm usage, camera entities and referencing automations. Plan to compare entity IDs and options after the update.
5. Stop the old app before applying changes that alter MQTT credentials, alarm code, RTSP credentials or retained topics. Do not uninstall the canonical app when updating in place.
6. Confirm the source-build prerequisites: Supervisor needs network access to the pinned fork archive, official base images, Alpine packages, npm and Go modules during build. The app manifest has no `image` field.

## Option and policy changes

Review and save the options explicitly. New defaults do not rewrite stored values automatically, and retired keys must be removed.

| Option / policy | Change in v6 | Action |
| --- | --- | --- |
| `branch` | Retired. There is no `dev` payload or branch selection; the app always runs the pinned v6 fork with system FFmpeg. | Remove the key. |
| `legacy_ingress_password` | Retired with Legacy Ingress. | Remove the key. |
| `legacy_ingress_admin_ids` | Retired; Supervisor-supplied admin identity and `system-admin` group are authoritative. | Remove the key. |
| `allow_insecure_mqtt` | Retired. External plaintext brokers and disabled TLS verification are no longer accepted. | Remove the key; configure TLS for external brokers. |
| `debug` | Boolean, default `false`. Invalid non-boolean values block startup. Enables only the fixed safe status-message allowlist. | Keep off unless diagnosing; use [Operations](OPERATIONS.md#logging-and-debug). |
| `mqtt_url` | Plaintext only to Supervisor service `core-mosquitto:1883`; external brokers require `mqtts://` with explicit credentials. `auto_hostname` is obsolete. | Replace legacy `auto_hostname` with `core-mosquitto:1883` for local Mosquitto or an explicit `mqtts://` broker. Percent-encode credentials. |
| `mqtt_options` | TLS file options (`ca`, `cert`, `key`, `pfx`) allowed with `mqtts://` only; transport-changing options, SOCKS/Unix/WebSocket proxies and disabled certificate verification rejected. | Keep empty unless needed; move TLS files under `/ssl` read-only mount and keep verification enabled. |
| `enable_cameras` | Manifest default `false`; enables cameras/chimes/intercoms, polling, snapshots, media and `ringstream`. | Set intentionally; real login may still subscribe to Ring events. |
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
- **Restore:** restore through Supervisor only to the same full app ID. A restored refresh token may be expired, rotated or revoked; if Ring rejects it, reauthenticate through ingress. Restored older options can include retired keys or an old alarm code; resolve them before re-enabling automations. Verify options, version, state file mode and entity IDs after restore.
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
- [ ] `mise x aqua:gitleaks/gitleaks@8.30.1 -- gitleaks dir --no-banner --redact .` reports no leaks.
- [ ] `actionlint`, `hadolint ring-mqtt/Dockerfile`, `shellcheck test/*.sh` pass.
- [ ] Supervisor `2026.12.0` schema validation passes for `ring-mqtt/config.yaml` and `repository.yaml`.
- [ ] `test/verify-pins.py`, `test/fork-fixture.sh`, `test/supervisor-app-acceptance.sh`, `test/supervisor-lab-readiness.sh` and `test/fork-tests.sh` pass; note skipped browser test when `CHROME_BIN` is unset.
- [ ] Synthetic options show `debug` rejected if non-boolean, external plaintext rejected, `mqtts://` with automatic credentials rejected, missing/invalid Supervisor rejected, and safe debug log allowlist only.

**Supervisor guest / device acceptance (open, requires real hardware for Ring/media):**

- [ ] Fresh or updated app shows `0d33c41d_ring_mqtt_test`, version `2026.12.8`, `stage: stable`; repository URL has no suffix.
- [ ] App starts manually; log shows launcher validation line; authenticated ingress loads the Ring login page; unauthenticated ingress returns `403`.
- [ ] Options preserved across update where applicable; retired options removed; MQTT broker is the same as Home Assistant integration; broker shows the app connection.
- [ ] Ring login and 2FA succeed only through admin ingress; token persists across a normal restart; saved state file stays mode `0600`.
- [ ] Synthetic or test MQTT discovery creates the expected entities without duplicates; motion/ding state changes reflect in Home Assistant.
- [ ] Camera info `stream_Source` is credential-free; Generic Camera live `_live` and recorded `_event` sources work with separate credentials and audio; verify on trusted network.
- [ ] Stop/start app and Home Assistant restart reconnect MQTT and Ring; entity IDs remain stable; media sessions end and restart.
- [ ] Take encrypted app and Core backups; change a harmless option and a test entity name; restore both; confirm IDs, options, state and app start. Verify whether restoring an older Ring token requires reauthentication.
- [ ] Rotate Ring token, MQTT password, TLS material, RTSP pair and alarm code one at a time; verify consumers and clean retained topics; check alarm controls require the new code.

## Open verification gaps

- Fresh installation of final `2026.12.8` candidate and current final local-main state: to be recorded by T1/T7/T11/final candidate work; historical `2026.12.7`→`2026.12.8` run in [Release Evidence](RELEASE.md#evidence) is supporting evidence only.
- Real Ring login/2FA, devices, events, live/recorded audio/video, snapshots and Supervisor MQTT service discovery: open.
- Final Docker build, Supervisor guest run, Core full backup/restore acceptance and any publication authorization: open as stated in [Release Evidence](RELEASE.md#v6-acceptance).
- Browser test without `CHROME_BIN`, fork audit follow-ups (headers/`X-Powered-By`, Origin/preflight tests, timer cleanup test, development dependency findings) and effective AppArmor/Protection Mode/UID/capability measurements: see [Fork Audit](FORK-AUDIT.md), [Security Assessment](SECURITY-ASSESSMENT.md) and [Test Report](TEST-REPORT.md).
