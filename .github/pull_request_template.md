## Summary

<!-- What problem does this change solve? Link the issue or ticket. -->

## Scope and impact

- Affected area(s):
- Security/operations impact:
- Documentation updated:

## Verification

List the exact commands you ran and their results. Do not claim checks you did not run.

- [ ] `python3 test/check-docs.py` — result:
- [ ] `mise x aqua:gitleaks/gitleaks@8.30.1 -- gitleaks dir --no-banner --redact .` — result:
- [ ] `actionlint`, `hadolint ring-mqtt/Dockerfile`, `shellcheck test/*.sh` — result:
- [ ] Supervisor schema validation (`test/supervisor-schema.py`) — result:
- [ ] `test/fork-fixture.sh`, `test/supervisor-app-acceptance.sh`, `test/supervisor-lab-readiness.sh` — result:
- [ ] `test/verify-pins.py`, `test/fork-tests.sh` — result:
- [ ] Other:

Unrun or skipped checks and known gaps:

## Checklist

- [ ] Changes are minimal and scoped; behavior and dependency/pin updates are separated.
- [ ] No real credentials, tokens, 2FA codes, alarm codes, private keys, device/location IDs, stream URLs, raw logs or unencrypted backups are included.
- [ ] Synthetic data used only; tests updated where behavior changed.
- [ ] Pins/lockfiles preserved unless intentionally updated and verified against official sources.
- [ ] Versioned docs are English and links/anchors pass `test/check-docs.py`.
- [ ] No push, publication, release or remote action is included unless separately authorized.
