# Test Report

Baseline: app `2026.12.8`, source commit `0edb41b`, consolidation date `2026-12-21`. This report separates checks actually run for this consolidation from historical evidence and unverified gates. No new GitHub Actions CI run, Docker image run or Supervisor guest run was performed for this documentation consolidation.

## Actual local verification

All commands below were run in this checkout on Linux AMD64 with Node `v26.15.1`, npm `11.21.3`, Go `1.27.5`, Python `3.14.4`, shellcheck `0.12.0`, hadolint `2.17.0`, actionlint `1.7.12`, Renovate `45.44.5` and gitleaks `8.30.1`. The app image itself pins Node `24.23.0-alpine3.25`; the fork audit also records Node `24.23.0` fork-test results, while the local fork tests here ran with Node `26.15.1`. No JavaScript source changed in this work, so no `node --check` run applies.

| Check | Command | Exit | Result summary |
| --- | --- | --- | --- |
| Documentation links, anchors, banned names | `python3 test/check-docs.py` | `0` | `PASS: 18 Markdown files, 166 relative links, 5 linked Markdown targets and banned-pattern checks clean`. |
| Secret scan | `mise x aqua:gitleaks/gitleaks@8.30.1 -- gitleaks dir --no-banner --redact .` | `0` | `no leaks found`; `.gitleaks.toml` extends default rules with a test/workflow-only synthetic-fixture allowlist. |
| GitHub Actions lint | `mise x aqua:rhysd/actionlint@1.7.12 -- actionlint` | `0` | No diagnostics. |
| Dockerfile lint | `hadolint ring-mqtt/Dockerfile` (using the pinned hadolint `2.17.0` tool) | `0` | No findings. |
| Shell lint | `shellcheck test/*.sh` | `0` | No findings. |
| Renovate official validation | `npx --yes --package renovate@45.44.5 -- renovate-config-validator --strict` | `0` | `Validating renovate.json`; `Config validated successfully against 1 file(s)`. |
| Renovate policy/pin coverage | `python3 test/check-renovate.py` | `0` | Policy valid (no automerge, 3-day cooldown, security priority, patch/digest groups); all Dockerfile, Git SHA, fork, BuildKit, Mosquitto, HAOS and QEMU/OVMF pins covered (18 regex matches). |
| CI/workflow/Dockerfile policy | `python3 test/check-ci.py` | `0` | CI concurrency/npm cache, workflow permissions/pins, Dockerfile cache mounts and 400 MiB AMD64 image size budget policy valid. |
| Image size budget unit tests | `python3 test/test_check_image_size.py -v` | `0` | 6 tests passed: 400 MiB constant, inspect parsing, acceptance at/below budget, rejection over budget/wrong platform/invalid values. |
| Supervisor schema | `python3 -m pip install --disable-pip-version-check --no-deps --only-binary=:all: --require-hashes --target <temp-dir> -r test/requirements-supervisor-schema.txt` then `PYTHONPATH=<temp-dir> python3 test/supervisor-schema.py` | `0` | `Supervisor 2026.12.0 (8ee64eb99ba0): valid ring-mqtt/config.yaml 2026.12.8 (amd64, security rating 7)`; `valid repository.yaml`; schema checks passed. |
| Pin verification | `python3 test/verify-pins.py` | `0` | Official-source checks passed for Node `24.23.0-alpine3.25`, Go `1.27.5-bookworm`, BuildKit `v0.35.2`, Go stable `go1.27.5`, Alpine `v3.25` `ffmpeg=9.1-r0`, `ffmpeg-libs=9.1-r0`, `git=2.56.1-r0`. |
| Build context and exclusion checks | `bash test/check-build-context.sh` | `0` | Tracked files exclude agent instructions/evidence/runtime secrets; `.dockerignore` keeps the strict three-file context. |
| OCI verifier unit tests | `python3 test/test_verify_oci.py -v` | `0` | 11 tests passed. |
| Launcher/startup fixture | `TMPDIR=<temp-dir> bash test/fork-fixture.sh` | `0` | Dockerfile pins read and verified: fork `960b199afd02e36aa1d8c4badbde92807a92fe54` and raw tar SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14`; production npm audit 0 and 185 verified signatures; all 4 positive launcher cases, 18 rejection cases, 9 recording-discovery tests and fork security checks passed. |
| Supervisor app logic | `bash test/supervisor-app-acceptance.sh` | `0` | 11 checks passed: guest/entity syntax, refspec remap, repository identity, version comparison, restore ordering, entity snapshot comparison, fixture constants, entity gate ordering, Core/media gate wiring, workflow guards. |
| Supervisor lab logic | `bash test/supervisor-lab-readiness.sh` | `0` | 9 checks passed: `200-running`, `200-starting`, `401-unauthorized`, `404-not-found`, `200-invalid-json`, `unreachable`, `no-env`, `timeout`, `boot-evidence`. |
| Fork tests and audit | `TMPDIR=<temp-dir> bash test/fork-tests.sh` | `0` | Archive verified; `npm ci --ignore-scripts` added 270 packages and reported 4 vulnerabilities in the full graph (3 moderate, 1 critical); `npm audit --omit=dev` found 0 vulnerabilities with 270 verified signatures; `node --test` ran 28 tests with 27 passed, 0 failed, 1 skipped (browser test without `CHROME_BIN`); `go test ./...` passed (`ok ringstream`); `go vet ./...` passed. |
| Image build metadata check | `docker buildx build --check --platform linux/amd64 --build-arg BUILD_VERSION=2026.12.8 --build-arg BUILD_REVISION=local-check -f ring-mqtt/Dockerfile ring-mqtt` | `1` | Environment limitation, not a lint claim: failed at `Dockerfile:1` with `failed to solve: exit code: 1`; a minimal control Dockerfile with the same syntax directive fails identically under this daemon. Dockerfile lint passed via hadolint and static stage/cache checks in `test/check-ci.py`. |

## Historical evidence (not rerun here)

### Existing pinned release evidence

[Release Evidence](RELEASE.md#evidence) preserves historical run links and exact hashes for earlier pinned candidates:

- Fork audit and archive/source checks for `960b199` and the `2026.12.8` build evidence recorded in [Fork Audit](FORK-AUDIT.md).
- Historical GitHub AMD64 build/synthetic start run `48020461969` for commit/package pinned there, with image ID recorded in [Release Evidence](RELEASE.md#v6-acceptance). No new CI run was triggered for this consolidation.
- Historical Supervisor guest runs `48107927181` and `48201050092` for the pinned `2026.12.7` baseline and supporting `2026.12.7`→`2026.12.8` update/restore. These are supporting evidence only for the pinned candidate/workflow; they do not prove fresh `2026.12.8` installation, final candidate acceptance or Ring/media behavior.
- Fork audit reports Node `24.23.0` and `26.15.1` fork test results (27 passed, 1 skipped), Go tests/vet, production audit 0 and development-only npm findings. Those documented runs are not newly executed by this report beyond the local run above.

### Earlier prototype evidence

Earlier v5-era prototype rounds (2026-12-04 through 2026-12-06, before the v6 source import) recorded local lint/schema checks, synthetic media checks on go2rtc and helper prototypes, a private CI run whose smoke containers failed and uploaded no artifacts, and overlay/companion designs. Those results concern earlier source commits and old components that are retired in v6 (bundled go2rtc/companion, S6/Bashio, dev payload, legacy ingress/options). They are not evidence for the current source-only v6 build, `ringstream`/system FFmpeg media path, Supervisor launcher or current pins, and are not relied on as v6 acceptance. No internal repository names or local paths are cited here.

## Unverified gates and omissions

- **No new CI or E2E run:** this work did not trigger GitHub Actions, build or load a fresh Docker image, start a container, or boot a Supervisor guest. Historical run evidence remains tied to its original commits.
- **Docker image build and size gate:** the local Docker daemon cannot run build `RUN` steps (`runc`/session-keyring restriction), so the multi-stage Dockerfile build, cache-mount reuse, final payload contents and actual `linux/amd64` image size were not measured locally. The 400 MiB budget was checked statically and with unit-tested helper logic; static estimates from official Node layers, Alpine v3.25 FFmpeg closure, production npm install and a local stripped ringstream build are in the low-to-mid 300 MiB range. `docker buildx build --check` also failed identically on a minimal control Dockerfile in this environment, so it is not counted as a Dockerfile validation pass. Actual enforcement is the first manual `verify-amd64` run.
- **Renovate runtime and branch protection:** `npx --yes --package renovate@45.44.5 -- renovate-config-validator --strict` passed and offline policy/pin coverage checks passed; no hosted Renovate app run, branch/PR creation, dependency-dashboard issue, fork-repository Renovate onboarding or GitHub branch-protection setting was executed or verified. Maintainers must configure the required `verify` check and review coupled pin PRs as documented in [Upstream Strategy](UPSTREAM-STRATEGY.md#pins-and-dependency-update-plan).
- **Fresh install of final `2026.12.8`:** not demonstrated by the historical guest run (it installed baseline `2026.12.7` then upgraded). Final local-main state and final candidate evidence will be updated by T1/T7/T11 later.
- **Ring and media:** real Ring login with 2FA, doorbell/camera events, live and recorded audio/video, snapshots, Generic Camera on HA OS, Supervisor MQTT service resolution and app broker connection are unverified here. No live hardware or Ring service access was used.
- **Supervisor runtime boundary:** effective Protection Mode, AppArmor profile, process UID, `CapEff`, mounts and socket reachability were not measured on a target host.
- **Browser test:** skipped because `CHROME_BIN` is unset; no browser UI or cross-site/preflight test was run.
- **Fork audit follow-ups:** `X-Powered-By` and missing security headers (app-side hardening handled by another work item), explicit Origin/preflight tests, dedicated login timer cleanup test, development-only dependency findings, `aedes` changelog statement and absence of `govulncheck` remain as documented in [Fork Audit](FORK-AUDIT.md) and [Security Assessment](SECURITY-ASSESSMENT.md).
- **Network-dependent checks:** `verify-pins.py` and fork tests used external read access to official registries/sources at run time; results are point-in-time and not a guarantee against future upstream changes.
