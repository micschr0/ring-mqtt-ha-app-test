# Contributing

Contributions are welcome through focused pull requests on the app repository. Read [SECURITY.md](SECURITY.md) first for vulnerability reporting: never report security issues in public issues or pull requests.

## Ground rules

- Use **synthetic data only**: no real Ring accounts, passwords, 2FA codes, refresh tokens, MQTT credentials, alarm codes, livestream credentials, private keys, real device/location IDs, stream/recording URLs, snapshots or unredacted logs/backups.
- Do not add secrets, local machine paths or local agent/evidence files to Git.
- Keep the app source-only unless a separately approved design changes it. Preserve pinned versions, image digests, fork commit/archive hash, lockfile integrity and the documented Supervisor minimum unless the change is explicitly about updating them.
- Write versioned documentation and commit messages in English. Use clear, concise English in code comments and user-facing text.
- Update tests and documentation together. Keep changes scoped; separate behavior changes from dependency/pin updates.
- Do not push to other repositories, publish images/packages or perform remote release actions without explicit authorization.

## Local checks

Run the checks relevant to your change from the repository root. Tools such as `actionlint`, `hadolint`, `shellcheck`, `gitleaks`, Node.js and Go are available in the project toolchain; use the versions pinned by the repository where applicable.

```bash
python3 test/check-docs.py
mise x aqua:gitleaks/gitleaks@8.30.1 -- gitleaks dir --no-banner --redact .
mise x aqua:rhysd/actionlint@1.7.12 -- actionlint
hadolint ring-mqtt/Dockerfile
shellcheck test/*.sh

schema_dir=$(mktemp -d)
python3 -m pip install --disable-pip-version-check --no-deps --only-binary=:all: \
  --require-hashes --target "$schema_dir" -r test/requirements-supervisor-schema.txt
PYTHONPATH="$schema_dir" python3 test/supervisor-schema.py

bash test/fork-fixture.sh
bash test/supervisor-app-acceptance.sh
bash test/supervisor-lab-readiness.sh
python3 test/verify-pins.py
bash test/fork-tests.sh
```

`test/verify-pins.py`, `test/fork-fixture.sh` and `test/fork-tests.sh` read external sources over the network and may take a few minutes; `test/fork-tests.sh` fetches the pinned fork and runs the production audit, Node tests and Go tests/vet. The browser test in `test/fork-tests.sh` is skipped when `CHROME_BIN` is unset — report it as skipped, not passed. Do not fake or bypass failed checksum, pin, audit or schema checks. Report exact commands, results and unrun checks in the pull request.

## Pull request expectations

- Explain the problem, the change and any security/operations impact.
- Link the relevant issue or ticket where one exists.
- Complete the [pull request template](.github/pull_request_template.md), including verification commands/results and known gaps.
- Keep commits in Conventional Commit style with a concise imperative subject.
- Do not include credentials, logs, screenshots with secrets, generated build artifacts or local-only files.
- Be respectful and follow the [Code of Conduct](CODE_OF_CONDUCT.md).
