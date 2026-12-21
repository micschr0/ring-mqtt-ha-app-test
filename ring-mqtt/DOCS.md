# Ring-MQTT 2026.12.8 App Documentation

This guide describes the v6 **Ring-MQTT (AMD64-Vorschau)** app `2026.12.8` consolidation candidate. The app is source-only: Supervisor builds it from the repository package during install and update. The original authentic `2026.12.1` source baseline is commit `0979af33180daa0c650c70f7ad7c4861ee608920` (package tree `20047ef79389451b5b2486fe1b0531a1a335deea`); the acceptance workflow uses the build-repaired `2026.12.1` baseline commit `b7030f26f3195890e3a00310bc05a0c7e62ccb5d` (package tree `fba0adf5f866b5e0df4e25dc43ce229463387113`), a direct child differing only in `ring-mqtt/Dockerfile` `busybox=1.37.0-r32` to `busybox=1.37.0-r35` because Alpine v3.24 main removed r32 and provides r35 (repaired 2026-12-21). The historical `2026.12.7` preview is supporting evidence only. A fresh installation and real Ring/media acceptance for the current candidate, plus a current-HEAD acceptance run, remain open. See [Release evidence](../docs/RELEASE.md) and [Test report](../docs/TEST-REPORT.md).

Documentation date: `2026-12-21`; candidate source base: `integration/v6-main` commit `0c4585f` plus current T1/T7/T11 changes (not final local `main`).

## Requirements

- **AMD64 only** on Home Assistant OS. AArch64, armhf and armv7 support is deliberately retired.
- **Stable Supervisor `2026.12.0` or newer** with the app Supervisor socket. Older Supervisor versions, Legacy Ingress and `legacy_ingress_password` are retired.
- The canonical repository URL `https://github.com/micschr0/ring-mqtt-ha-app-test` without a suffix resolves to full app ID `0d33c41d_ring_mqtt_test`. `#amd64-preview` resolves to `dfa6ce54_ring_mqtt_test`; a local app is `local_ring_mqtt_test`. These are separate identities with separate data and require explicit migration, not a same-ID update.
- Outbound network access during install/update and runtime: Supervisor builds the source package using the pinned fork, official base images, Alpine and npm packages, and the Go module cache; the app then needs DNS and outbound connectivity to Ring services and push infrastructure.
- A trusted MQTT broker with the Home Assistant MQTT integration using the same broker and discovery enabled.

## Install and first start

1. In Home Assistant open **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add `https://github.com/micschr0/ring-mqtt-ha-app-test` without an `#` suffix.
2. Select **Ring-MQTT (AMD64-Vorschau)** (`2026.12.8`, `stage: stable`) and choose **Install**. Supervisor builds from the source package and needs access to the pinned public fork and the package registries listed above.
3. Set the options below, save, and start the app manually (`boot: manual`).
4. Open the app web interface as a Home Assistant administrator. The Node launcher validates `/info` over the Supervisor socket and blocks startup for a missing socket, an older or unknown Supervisor version, or invalid MQTT policy. The fork's web service also requires the Supervisor ingress peer, a 32-hex user ID and the `system-admin` group supplied by Supervisor. `panel_admin` only controls the sidebar panel; it is not the route authorization. Never expose port `55123` directly or bypass ingress.
5. Perform Ring sign-in and 2FA yourself through the administrator ingress. The fork verifies the Ring profile and saves the refresh token only after successful verification; a storage failure is reported in the UI and the token is not accepted. After a normal app restart, the saved refresh token is used without signing in again.

Before using a real Ring account, note that `getLocations()` is called after connecting. The Ring SDK registers push, sends a device `PATCH` for the push token, and subscribes to ding/motion events with `POST` calls. This is normal behavior even with `enable_cameras: false`; `location_ids` is a discovery filter, not a read-only or write lock. Verify DNS and outbound connectivity, including push access (the SDK documents `mtalk.google.com` over TCP `5228`).

## App options

The manifest schema types every option: `debug`, `enable_cameras`, `enable_modes` and `enable_panic` are booleans; `mqtt_url` is a URL; `mqtt_options`, `livestream_user` and `location_ids` use their listed types; `livestream_pass` and `disarm_code` are passwords.

| Option | Default | Description |
| --- | --- | --- |
| `debug` | `false` | Boolean opt-in for safe diagnostic status messages. Invalid non-boolean values block startup. When enabled, the launcher emits only a fixed allowlist of startup and MQTT status messages through the `ring-mqtt` debug logger; raw errors, payloads, MQTT data, device/discovery data and RTSP/WebRTC internals are not enabled. Keep it off unless needed and reset it afterwards. See [Operations](../docs/OPERATIONS.md#logging-and-debug). |
| `mqtt_url` | `mqtt://auto_username:auto_password@core-mosquitto:1883` | MQTT broker URL. Plaintext `mqtt://` is accepted only for `core-mosquitto` port `1883` (a missing port means `1883`) and must match the Supervisor MQTT service (`/services/mqtt` with `ssl: false`). The placeholders `auto_username` and `auto_password` are resolved from that Supervisor service. For any external broker use `mqtts://` with its hostname, port and explicit credentials; automatic credentials are rejected with `mqtts://`. Percent-encode special characters in credentials. Legacy `auto_hostname` values must be replaced with `core-mosquitto:1883` for the local service or an explicit `mqtts://` broker. |
| `mqtt_options` | `""` | Advanced MQTT.js options as a comma-separated CLI-style string. Options that change transport or routing (`protocol`, `servers`, `host`, `hostname`, `port`, `path`, `socketPath`, `wsOptions`, `checkServerIdentity`, `lookup`, `agent`) and SOCKS/Unix-socket/native-WebSocket transports are rejected, as is `MQTTJS_SOCKS_PROXY`. For TLS, `ca`, `cert`, `key` and `pfx` read files such as those under read-only `/ssl`; `rejectUnauthorized` must remain `true` and certificate verification cannot be disabled. TLS file options are accepted only with `mqtts://`/`wss://`. |
| `enable_cameras` | `false` | Enables cameras, chimes and intercoms: camera status polling, snapshots, live/recorded streaming and the `ringstream` helper. Also affects real Ring login behavior because the SDK may subscribe to camera events. |
| `enable_modes` | `false` | Enables the Ring location modes panel and location-mode polling when the location supports mode switching. |
| `enable_panic` | `false` | Adds the security-panel panic switches (`Panic - Police`, `Panic - Fire`) in addition to the alarm panel and siren switch. |
| `livestream_user` | `""` | RTSP reader username. Must be paired with `livestream_pass` to open RTSP beyond loopback. Empty or incomplete pairs bind `ringstream` to `127.0.0.1` only. |
| `livestream_pass` | `""` | RTSP reader password. Must be paired with `livestream_user`. The old automatic default RTSP password was retired; set an explicit pair for network RTSP. |
| `disarm_code` | `""` | Optional alarm disarm code. When set, Home Assistant shows a disarm-code prompt and the app validates a non-retained JSON disarm command; the literal code is not written into alarm discovery. Use a string; leading zeros are preserved. |
| `location_ids` | `[]` | Array of Ring location IDs to include. Empty includes all locations available to the account. It filters discovery and does not restrict what the Ring SDK may write to Ring services. |

### Removed options

These options are retired and are not part of the v6 manifest schema. The original authentic `2026.12.1` schema (unchanged in the build-repaired acceptance tree) still contains `branch`, `legacy_ingress_password`, `allow_insecure_mqtt` and a **string** `debug`; `legacy_ingress_admin_ids` was already retired and absent from that baseline schema. On update, Supervisor validates and writes `/data/options.json` with the candidate schema, so removed keys are ignored/filtered from the app-visible file; persisted Supervisor API metadata may show stale keys until the options are saved again. Retained shared options are preserved, and old string `debug: "false"` is coerced to boolean `false`. Remove old keys deliberately and review saved options; do not expect automatic conversion of old values into new security settings.

- `branch`: retired. There is no `dev` payload; the app always uses the pinned v6 fork and system FFmpeg.
- `legacy_ingress_password`: retired with Legacy Ingress support. Only stable Supervisor `2026.12.0` or newer ingress authentication is supported.
- `allow_insecure_mqtt`: retired. External plaintext brokers and disabled TLS verification are no longer accepted.
- `legacy_ingress_admin_ids`: retired. Supervisor supplies the authoritative administrator identity and group; remove any leftover value from older installations.

## Manifest fields

The manifest `ring-mqtt/config.yaml` declares app `2026.12.8`, slug `ring_mqtt_test`, `arch: [amd64]`, `url: https://github.com/micschr0/ring-mqtt-ha-app-test`, `stage: stable` and `boot: manual`.

| Field | Value and effect |
| --- | --- |
| `supervisor_api_tcp` | `false`. Disables TCP token provisioning. The launcher uses the mounted Supervisor socket (`SUPERVISOR_SOCKET`) for `/info` and, for local plaintext MQTT, `/services/mqtt`, then removes `SUPERVISOR_SOCKET`, `SUPERVISOR_TOKEN` and `HASSIO_TOKEN` from the environment before importing the fork. The mounted socket remains reachable to the app container; a read-only mount does not make socket calls read-only. The app requests no additional Supervisor role, Core API, Docker API, host network or device permission. |
| `init` | `true`. Supervisor passes this to Docker's `init` option, which runs Docker's small init process as PID 1 to reap orphaned children and forward signals to the app entrypoint. The image does not ship S6, Bashio or another custom init. |
| `boot` | `manual`. The app does not start automatically at host boot; start it manually from Home Assistant. There is no Supervisor watchdog or healthcheck configured. |
| `stage` | `stable`. Store channel declaration for `2026.12.8`. |
| `ingress` | `true`. Exposes the web interface through Home Assistant ingress on internal port `55123`. The fork accepts only requests from the Supervisor ingress peer with a valid `X-Remote-User-Id` (32 hex characters) and `X-Remote-User-Groups` containing `system-admin`; `POST` requests also require `X-Ring-Mqtt-Login: 1`. Non-admin or direct requests receive `403`. |
| `ingress_port` | `55123`. Internal HTTP listener port. Do not map or expose this port directly; it is not a substitute for ingress authentication. |
| `panel_admin` | `true`. Shows the app sidebar entry only to administrators. It does not replace the web service's peer/group authentication. |
| `services` | `["mqtt:need"]`. Declares the Home Assistant MQTT service requirement. In local plaintext mode the launcher validates the reported service host, port and `ssl: false`; automatic credentials come from that service and are not written to logs. External TLS brokers do not use automatic Supervisor credentials. The Home Assistant MQTT integration must use the same broker. |
| `ports` | `8554/tcp: null`. Declares the optional RTSP host port without publishing it by default. Leave it unset; map it only on a trusted LAN/VPN together with an explicit `livestream_user`/`livestream_pass` pair. RTSP is unencrypted. |
| `ports_description` | User-facing description for the optional `8554/tcp` host port, identifying it as the optional RTSP server port that requires explicit livestream credentials and a trusted network. The description does not publish or protect the port; `ports` stays unset by default. |
| `map` | `type: ssl`, `read_only: true`. Mounts `/ssl` read-only so MQTT TLS options can read CA, certificate, key or PFX files. Contents are readable by the app; read-only does not make them secret from a compromised app process. App state lives in `/data`. |

`options` and `schema` define and validate the options listed above. The manifest declares no `image` field, no host network, no video/audio device, no Docker socket and no Home Assistant Core API access.

The built image carries current app and OCI labels: `io.hass.type="app"`, `io.hass.name="Ring-MQTT"`, `io.hass.description="Connect Ring devices to Home Assistant over MQTT."`, `io.hass.version="2026.12.8"`, `io.hass.arch="amd64"`, plus OCI title/description/version/licenses/source/revision. The launcher imports [`web-hardening.mjs`](web-hardening.mjs), which disables `X-Powered-By` and adds `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: SAMEORIGIN` and `Permissions-Policy: camera=(), microphone=(), geolocation=()` to application responses. These controls are covered by the fork-fixture tests and `verify-amd64` assertions; see [Security Parity](../docs/SECURITY-PARITY.md).

## Upgrade from 2026.12.1

For an existing installation from the canonical repository URL without a suffix (`0d33c41d_ring_mqtt_test`), updating in place is the intended path from the `2026.12.1` baseline (original authentic source commit `0979af3`, package tree `20047ef`; acceptance uses the build-repaired `2026.12.1` baseline commit `b7030f2`, tree `fba0adf`, carrying only `ring-mqtt/Dockerfile` `busybox=1.37.0-r35` for Alpine v3.24, repaired 2026-12-21; stage `experimental`, old S6/Bashio overlay) and from the historical supporting `2026.12.7` baseline. This path requires AMD64 and stable Supervisor `2026.12.0` or newer. Before updating, create an encrypted Supervisor backup of the app and configuration outside the host; keep the repository URL unchanged. See the complete [Migration guide](../docs/MIGRATION.md).

- The `2026.12.1` schema has a **string** `debug` option and contains `branch`, `legacy_ingress_password` and `allow_insecure_mqtt`; `legacy_ingress_admin_ids` was already retired there. On update, Supervisor validates and writes `/data/options.json` with the candidate schema: removed keys are ignored/filtered from the app-visible file, while retained shared options are preserved. Old `debug: "false"` coerces to boolean `false`; an incompatible old debug string can block candidate validation, so set it to `false`/`true` or remove it first. Supervisor API metadata may still show stale persisted keys until options are resaved; whole-options digests can legitimately differ across the schema change.
- Private `/data/ring-state.json` content and mode `0600` and the `/data` directory mode are preserved across the in-place update; `/data/options.json` may legitimately change because of schema filtering/coercion. The acceptance workflow records option-file and overall `/data` differences separately.
- The old automatic RTSP password default is retired: empty/incomplete `livestream_user`/`livestream_pass` keeps `ringstream` on loopback only, and network RTSP requires an explicit pair. Since `2026.12.7` `stream_Source` has no embedded credentials.
- If `mqtt_url` still uses `auto_hostname`, replace it with `core-mosquitto:1883` for the local Mosquitto service or configure an explicit `mqtts://` external broker. The default local URL is `mqtt://auto_username:auto_password@core-mosquitto:1883`.
- `branch: dev`, `legacy_ingress_password`, `allow_insecure_mqtt` and `legacy_ingress_admin_ids` are retired. Remove them and review the resulting options; new defaults do not rewrite saved options automatically.
- An installation made from `#amd64-preview` (`dfa6ce54_ring_mqtt_test`) or as a local app (`local_ring_mqtt_test`) keeps separate data. It cannot be updated into `0d33c41d_ring_mqtt_test` under the same identity; migrate explicitly and never run two instances with the same Ring devices on the same broker topic tree.
- If an earlier build retained alarm codes or sensitive camera topics, follow [Alarm discovery and retained topics](#alarm-discovery-and-disarm-commands) and [Operations: retained MQTT cleanup](../docs/OPERATIONS.md#retained-mqtt-cleanup).
- Fresh `2026.12.8` installation is covered by a separate clean-guest matrix job (exact default options `enable_cameras: false`/`debug: false`, private state mode `0600`, candidate fork marker, ingress readiness) that is prepared but not yet run for the current candidate. A backup restore of a `2026.12.1` app backup restores the old version, old-schema options and data under the same ID.
- The historical `2026.12.7`-to-`2026.12.8` guest run is supporting evidence only. See [Release evidence](../docs/RELEASE.md#evidence) for what it proved, the exact current workflow run still needed and what remains open.

## Cameras and recordings

1. Enable `enable_cameras`, set explicit `livestream_user` and `livestream_pass` values, and restart the app. Without a complete pair, `ringstream` listens on loopback only inside the app container. Leave host port `8554/tcp` unmapped. Press the doorbell and check that the MQTT ding sensor changes.
2. The discovered snapshot camera provides still images. For live video in Home Assistant Core, configure the [Generic Camera](https://www.home-assistant.io/integrations/generic/) integration with the `stream` integration loaded. Use the `stream_Source` attribute from the camera info sensor (`rtsp://<app-host>:8554/<deviceId>_live`) as the stream source. Enter `livestream_user` and `livestream_pass` in the separate username and password fields. Leave the still-image field empty, choose RTSP/TCP, and check the moving preview.
3. For an existing Ring recording, first choose an event in the event selector (for example `Ding 1`). For a second stream source, replace the final `_live` with `_event` and open the preview. Do not select a `Transcoded` option for the first attempt; it can trigger an additional Ring job. If a clip is unavailable, check in Ring whether the account may play recordings and select an available event.

Real Ring streams, recordings from the account and Generic Camera on HA OS remain unverified for v6.

**Existing cameras:** In each Generic Camera or automation URL, replace any previous URL containing credentials with the credential-free address from `stream_Source`. URL templates that read `stream_Source` also need the separate login fields. Update previously published RTSP credentials in the app, restart, and update the cameras. An update does not remove copies from Home Assistant history, backups or other MQTT clients.

**2026.12.6 and 2026.12.7 changes:** `2026.12.6` started publishing camera info without retain. Only if an earlier build stored such messages in the broker, stop the old build, publish one empty retained MQTT message to each affected camera `…/info/state` topic, and start the updated app. `2026.12.7` removed credentials from `stream_Source`; the RTSP login remains required and must be configured separately.

**Trust boundary:** `ringstream` requires RTSP credentials for network reads. Internal FFmpeg publishing is restricted to loopback. RTSP is unencrypted. MQTT carries snapshots, the RTSP address and possibly temporary recording URLs. Test only on a trusted network with trusted brokers and RTSP clients; do not expose a host port to guests or untrusted networks. Home Assistant attributes, history and backups can contain sensitive data.

**SDK finding from the preview:** `ring-client-api@14.3.0` depends through Werift `0.22.4` on `ip@2.0.1` ([GHSA-2p57-rm9w-gvfp](https://github.com/advisories/GHSA-2p57-rm9w-gvfp)). No call to the affected `isPublic` function was found in the reviewed Werift path. v6 source inspection and image evidence remain separate gates; the production dependency audit is clean while development dependencies still have findings documented in the [fork audit](../docs/FORK-AUDIT.md).

## Home Assistant MQTT

For a fresh or local installation, the existing trusted Mosquitto broker is sufficient. The Mosquitto app must be running and register `core-mosquitto:1883` as the Supervisor MQTT service. The default `mqtt_url` obtains username and password from Supervisor; leave the placeholders in place for that path. The [Home Assistant MQTT integration](https://www.home-assistant.io/integrations/mqtt/) must connect to the same broker with discovery enabled for `homeassistant`. If entities are missing, check the Ring connection, broker and discovery first.

Plaintext is permitted only as a direct connection to the Supervisor-reported `core-mosquitto:1883` service, including manually entered credentials. A missing port means `1883`. SOCKS, Unix-socket and WebSocket redirections are not part of this exception; `MQTTJS_SOCKS_PROXY` is rejected by the launcher.

For an external broker, use `mqtts://` with that broker's explicit credentials instead of Supervisor placeholders. `mqtt:need` remains in the manifest; the Home Assistant MQTT integration must still use the same broker. A private CA and client certificates are supported through `mqtt_options`. Keep certificate verification enabled. `/ssl` is mounted read-only, but its contents are readable by the app.

MQTT entities can send real device commands. Check matching automations and stored MQTT commands before testing. Leave modes and panic off for tests and do not trigger alarm, lock or siren commands during initial validation.

- **Retention:** Discovery and ordinary state messages are retained with QoS 1. Camera info, sensitive attributes, snapshot images and signed recording URLs are not retained. Non-retained updates do not erase older retained payloads. Camera info published since `2026.12.6` is non-retained; only clean older retained payloads if an earlier build stored them.
- **Commands:** The app opens a clean MQTT session, restores subscriptions on reconnect, and ignores retained command deliveries. Device filters still clear stale discovery/state topics for inactive devices while keeping local saved device settings.
- **MQTT ACLs:** Restrict read access to state, discovery, snapshots and recording attributes, and restrict write access to command topics. Retained broker data and subscriber history can contain sensitive information until cleaned or expired.

## MQTT discovery retention and cleanup

General cleanup for an earlier producer that retained sensitive camera topics: stop the old producer and publish an **empty retained payload** to each exact affected camera topic under the camera's configured device prefix:

- `info/state`
- `wireless/attributes`
- `motion/attributes`
- `ding/attributes`
- `event_select/attributes`
- `snapshot/image`
- `snapshot/attributes`

Leave unrelated topics intact. Rotate any credentials that were previously published; broker cleanup cannot erase subscriber copies, history or backups. The app itself clears stale discovery and state topics for entities or devices it removes, but it cannot know about arbitrary retained payloads written by older builds.

## Alarm discovery and disarm commands

If an earlier build stored the alarm code in a retained discovery message for the alarm panel, treat that topic as sensitive before migration.

1. Stop the old producer. Keep affected Home Assistant alarm controls and automations out of use until the migration is verified.
2. Start the upgraded producer and check each affected retained alarm discovery topic for a replacement without a literal code. An offline hub can delay discovery and leave the old payload on a topic still in use. If safe replacement cannot be confirmed, stop the upgraded producer too and publish an **empty retained payload** only to each affected old `homeassistant/alarm_control_panel/<locationId>/<deviceId>_<entity>/config` topic. Leave all other topics intact. Clearing a discovery topic can remove the Home Assistant entity and its registry settings, so prefer an in-place replacement when you can verify it.
3. Change any code previously retained, then start or restart only the upgraded producer. Wait for the expected alarms to rediscover with the same `unique_id`. Before using the controls, verify that each affected topic has either a replacement discovery payload without a secret or, if no longer used, no retained payload.

With `disarm_code` configured, Home Assistant still prompts for the code. The app checks it in the non-retained disarm command and validates the JSON payload. Direct MQTT clients must send non-retained JSON with `action` set to `DISARM` and `code` set to the configured code as a string, for example `{"action":"DISARM","code":"0042"}`. Without a configured code, plain `DISARM` also works, without retain. Non-retained commands can still appear in MQTT debug logs.

The v6 alarm discovery uses `code: REMOTE_CODE` (numeric code) or `REMOTE_CODE_TEXT` with `code_disarm_required` and a command template that does not include the literal code; the fork also includes `retain: false` as a discovery field for Home Assistant compatibility. v6 ignores retained command deliveries, but old retained command payloads remain in the broker until cleaned. The earlier v5 fork used by the `2026.12.7` baseline published discovery without retain; in the v6 fork used by `2026.12.8`, discovery and ordinary states are retained while sensitive camera payloads remain non-retained. If an older build stored the alarm code in a retained discovery topic, follow the cleanup steps above before using the alarm controls.

**Rollback:** Do not start a version that retains the literal `disarm_code` (including `55a4fa1`) with a code configured. If rolling back to such a version, stop the upgraded producer, unset the code before starting it, keep the alarm controls out of use, and clear retained payloads only on the exact affected command topics before starting a version that processes retained commands.

## Backup restore rotation and rollback

App state is in `/data`: `options.json` (MQTT and livestream credentials, `disarm_code`, other options) and `ring-state.json` (refresh token, `systemId`, discovered devices and saved settings; mode `0600`, created and read with no-follow and atomic-write handling). `/ssl` is read-only for MQTT TLS material. Backups of the app or Home Assistant configuration can therefore contain secrets. Use encrypted Supervisor backups stored outside the host, protect the encryption key separately, and keep copies off public shares.

- **Backup:** Create a Supervisor backup of the app and, when needed, Home Assistant configuration. Record app version, full app ID, Supervisor version and the restore key location. Protect any separate `/ssl` certificate or key files; they are host files, not app state.
- **Restore:** Restore only through Supervisor and only to the same full app ID. A restore does not migrate between `0d33c41d_ring_mqtt_test`, `dfa6ce54_ring_mqtt_test` and `local_ring_mqtt_test`. Restoring an older backup can restore an expired, rotated or revoked Ring refresh token, old MQTT/livestream credentials, or an old `disarm_code`; reauthenticate or rotate as needed. A restored Core configuration can also revert entity customizations, so test on a dedicated HA instance. See [Migration](../docs/MIGRATION.md) and [Operations](../docs/OPERATIONS.md#backup-and-restore).
- **Rotation:** Rotate Ring sessions by reauthenticating through administrator ingress and revoking old sessions where available; rotate MQTT credentials at the broker and in the app; rotate TLS files in `/ssl` and restart; change `livestream_user`/`livestream_pass` and update every camera; change `disarm_code` and clean any old retained discovery or command payloads. Old copies in Home Assistant history, backups or subscriber caches are not removed automatically.
- **Rollback:** Stop the app, restore the matching pre-update Supervisor backup/version under the same full app ID, and verify options and state. If rolling back to a version that processes retained MQTT commands or retains the alarm code, follow the alarm/command cleanup and code-unset rules above first. Restoring a different identity is a migration, not a rollback.

## Health logs and troubleshooting

The app has **no Supervisor watchdog**, no Docker `HEALTHCHECK` and no `/healthz` endpoint. `boot: manual` means it does not start at host boot. The Node launcher logs a single startup line after validating Supervisor and MQTT options; that line proves validation, not broker connection or service readiness. The `ringstream` helper is restarted by the Node streamer process if it exits unexpectedly while not shutting down, but that is not a Supervisor health watchdog.

Observable signals:

- Supervisor app state and logs (the **Log** tab in Home Assistant), plus container/log inspection available to the administrator.
- Authenticated ingress status page `GET /get-state` returns `{"connected": <Ring connection state>, "displayName": <app display name>}`. It is not a full health check and is reachable only through the administrator ingress gate.
- Ring connection and MQTT reconnect messages when `debug: true`; see [safe log sharing](../docs/OPERATIONS.md#safe-log-sharing).

Common checks: HTTP 403 on ingress means the request is not from an administrator session with the Supervisor-supplied `system-admin` group; never bypass ingress. A Ring storage error means check free space and writeability of app data. Missing network RTSP means check both `livestream_user` and `livestream_pass` and whether host port `8554/tcp` is intentionally mapped. Missing entities mean check the same MQTT broker, MQTT integration discovery, Ring connection and broker logs. See [Operations](../docs/OPERATIONS.md) for logging, restart, backup, rotation and cleanup procedures.

## Security boundaries

Keep Supervisor Protection Mode enabled, keep ingress and admin authorization intact, leave host port `8554/tcp` unmapped unless required on a trusted network with explicit credentials, and restrict MQTT permissions. The launcher applies the app-side HTTP security headers described under [Manifest fields](#manifest-fields), including removal of `X-Powered-By`; see [Security Parity](../docs/SECURITY-PARITY.md). The container runs without a custom process user, host network, Docker socket or device mappings; effective UID, capabilities, AppArmor profile and Protection Mode behavior depend on the target host and must be inspected there. RTSP is not encrypted. Logs, MQTT topics, Home Assistant history and backups can contain sensitive data. The detailed controls and remaining gaps are in the [Threat Model](../docs/THREAT-MODEL.md), [Security Assessment](../docs/SECURITY-ASSESSMENT.md) and [Fork Audit](../docs/FORK-AUDIT.md); report vulnerabilities privately as described in [SECURITY.md](../SECURITY.md).

## Related documentation

- [Operations](../docs/OPERATIONS.md)
- [Migration](../docs/MIGRATION.md)
- [Architecture](../docs/ARCHITECTURE.md)
- [Release and acceptance evidence](../docs/RELEASE.md)
- [Release artifacts and license evidence](../docs/RELEASE-ARTIFACTS.md)
- [Test report](../docs/TEST-REPORT.md)
- [Threat model](../docs/THREAT-MODEL.md)
- [Security assessment](../docs/SECURITY-ASSESSMENT.md)
- [Upstream strategy](../docs/UPSTREAM-STRATEGY.md)
- [Security parity](../docs/SECURITY-PARITY.md)
