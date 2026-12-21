# Upstream, Build and Release Strategy

Documentation baseline: app `2026.12.8`, source commit `0edb41b`, consolidation date `2026-12-21`. This document describes how the v6 app is maintained, built and verified. It does not authorize any push, publication, registry upload, signing or deployment. See [Release Evidence](RELEASE.md), [Architecture](ARCHITECTURE.md), [Migration](MIGRATION.md), [Operations](OPERATIONS.md), [Test Report](TEST-REPORT.md) and [Fork Audit](FORK-AUDIT.md).

## Components and ownership

- **Upstream Ring-MQTT:** `https://github.com/tsightler/ring-mqtt` by Tom Sightler and contributors (MIT). General device support and upstream APIs originate there.
- **Pinned fork:** `https://github.com/micschr0/ring-mqtt`, currently commit `960b199afd02e36aa1d8c4badbde92807a92fe54`. It contains the v6 application, local Ring client, retained MQTT behavior and the Go `ringstream` helper. It is packaged unmodified from the verified archive.
- **App repository:** `https://github.com/micschr0/ring-mqtt-ha-app-test`, app slug `ring_mqtt_test`, manifest version `2026.12.8`, canonical full ID `0d33c41d_ring_mqtt_test`. Contains the Supervisor manifest, Dockerfile, launcher, tests and documentation only; no application source is duplicated here.
- **Supervisor app model:** source-only. The manifest has no `image` field; Supervisor builds from the repository package on install/update. There is no `branch: dev` payload, no standalone go2rtc companion and no prebuilt or signed registry artifact in this repository.

## Versioning and identity

The app uses UTC CalVer `YYYY.M.N`: year, month without leading zero, and a monthly increment starting at `1`. The version in [`ring-mqtt/config.yaml`](../ring-mqtt/config.yaml) and the default `BUILD_VERSION` in [`ring-mqtt/Dockerfile`](../ring-mqtt/Dockerfile) must stay in sync. The pinned Ring-MQTT fork commit and helper version are independent of app CalVer.

- Keep the canonical repository URL `https://github.com/micschr0/ring-mqtt-ha-app-test` without suffix to preserve `0d33c41d_ring_mqtt_test` and the same-ID update path from `2026.12.1`/`2026.12.7`.
- `#amd64-preview` (`dfa6ce54_ring_mqtt_test`) and local apps (`local_ring_mqtt_test`) are separate identities. They require explicit migration and are not same-ID updates.
- AMD64 only; aarch64, armhf and armv7 are deliberately retired. Do not advertise or restore those platforms without a new explicit product decision and evidence.

## Source-only build process

1. Supervisor fetches the app package and builds `ring-mqtt/` with the committed Dockerfile.
2. Dockerfile fetches the pinned fork commit with a shallow Git fetch, verifies `FETCH_HEAD`, creates the raw Git archive with `git -c tar.umask=0002 archive --format=tar`, verifies the embedded commit ID (`git get-tar-commit-id`) and the archive SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14` before extracting. The checksum applies to this exact Git-tar construction; a GitHub codeload archive has a different layout.
3. A bind-mounted pinned Go toolchain image builds `ringstream` with `CGO_ENABLED=0`, `-mod=readonly -trimpath -ldflags '-s -w'`. The image records `fork-revision` and `fork-source-sha256`, ships the app MIT license and Go toolchain/module notices, and installs production Node dependencies with `npm ci --omit=dev --ignore-scripts --no-audit --fund=false` from the fork lockfile.
4. Alpine installs pinned `ffmpeg=9.1-r0` and `ffmpeg-libs=9.1-r0`; the build checks that encoders `libx264`, `libopus` and `aac` exist. The Node launcher `supervisor.mjs` is the entrypoint with Docker `init: true`.
5. Build needs official external sources: the pinned fork repository, Docker Hub base image indices, Alpine APK indexes, npm registry and Go module sources. A failed verification aborts the build; never add a network fallback or unpinned package.

## Pins and dependency update plan

Pins live in the Dockerfile, workflow and fork lockfile, and are checked by:

- `python3 test/verify-pins.py` — read-only official registry/index checks for Node, Go, BuildKit, Go stable listing, Alpine APK resolution and package URLs.
- `./test/fork-tests.sh` — verifies fork commit and raw archive SHA-256, runs `npm ci --ignore-scripts`, `npm audit --omit=dev`, `node --test`, `go test ./...` and `go vet ./...`.
- `python3 test/supervisor-schema.py` — validates against Supervisor `2026.12.0` schema sources and version/security-rating consistency.
- `bash test/fork-fixture.sh`, `test/supervisor-app-acceptance.sh`, `test/supervisor-lab-readiness.sh` — launcher/startup and workflow logic tests.

Update rules:

- Pin exact versions and immutable digests; keep lockfiles and existing integrity metadata (`npm`, Go sums) intact. Do not bypass checksum/signature failures.
- Separate dependency/version commits from behavior changes. For a fork update, first review/commit the fork change and tests, then update the fork commit and archive hash in the Dockerfile, workflow/docs and re-verify.
- Keep production dependencies free of install scripts and `file:`/local workarounds; remove unused tools rather than carrying legacy components. Keep system FFmpeg rather than bundling an unlicensed FFmpeg package.
- Follow upstream Ring-MQTT releases, Ring API changes, Supervisor minimum versions, Alpine APK updates and Go/npm advisories at each candidate round. Always re-check pins against official sources rather than relying on old notes.
- No Renovate/Dependabot configuration exists in this repository at this consolidation. If dependency automation is added later, it must update pins and lockfiles together, stay scoped, run the full verification suite, and require human review; it must not auto-merge, publish or push to the canonical release branch. Dependency updates must not be mixed with unrelated behavior changes.
- AppArmor profile, security headers and other hardening in the fork or app are separate changes with their own tests; the [Fork Audit](FORK-AUDIT.md) tracks remaining items.

## Verification levels

1. **Local static/unit checks:** actionlint, hadolint, ShellCheck, Supervisor schema, launcher/startup fixture, acceptance/lab logic tests, pin verification, fork archive/tests/audit, documentation link/anchor/banned-term checker and gitleaks scan. Record exact commands, tool versions and results; distinguish skipped tests (for example browser without `CHROME_BIN`) and network-dependent checks.
2. **Manual branch-push workflows:** `verify-amd64.yml` (AMD64 build and synthetic start), `verify-supervisor-lab.yml` (HAOS boot/preflight) and `verify-supervisor-app.yml` (Supervisor install/update/restore and synthetic Core entity checks) run only on explicit `verify/amd64`, `verify/supervisor-lab` and `verify/supervisor-app` pushes in the canonical repository. They are not part of `main`/pull-request CI. Record commit, run URL, version, full IDs, archive hash, image ID, phase timings and results without secrets before log retention expires.
3. **Historical evidence:** existing runs in [Release Evidence](RELEASE.md#evidence) apply to their pinned commits (including the `2026.12.7` baseline and supporting `2026.12.7`→`2026.12.8` upgrade/restore run). They are not automatically evidence for a later candidate.
4. **Final acceptance still open:** fresh installation of final `2026.12.8`, real Ring login/2FA, devices/events, live/recorded audio/video with snapshots, Supervisor MQTT service resolution and app broker connection, full Core backup/restore acceptance as applicable, browser test, runtime Protection Mode/AppArmor/UID/capability measurements. T1/T7/T11 and final candidate evidence will update release docs later. Do not claim unrun results.

## Release and publication boundaries

- No push, pull request, merge to `main`, registry push, image signature, package publication or deployment is authorized by this document or by a documentation update. Each requires separate explicit approval naming the target repository, ref, commit, version, artifacts and checks.
- The app has no `image` field and does not require a published image for Supervisor source builds. Keep it source-only unless a later approved change says otherwise.
- Never record secrets, tokens, credentials, private URLs, unencrypted backups or local machine paths in commits, docs or logs. Keep local agent instructions and evidence files out of Git.
- License and notice obligations for Ring-MQTT, system FFmpeg and Go/npm components must be reviewed before distributing any built image; repository license/notice cleanup is handled separately. Do not link obsolete license files from documentation.
- Report vulnerabilities privately according to [SECURITY.md](../SECURITY.md); treat fork findings with upstream coordination before external disclosure.
