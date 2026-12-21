# Security Policy

## Supported version

This repository maintains the v6 Ring-MQTT Home Assistant app `2026.12.8` for AMD64 with stable Supervisor `2026.12.0` or newer. The canonical app identity is `0d33c41d_ring_mqtt_test` from `https://github.com/micschr0/ring-mqtt-ha-app-test`. Preview (`dfa6ce54_ring_mqtt_test`), local (`local_ring_mqtt_test`) and other-architecture builds are separate identities or retired and are not covered by the supported security path.

## Reporting a vulnerability

Report security vulnerabilities **privately** through GitHub private vulnerability reporting:

- Open a private advisory directly: <https://github.com/micschr0/ring-mqtt-ha-app-test/security/advisories/new>
- Or open the repository's **Security** tab and choose **Report a vulnerability**.

This is the only reporting path for security issues. Do not create public issues, pull requests or discussions for vulnerabilities, and do not post details in any public channel before coordination.

Please include:

- Affected app version, full app ID, architecture, Supervisor/HA OS version and deployment method (source build, update, restore).
- A concise description of the issue, affected component (manifest, launcher, MQTT, RTSP, ingress, state storage, build/pins, fork code), impact and reproduction steps using **synthetic data**.
- Redacted logs, screenshots or configuration excerpts only after removing secrets and personal data.

## Scope

In scope: the app manifest, Dockerfile, `supervisor.mjs` launcher, build pins/workflows and documentation in this repository, plus the pinned Ring-MQTT fork behavior integrated by it. If a finding affects an upstream component, coordinate with its maintainers before any public disclosure.

Out of scope for this repository: vulnerabilities in Home Assistant Core, Supervisor, HA OS, MQTT brokers, network infrastructure, Ring cloud services or third-party components outside the pinned app path. You can still report them privately if the app integration increases their impact; we will direct you to the appropriate project where possible. Physical device access, social engineering, denial-of-service against production services and testing on accounts or systems you do not own are not authorized.

## Do not share secrets

Never send or publish:

- Ring passwords, 2FA codes, refresh tokens, session tokens or real account/location/device identifiers.
- MQTT usernames/passwords, broker URLs containing credentials, TLS private keys, client certificates or `/ssl` files.
- `disarm_code`, `livestream_user`, `livestream_pass`, RTSP/recording URLs or snapshots from real devices.
- Raw Home Assistant/app/broker logs, `options.json`, `ring-state.json`, unencrypted backups or screenshots containing any of the above.

Use synthetic credentials and placeholder identifiers in reports. If a secret was exposed, rotate it first and do not include the old value in the advisory. See [Operations](docs/OPERATIONS.md#safe-log-sharing) for redaction guidance.

## Safe research expectations

Act in good faith: use only accounts, devices and instances you are authorized to test; avoid privacy violations, data destruction and service disruption; stop testing if you encounter sensitive data and report what happened without further access. This project has no bug bounty program and does not state a response-time guarantee; reports are handled through the private advisory channel. Fixes and coordinated disclosure will be tracked in the advisory and, where appropriate, the changelog.

This policy is supported by the [Threat Model](docs/THREAT-MODEL.md), [Security Assessment](docs/SECURITY-ASSESSMENT.md) and [Fork Audit](docs/FORK-AUDIT.md).
