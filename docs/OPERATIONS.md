# Operations Guide

This guide covers day-to-day operation of Ring-MQTT `2026.12.8` on Home Assistant OS (AMD64, stable Supervisor `2026.12.0` or newer). It replaces older per-prototype logging notes. Documentation date: `2026-12-21`; current status: app `2026.12.8` v6 consolidation on final local `main`, tested candidate commit `d6efb31c330a2df5b643c216590f7f418b9ca7ba` with `ring-mqtt` package tree `8f88ce22d0d3b9958fe9a5be972d4e3aa4ca5e1d` (the final documentation commit leaves `ring-mqtt/` unchanged). Synthetic acceptance passed in runs 50904493376, 50904493066 and 50904491941; real Ring login/devices/media/hardware, actual app MQTT broker connection after Ring login, browser tests, runtime Protection Mode/AppArmor/UID/capability measurements and publication approval remain open. See [Release Evidence](RELEASE.md#evidence). App options and manifest fields are documented in [App Documentation](../ring-mqtt/DOCS.md); security parity and HTTP header details are in [Security Parity](SECURITY-PARITY.md).

## Logging and debug

Use the **Log** tab of the Ring-MQTT app in Home Assistant. Record the app version, Supervisor version and the approximate time of the event.

`debug` is a boolean option and defaults to `false`. For a short, targeted diagnosis, set `debug: true`, save, restart the app, reproduce the issue, collect only the needed lines, then set `debug` back to `false` and restart again. Do not leave it enabled.

When `debug` is true, the launcher enables only a fixed allowlist of `ring-mqtt` status messages:

- `Detected runmode: addon`
- `Attempting connection to MQTT broker...`
- `Connection to MQTT broker lost. Attempting to reconnect...`
- `Attempting to reconnect to MQTT broker...`
- `Unable to connect to MQTT broker`
- `Successfully started the ring-mqtt web UI`

Other debug namespaces (`ring-attr`, `ring-disc`, `ring-wrtc`, `ring-rtsp`, other `ring-*` or unlisted `ring-mqtt` messages) and raw errors, payloads, MQTT data, device/discovery data and RTSP/WebRTC internals remain disabled. Standard app log lines still appear without `debug`; judge every line before sharing it. The normal startup line `Ring-MQTT launcher: Supervisor and MQTT options validated; starting the app.` confirms launcher validation only, not broker connection or stream readiness.

## Safe log sharing

Before sharing any log excerpt, screenshot or diagnostic with maintainers or anyone else, remove:

- Ring account email, password, 2FA codes and refresh tokens.
- MQTT usernames, passwords, broker URLs with credentials, TLS private keys and certificates.
- `disarm_code`, livestream usernames/passwords and any RTSP or recording URLs.
- Real device IDs, location IDs, location names and Wi-Fi/network identifiers.
- Snapshot images, raw MQTT payloads, full `options.json`, `ring-state.json`, backups or decrypted backup contents.

A full raw log file is not required to report a problem. Prefer a short relevant excerpt with timestamps and synthetic or redacted values. Report security issues privately through [SECURITY.md](../SECURITY.md); never include secrets in a public issue, discussion or pull request.

## Health and watchdog gaps

This app has **no Supervisor watchdog** setting, no Docker `HEALTHCHECK` and no `/healthz` endpoint. It declares `boot: manual`, so it does not start automatically at host boot; start it manually after boot or restarts. Do not describe the app as watchdog-protected.

Available observation signals:

- **Supervisor app state and logs:** the Home Assistant app page shows whether the app is started/stopped, its version and options, and provides logs. The container state and logs are also visible to an administrator on the host.
- **Authenticated ingress status:** as a Home Assistant administrator, `GET /get-state` through the app ingress returns `{"connected": <Ring connection state>, "displayName": <display name>}`. This is a lightweight status response, not a full readiness or media check, and it is only available through the administrator ingress gate (`system-admin`, Supervisor peer and 32-hex user ID).
- **Launcher validation line:** the launcher logs `Ring-MQTT launcher: Supervisor and MQTT options validated; starting the app.` after checking Supervisor and MQTT options. It does not prove broker connectivity or that Ring services are reachable.
- **Ring and MQTT reconnect logs:** the allowlisted reconnect messages require `debug: true`. Absence of a log line is not proof of health; check the app state and broker side separately.
- **Media helper:** the Node streamer process tries to restart the Go `ringstream` helper after an unexpected exit while not shutting down. That is an in-process restart of the helper, not a Supervisor watchdog for the app container. Live/recorded media and RTSP readiness still require an authorized client check.

Startup contract failures (missing Supervisor socket, Supervisor older than `2026.12.0`, invalid `debug`, unsupported plaintext MQTT host/port/transport, TLS with automatic credentials, missing MQTT service credentials) stop the launcher with exit code `1` and a `Ring-MQTT startup blocked:` line where applicable. Check the app log and options, fix the cause and start again. A healthy-looking container or the startup line alone is not a media or Ring login test; synthetic acceptance passed in run 50904493066, but real Ring and media acceptance remains open as noted in [Release evidence](RELEASE.md#evidence).

## Upgrade from 2026.12.1

For the canonical identity `0d33c41d_ring_mqtt_test`, stop before major option changes, keep an encrypted backup and update in place without uninstalling. On update from `2026.12.1` (original authentic source commit `0979af3`, tree `20047ef`; acceptance baseline build-repaired commit `b7030f2`, tree `fba0adf`, differing only in `ring-mqtt/Dockerfile` `busybox=1.37.0-r35` for Alpine v3.24, repaired 2026-12-21; old S6/Bashio overlay), Supervisor writes `/data/options.json` with the candidate schema: removed keys (`branch`, `legacy_ingress_password`, `allow_insecure_mqtt` and any legacy `legacy_ingress_admin_ids`) are ignored/filtered from the app-visible file, retained shared options are preserved, and old string `debug: "false"` becomes boolean `false`. Incompatible old debug strings can block candidate validation; set/remove them first. Supervisor API metadata may show stale retired keys until options are resaved; `/data/options.json` may legitimately change while private `/data/ring-state.json` content and mode `0600` and `/data` directory mode are preserved. The old automatic RTSP password default is retired, and `stream_Source` is credential-free. A backup restore of a `2026.12.1` app backup returns the old version, old-schema options and data under the same ID. Fresh `2026.12.8` installation passed in the clean-guest `fresh` matrix job, and the build-repaired `2026.12.1` upgrade and backup/restore passed in the `upgrade` matrix job, both in [run 50904493066](https://github.com/micschr0/ring-mqtt-ha-app-test/actions/runs/50904493066) on candidate `d6efb31`/tree `8f88ce`. See [Migration](MIGRATION.md) and [Release Evidence](RELEASE.md#evidence).

## Restart and reconnect

- **Manual restart:** stop and start the app from Home Assistant. A normal restart reuses the saved refresh token from `/data/ring-state.json`; if no token is saved or the token is no longer accepted, open the administrator ingress and sign in again.
- **Network reconnect:** the Ring client and MQTT client retry after network loss. MQTT uses a clean session and restores subscriptions on reconnect; retained command deliveries are ignored. Discovery and state are republished when the connection is re-established. Check the broker log for the app's reconnect and verify entities after connectivity returns.
- **Media sessions:** stop/reopen the Generic Camera or RTSP client after restarting the app. Existing streams end with the app; the helper starts cameras on demand again.
- **Home Assistant restart:** the app detects the Home Assistant status topic and republishes discovery/state. Entity IDs and unique IDs should remain stable for the same app data; verify by comparing a few entity IDs and states. If entities are missing, check the same broker, MQTT integration discovery, app state and broker logs.
- **Ingress 403:** verify the session is a Home Assistant administrator and that Supervisor supplies `X-Remote-User-Id` and `X-Remote-User-Groups: system-admin` through ingress. Do not expose port `55123` or bypass ingress; older Supervisor versions and the retired `legacy_ingress_password` are unsupported. App-side HTTP responses include `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: SAMEORIGIN`, `Permissions-Policy` and no `X-Powered-By`; see [Security Parity](SECURITY-PARITY.md).
- **No MQTT connection:** verify `mqtt_url`, port and scheme. Local plaintext is allowed only for `core-mosquitto:1883` and must match the Supervisor MQTT service. External brokers require `mqtts://`, explicit credentials, valid CA/hostname verification and `mqtt_options` only as documented. Check broker ACLs and whether the Home Assistant MQTT integration uses the same broker.

## Backup and restore

App state that matters:

- `/data/options.json`: app options, including MQTT/livestream credentials and `disarm_code`.
- `/data/ring-state.json`: Ring refresh token, `systemId`, saved device settings and discovery topic bookkeeping. The app creates and reads it with mode `0600`, checks it is a regular file without following symlinks, and writes it atomically.
- `/ssl` (read-only mount): optional MQTT TLS CA, certificate, key or PFX files. These are host files protected separately from app backups.

Create an **encrypted** Supervisor backup of the app and, when appropriate, Home Assistant configuration. Store it outside the host, protect the backup encryption key separately, and record the app full ID, version, Supervisor version and backup key location. A backup contains credentials and tokens in readable form once decrypted; treat it like a password vault.

Restore only through Supervisor and only to the same full app ID and deployment identity:

- `0d33c41d_ring_mqtt_test` (canonical URL)
- `dfa6ce54_ring_mqtt_test` (`#amd64-preview`)
- `local_ring_mqtt_test` (local app)

A Supervisor restore restores the backed-up app data and options for that identity; it is not a migration between identities. Restoring an older backup can bring back an expired, rotated or revoked Ring refresh token and old MQTT, RTSP or `disarm_code` values. After restore, verify options, app version and entity behavior; if Ring rejects the restored token, reauthenticate through administrator ingress. Restoring a full Home Assistant backup can also revert Core configuration and entity customizations; test that separately on a dedicated instance. See [Migration](MIGRATION.md#backup-restore-and-rollback) for the migration sequence.

## Credential and certificate rotation

Rotate each secret separately and verify the app and its consumers after every change:

1. **Ring refresh token:** reauthenticate the same Ring account through administrator ingress. Where Ring offers session/device revocation, remove the old test session. The refresh token rotates on its own during normal operation; a failed state write is logged and prevents falsely reporting login success.
2. **MQTT username/password:** update the broker account, then update `mqtt_url` (or removed old option values) in the app, restart and verify the connection and ACLs. Do not place credentials in `mqtt_options` or logs.
3. **MQTT TLS material:** generate a new CA/certificate/key or PFX, place the files under `/ssl`, update `mqtt_options` if filenames change, restart and confirm TLS verification remains enabled. Remove old files when no longer needed.
4. **RTSP credentials:** set new `livestream_user` and `livestream_pass` together, restart the app, and update every Generic Camera or other RTSP consumer. Remove old credential-bearing URLs from consumers where possible; old copies can remain in Home Assistant history, backups or MQTT broker payloads.
5. **Alarm code:** change `disarm_code`, restart, and clean any old retained alarm discovery or command payloads as described below. Verify affected alarm automations require the new code before re-enabling them.
6. **Backups:** create a fresh encrypted backup after rotation and remove obsolete backups only according to your retention policy. Rotation does not erase copies already present in broker history, Home Assistant history or backups.

## Rollback

1. Stop the app.
2. Restore the pre-update encrypted Supervisor backup for the same full app ID, or restore the previous version and data through Supervisor. Do not copy another identity's state files into this app.
3. Before starting a version that retains the alarm code or processes retained MQTT commands, follow the rollback precautions in [App Documentation](../ring-mqtt/DOCS.md#alarm-discovery-and-disarm-commands): unset `disarm_code` before starting a code-retaining version, keep alarm controls out of use, and clear retained payloads only on the exact affected command topics.
4. Start the app, check options and state, and reauthenticate the Ring account if the restored token is no longer accepted.
5. Verify entity IDs, alarm controls, MQTT and camera consumers before returning to normal use. A rollback cannot undo cloud-side or device actions already executed.

## Retained MQTT cleanup

Broker state is independent of app backups and restores. The app publishes discovery and ordinary states retained, while camera info, sensitive attributes, snapshot images and signed recording URLs are not retained. Non-retained updates do not delete older retained payloads, so a broker may still hold data written by an earlier build.

### Camera metadata

If an earlier producer retained sensitive camera topics, stop the old producer and publish an **empty retained payload** to each exact affected topic under the camera's device prefix:

- `info/state`
- `wireless/attributes`
- `motion/attributes`
- `ding/attributes`
- `event_select/attributes`
- `snapshot/image`
- `snapshot/attributes`

Leave all unrelated topics intact. Since `2026.12.6` camera info is non-retained, and since `2026.12.7` `stream_Source` contains no credentials; only clean topics that an older build actually retained. Rotate any credentials that were previously published.

### Alarm discovery and commands

If an earlier build retained the literal disarm code in alarm discovery, stop the old producer and use the migration procedure in [App Documentation](../ring-mqtt/DOCS.md#alarm-discovery-and-disarm-commands):

1. Start the upgraded producer and verify each affected retained `homeassistant/alarm_control_panel/<locationId>/<deviceId>_<entity>/config` topic has a replacement without a literal code.
2. If safe replacement cannot be confirmed, stop the upgraded producer and publish an empty retained payload only to the exact affected old discovery topic. Clearing a discovery topic can remove the Home Assistant entity and its registry settings.
3. Change any previously retained code, restart the upgraded producer and wait for rediscovery with the same `unique_id` before using the alarm controls.
4. Before rolling back to a version that processes retained commands, stop the producer and publish one empty retained payload only to each affected command topic. Do not clear unrelated topics.

Empty retained payloads remove the retained value from a broker; they cannot remove copies stored in subscriber caches, Home Assistant history, backups or database exports. Restrict broker ACLs and protect backups as part of the same cleanup.

## App state files

- `/data/options.json` and `/data/ring-state.json` belong to the app container data directory managed by Supervisor. Do not manually edit them while the app is running; if you must replace them, stop the app, keep the file modes (`0600` for state), keep the app's ownership and use a backup first. During an update, `/data/options.json` may be filtered/coerced to the new schema while `/data/ring-state.json` is preserved; do not copy files between app identities.
- Never copy a refresh token between identities or accounts. A restore or copy with an old token can fail or overwrite a newer rotated token.
- `/ssl` is read-only to the app but readable by any code in the app container; protect host access to those files and keep Protection Mode enabled.
- Logs and screenshots are not backups of state; follow the [safe log sharing](#safe-log-sharing) rules before sharing them.
