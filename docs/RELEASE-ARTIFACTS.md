# Ring-MQTT Release Artifacts and License Evidence (AMD64)

Documentation date: `2026-12-21`. Documentation baseline: app `2026.12.8`, source-only AMD64 package, pinned
Ring-MQTT fork commit `960b199afd02e36aa1d8c4badbde92807a92fe54` and raw Git
archive SHA-256
`424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14`.
This document describes the separate non-publishing release-evidence workflow
([`.github/workflows/release-evidence.yml`](../.github/workflows/release-evidence.yml))
and the license/notice collection verifier
([`test/collect-licenses.py`](../test/collect-licenses.py)). It does not grant
release approval. The workflow ran successfully in
[run 50904491941](https://github.com/micschr0/ring-mqtt-ha-app-test/actions/runs/50904491941)
on tested candidate commit `d6efb31c330a2df5b643c216590f7f418b9ca7ba` with
`ring-mqtt` package tree `8f88ce22d0d3b9958fe9a5be972d4e3aa4ca5e1d`; the final
documentation commit leaves `ring-mqtt/` unchanged, so the evidence binds to
the same package tree.

## Status and scope

**Executed successfully (2026-12-21) — non-publishing evidence produced and
verified:** [run 50904491941](https://github.com/micschr0/ring-mqtt-ha-app-test/actions/runs/50904491941)
on `release/evidence` passed both the `build` and `sign` jobs for tested
candidate commit `d6efb31...`/tree `8f88ce...`. The run produced and verified
the OCI archive, SPDX SBOM attestation, BuildKit SLSA provenance attestation,
keyless Cosign signature bundle over `SHA256SUMS`, license manifest and
packaged license/notice archive. The downloaded signed artifact checksum and
keyless signature were verified locally by the lead (`cosign verify-blob`:
`Verified OK`). No registry push, image publication, GitHub release, tag,
package upload, deployment or release approval occurred; the workflow remains
non-publishing and distribution is separately gated.

The final documentation commit changes no file under `ring-mqtt/`, so the
tested package tree remains `8f88ce...` and the evidence binds to the same
tree. Local offline validation covers Python unit tests with synthetic
fixtures, documentation/link checks, static workflow linting, secret scanning
and ordinary repository diff checks; the real runner build and verification
are recorded below. The [Release Evidence](RELEASE.md),
[Test Report](TEST-REPORT.md), [Architecture](ARCHITECTURE.md) and
[Fork Audit](FORK-AUDIT.md) documents describe the wider acceptance state and
remaining operator gates.

The workflow is deliberately **non-publishing**:

- it builds only the checked-in AMD64 source package, with the same pinned
  source-only recipe used by the AMD64 verification workflow;
- it produces an OCI archive as a build output only; it does not log in to a
  container registry, load or run the image, tag or push an image, publish a
  manifest list, create a release, or upload to a package registry;
- it runs `cosign sign-blob` for the evidence checksum file with GitHub OIDC
  keyless signing and stores the resulting Sigstore bundle in a GitHub Actions
  artifact; it does not sign or publish an OCI registry image;
- it avoids GitHub attestation APIs and does not rely on `actions/attest-*` for
  retention;
- no real Ring account, Ring device, Supervisor instance, private state file
  or deployment target is contacted.

A separate explicit release decision is required before any image, artifact,
package or evidence is distributed publicly. That decision must name the target
repository, ref, commit, app version, artifact checksums, signature identity,
license evidence and verification results.

## Triggers, permissions and pinned inputs

| Item | Value | Purpose |
| --- | --- | --- |
| Safe triggers | `push` to branch `release/evidence`; `workflow_dispatch` | A branch push lets the new workflow run before it exists on the default branch; manual dispatch is available once the workflow is on the default branch. `main`, tags and pull requests do not trigger it. |
| Repository guard | `github.repository == 'micschr0/ring-mqtt-ha-app-test'`, not a fork, not deleted | Prevents the release-evidence workflow from running in another repository. |
| Concurrency | `release-evidence-${{ github.ref }}`, `cancel-in-progress: false` | Prevents a newer run from cancelling an in-progress build/signing run. |
| Top-level permissions | `contents: read` | No write permissions at workflow level; no credentials are persisted by checkout. |
| Sign job permissions | `contents: read`, `id-token: write` | `id-token: write` is scoped only to the signing job for GitHub OIDC keyless signing. |
| Runner | `ubuntu-24.04` | Matches the existing AMD64 build workflow runner family; Docker CLI/engine comes from the GitHub-hosted runner. |
| Buildx plugin | `docker/buildx` `v0.39.1`, `buildx-v0.39.1.linux-amd64`, SHA-256 `903090816da68f8bc1a2ff5346dd163a5adacfce4548d003c75df42cd47a9bf4` | Downloaded from the official GitHub release, hash-verified before use, and loaded as `docker-buildx` through a private `DOCKER_CONFIG` plugin directory. Matches the official `checksums.txt` entry for `v0.39.1`; version and SHA-256 are recorded in `run-metadata.json`. |
| Checkout | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (`v7.0.1`) | Pinned by full commit SHA; `persist-credentials: false`. |
| Upload artifact | `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` (`v7.0.2`) | Pinned by full commit SHA. |
| Download artifact | `actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333` (`v8.0.2`) | Pinned by full commit SHA. |
| Cosign installer | `sigstore/cosign-installer@881c63bd87e38389154debd8331404ce7ca8a3ab` (`v4.1.4`) | Pinned by full commit SHA; installs `cosign` `v3.1.6`. |
| Cosign binary check | `sha256:318a99ade4156a0c4113aa983b46c0a0830fa7896a096c63121ee47b610a94c6` | Verified against the installed `cosign` binary in the sign job; matches the official `cosign_checksums.txt` entry for `cosign-linux-amd64` in release `v3.1.6`. |
| BuildKit builder image | `moby/buildkit:v0.35.2@sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c` | Same pinned BuildKit digest as the AMD64 verification workflow; verified against the Docker Hub OCI index manifest. |
| SBOM scanner image | `docker/buildkit-syft-scanner:1.13.0@sha256:a190379321cf51fba8c284a1834555b55e7bf58d577d574db23370461defc430` | Official BuildKit syft scanner generator pinned by tag and OCI index digest; verified through the Docker Hub registry manifest API. |
| Node.js base | `node:24.23.0-alpine3.25@sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54` | Defined in [`ring-mqtt/Dockerfile`](../ring-mqtt/Dockerfile); the workflow parses the version and Alpine branch from the committed Dockerfile for license source references. |
| Go build toolchain | `golang:1.27.5-bookworm@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e` | Defined in the Dockerfile bind mount; the workflow parses the version for Go license source references. |

Pins are verified from official sources as of 2026-12-21: GitHub tag refs for
action commit SHAs, the Docker Hub registry manifests for the BuildKit and
scanner digests, the official Sigstore release checksum file for `v3.1.6`, the
official Docker buildx release checksum file for `v0.39.1`, and
`test/verify-pins.py` also checks Node, Go stable and Alpine packages.
`test/verify-pins.py` enforces that the BuildKit image pin in
`release-evidence.yml` matches `verify-amd64.yml`, that the Cosign version and
binary SHA-256 match across `release-evidence.yml`,
`verify-supervisor-app.yml` and `verify-supervisor-lab.yml`, and verifies the
Buildx, Syft scanner and Cosign pins read-only. `test/check-renovate.py` verifies
Renovate coverage for all release-evidence tool pins and the E2E Cosign env pins
(`COSIGN_VERSION`/`COSIGN_SHA256`, one paired-line match per E2E workflow) alongside
the other regex-managed pin matches (24 total); the duplicated
BuildKit and Cosign pins are each grouped in one package rule so the affected
workflow files stay in sync. The E2E Cosign manager matches only the adjacent env
pair with no middle capture, and `test/test_verify_pins.py` simulates the
replacement to prove shell `$` sequences are not interpreted or duplicated. The
workflow contains no secret references; the sign job obtains only a short-lived
GitHub OIDC token through `id-token: write`.

## Workflow stages and artifact bundle

The `build` job runs only the checked-in `ring-mqtt/` tree through
`git archive "$GITHUB_SHA:ring-mqtt" | docker buildx build ... -`:

1. Verify `HEAD` matches `GITHUB_SHA`, validate the Dockerfile and manifest
   version/slug/AMD64/source-only contract, and extract the fork revision,
   archive SHA-256, Node/Alpine and Go pins into the run environment.
2. Download and SHA-256-verify the pinned buildx plugin, point a private
   `DOCKER_CONFIG` at it, and create a BuildKit builder with the pinned
   `moby/buildkit` image.
3. Build `linux/amd64` with `--pull`, `--provenance=mode=max`, and
   `--sbom="generator=<pinned scanner>"`, writing
   `ring-mqtt-app-amd64.oci.tar` plus `build-metadata.json`. The OCI output
   includes `name=ring-mqtt-app:${APP_VERSION}` so BuildKit emits SPDX and SLSA
   in-toto subjects bound to the platform image manifest digest. No image is
   loaded, started, tagged for a registry or pushed.
4. Run `python3 test/verify-oci.py ring-mqtt-app-amd64.oci.tar linux/amd64
   attestations` and record `oci-verification.json`. The verifier checks OCI
   layout/blob digests, the AMD64 platform manifest, excluded local
   agent/evidence paths, an SPDX SBOM predicate and a BuildKit SLSA provenance
   predicate bound to the platform image digest, rejecting empty or mismatched
   subject lists, and exports the verified predicates under `attestations/`.
5. Run `python3 test/collect-licenses.py --oci-tar
   ring-mqtt-app-amd64.oci.tar --repo-root "$GITHUB_WORKSPACE" --platform
   linux/amd64 --output licenses ...` with the extracted fork pin and version
   arguments. The collector verifies and archives repository `LICENSE`,
   `LICENSES/Apache-2.0.txt` and `LICENSES/rav1e-BSD-2-Clause.txt` in addition
   to image components, including required AOM/rav1e notice texts for the
   known Alpine `custom` license packages. A missing required component,
   changed/missing repository notice, unrecognized license text/metadata or
   missing source reference fails the step before upload or signing.
6. Write `run-metadata.json` from the same pinned workflow environment
   variables used by the build steps (non-publishing marker, run identity,
   app/fork/tool pins including Buildx `BUILDX_VERSION`/`BUILDX_SHA256`,
   BuildKit, Syft scanner and Cosign values, and OCI archive size/SHA-256),
   generate `SHA256SUMS` over every evidence file except the root
   `./SHA256SUMS` itself (so `licenses/SHA256SUMS` is covered), and upload the
   intermediate unsigned artifact with `retention-days: 1`.
7. The separate `sign` job downloads the unsigned artifact, checks
   `SHA256SUMS`, installs and hash-verifies pinned `cosign`, signs
   `SHA256SUMS` with keyless GitHub OIDC into `SHA256SUMS.sigstore.json`,
   verifies the signature with the exact workflow certificate identity and
   `https://token.actions.githubusercontent.com` issuer, re-checks
   `SHA256SUMS`, and uploads the final signed artifact with
   `retention-days: 90`.

The signed artifact root contains:

| Path | Contents |
| --- | --- |
| `ring-mqtt-app-amd64.oci.tar` | BuildKit OCI archive for the app image, with attached SPDX SBOM and BuildKit provenance attestations. |
| `build-metadata.json` | Buildx metadata for the OCI output. |
| `oci-verification.json` | JSON result from `test/verify-oci.py` (layout index hash, platform manifest digest, config digest, diff IDs and predicate types). |
| `attestations/<digest>.sbom.spdx.json` | Extracted SPDX predicate verified by `test/verify-oci.py`. |
| `attestations/<digest>.provenance.intoto.json` | Extracted in-toto SLSA provenance statement verified by `test/verify-oci.py`. |
| `run-metadata.json` | Repository, commit, ref, workflow ref, run id/attempt, app/fork/tool pins (including Buildx version/SHA-256, BuildKit, Syft scanner and Cosign), non-publishing flag and OCI archive size/SHA-256. |
| `VERIFICATION.md` | Run-specific signature identity, run URL and verification commands; covered by `SHA256SUMS`. |
| `licenses/license-manifest.json` | Structured verification manifest from `test/collect-licenses.py`, including repository LICENSE/Apache-2.0/rav1e BSD-2-Clause metadata and hashes, and Alpine custom-license evidence. |
| `licenses/licenses-and-notices.tar.gz` | Packaged notices, metadata snapshots, repository license notices, collected license/notice files and source references. |
| `licenses/SHA256SUMS` | SHA-256 sums of `license-manifest.json` and `licenses-and-notices.tar.gz`; itself listed in the outer `SHA256SUMS`. |
| `SHA256SUMS` | SHA-256 sums of every evidence file except the root `./SHA256SUMS` itself, including `licenses/SHA256SUMS`. |
| `SHA256SUMS.sigstore.json` | Keyless Sigstore bundle signing `SHA256SUMS` (signed artifact only; not listed in `SHA256SUMS` by design). |

`licenses/licenses-and-notices.tar.gz` contains:

- `license-manifest.json` — the same structured manifest, including
  `status`, `distribution_ready`, `blocking_issues`, `required_components`,
  repository `LICENSE`/`LICENSES/Apache-2.0.txt` and
  `LICENSES/rav1e-BSD-2-Clause.txt` hashes and metadata, Alpine
  custom-license evidence, npm/Go metadata, collected-file hashes and source
  references;
- `NOTICE.txt` — human-readable notices and component summary, including
  Alpine custom-license evidence and the rav1e notice attribution/source URL;
- `SOURCE-OFFERS.md` — source references for required components, Alpine
  packages, npm packages and Go modules;
- `metadata/apk-db-installed` — snapshot of `/lib/apk/db/installed`;
- `metadata/ring-mqtt-package.json`, `metadata/npm-packages.json`,
  `metadata/go-modules.json` and `metadata/fork-pins.txt`;
- `repository/LICENSE`, `repository/LICENSES/Apache-2.0.txt` and
  `repository/LICENSES/rav1e-BSD-2-Clause.txt` — verified repository root
  license, Apache-2.0 notice and required upstream rav1e BSD-2-Clause notice
  files;
- `rootfs/<path>` — collected license/notice files preserving their rootfs
  path (fork LICENSE and package manifest, Node runtime license, npm package
  license files, `/usr/share/licenses/**`,
  `/usr/share/licenses/ringstream/**`, matching `/usr/share/doc/**` notices
  including AOM/rav1e `LICENSE`/`PATENTS` evidence, and other collected
  notices).

The manifest is marked `status: "pass"` and `distribution_ready: true` only
when all required components are present and verified and no blocking issue is
recorded. Any blocking issue makes the script exit non-zero and writes
`status: "blocked"` with `distribution_ready: false`; the workflow stops before
uploading or signing evidence.

## Executed run evidence (50904491941)

Run [50904491941](https://github.com/micschr0/ring-mqtt-ha-app-test/actions/runs/50904491941/attempts/1)
(`release-evidence`, ref `refs/heads/release/evidence`, attempt 1; tested
candidate `d6efb31c330a2df5b643c216590f7f418b9ca7ba`, source package tree
`8f88ce22d0d3b9958fe9a5be972d4e3aa4ca5e1d`; `build` and `sign` jobs succeeded):

- **OCI archive:** `ring-mqtt-app-amd64.oci.tar`, `130,578,944` bytes, SHA-256
  `724f3822eca346ccd8cc1427d2e1e7a19cf534bff56221442bb6500306107e52`;
  `linux/amd64` platform manifest
  `sha256:ac141528b7041bfae623d54cd82c91a7d1780610e0ee724562d92a5ccab22d96`,
  config `sha256:effca3e5b544a9cafd8fbfed3730c8a98a4bdace597ef2864ca0959ebd4f1443`
  and layout index SHA-256
  `e9bbc21bbf06f55f69c58900fad31a1a09a2bd82715cd0cd1f6f43201b221970`.
  `test/verify-oci.py` verified the OCI layout and predicates
  `https://spdx.dev/Document` and `https://slsa.dev/provenance/v1`, with
  extracted attestations
  `3fe4dfd12016027e81c6a169ff45f55960251ed0ffcf476112903f5d5d9f1cc2.sbom.spdx.json`
  and
  `113dc2d519c3189559db63b4450133f84ff1c42425332a9d05a0c8ae8e618711.provenance.intoto.json`.
- **License and notice evidence:** `test/collect-licenses.py` reported
  `status: pass`, `distribution_ready: true`, `blocking_issues: 0`,
  `verified_components: 10/10`, `128` Alpine packages, `185` npm packages,
  `25` Go modules, `227` collected files and `warnings: 0`. Repository
  `LICENSE`, `LICENSES/Apache-2.0.txt` and
  `LICENSES/rav1e-BSD-2-Clause.txt` were verified and archived;
  `licenses/SHA256SUMS` is included in the outer `SHA256SUMS`.
- **Checksums and signature:** outer `SHA256SUMS` and
  `licenses/SHA256SUMS` verified; keyless `cosign sign-blob` produced
  `SHA256SUMS.sigstore.json`. Workflow `cosign verify-blob` returned
  `Verified OK` with certificate identity
  `https://github.com/micschr0/ring-mqtt-ha-app-test/.github/workflows/release-evidence.yml@refs/heads/release/evidence`
  and OIDC issuer `https://token.actions.githubusercontent.com`.
  The downloaded signed artifact zip SHA-256 is
  `7607219fca83fc73f9f78876b3d6eb79412afa3347faffbb7ab29e49b6fb0b4d`; the
  lead verified the checksum and `cosign verify-blob` locally (`Verified OK`).
- **Artifacts:** unsigned `ring-mqtt-release-evidence-unsigned`, artifact ID
  `17483171356`, size `128,909,474` bytes, retention `1` day; signed
  `ring-mqtt-release-evidence-signed`, artifact ID `17482767827`, size
  `128,916,523` bytes, retention `90` days.
- **`run-metadata.json`:** `schema: ring-mqtt-release-evidence/v1`,
  `non_publishing: true`, repository `micschr0/ring-mqtt-ha-app-test`, commit
  `d6efb31c330a2df5b643c216590f7f418b9ca7ba`, source package tree
  `8f88ce22d0d3b9958fe9a5be972d4e3aa4ca5e1d`, app version `2026.12.8`, ref
  `refs/heads/release/evidence`, run ID `50904491941`, attempt `1`, fork
  `960b199afd02e36aa1d8c4badbde92807a92fe54` with archive SHA-256
  `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14`, Node
  `24.23.0`, Go `1.27.5`, Alpine `3.25`, BuildKit
  `moby/buildkit:v0.35.2@sha256:806a47f64ca083ba5729962932a9a5221cce2caf09948e20e671161835091f0c`,
  Buildx `v0.39.1` (SHA-256 `903090816da68f8bc1a2ff5346dd163a5adacfce4548d003c75df42cd47a9bf4`),
  Syft scanner
  `docker/buildkit-syft-scanner:1.13.0@sha256:a190379321cf51fba8c284a1834555b55e7bf58d577d574db23370461defc430`
  and Cosign `v3.1.6`.
- **Non-publishing:** the run had no registry login/push, image publication,
  release/tag creation, package upload or deployment. The only external writes
  were the Actions artifact uploads and the keyless Sigstore transparency-log
  entry for the evidence checksum.

## Verification commands for the executed run

These commands verify the evidence produced by run 50904491941; the workflow
already ran the same checks on the runner and the lead verified the signature
locally. Use signed artifact ID `17482767827` or a copy preserved before
artifact retention expiry:

```bash
# Download the signed artifact for the executed run (or use a preserved copy before expiry).
gh run download 50904491941 -n ring-mqtt-release-evidence-signed -D evidence
cd evidence
```

Verify the keyless signature on `SHA256SUMS` first (the exact identity is the
run's workflow ref; the release/evidence branch push is shown, and
`workflow_dispatch` on the default branch uses `@refs/heads/main`):

```bash
cosign verify-blob \
  --bundle SHA256SUMS.sigstore.json \
  --certificate-identity 'https://github.com/micschr0/ring-mqtt-ha-app-test/.github/workflows/release-evidence.yml@refs/heads/release/evidence' \
  --certificate-oidc-issuer 'https://token.actions.githubusercontent.com' \
  SHA256SUMS

sha256sum --check SHA256SUMS
grep -Fq '  licenses/SHA256SUMS' SHA256SUMS
(cd licenses && sha256sum --check SHA256SUMS)
```

Verify the OCI archive, its SBOM/provenance attestations and that the recorded
verification output matches a fresh verification:

```bash
mkdir -p recheck-attestations
python3 ../test/verify-oci.py ring-mqtt-app-amd64.oci.tar linux/amd64 recheck-attestations \
  > recheck-oci-verification.json
jq -e --slurpfile recorded oci-verification.json '. == $recorded[0]' \
  recheck-oci-verification.json
diff -ru attestations recheck-attestations
jq -e '.packages | length > 0' attestations/*.sbom.spdx.json
for file in attestations/*.provenance.intoto.json; do
  jq -e '.predicateType | startswith("https://slsa.dev/provenance/")' "$file"
done
```

Verify the license manifest, archive and a fresh collection from the OCI
archive using the pins recorded in the checksum-covered `run-metadata.json`:

```bash
jq -e '.status == "pass" and .distribution_ready == true and
  (.blocking_issues | length == 0) and
  ([.required_components[] | .status] | all(. == "verified"))' \
  licenses/license-manifest.json
tar -tzf licenses/licenses-and-notices.tar.gz >/dev/null

python3 ../test/collect-licenses.py \
  --oci-tar ring-mqtt-app-amd64.oci.tar \
  --repo-root .. \
  --platform linux/amd64 \
  --output recheck-licenses \
  --fork-revision "$(jq -er '.fork_revision' run-metadata.json)" \
  --fork-source-sha256 "$(jq -er '.fork_source_sha256' run-metadata.json)" \
  --alpine-branch "$(jq -er '.alpine_branch' run-metadata.json)" \
  --go-version "$(jq -er '.go_version' run-metadata.json)" \
  --node-version "$(jq -er '.node_version' run-metadata.json)"

jq -e '.status == "pass" and .distribution_ready == true' \
  recheck-licenses/license-manifest.json
diff <(jq -S 'del(.generated_at)' licenses/license-manifest.json) \
     <(jq -S 'del(.generated_at)' recheck-licenses/license-manifest.json)
```

Check run metadata and confirm the workflow did not publish anything:

```bash
jq -e '.non_publishing == true and .repository == "micschr0/ring-mqtt-ha-app-test"
  and (.buildx_release | length > 0) and (.buildx_sha256 | length == 64)' \
  run-metadata.json
jq -r '.commit, .app_version, .fork_revision, .oci_archive.sha256' \
  run-metadata.json
```

## License and notice obligations by component (AMD64)

The collector verifies obligations mechanically and records evidence; it is not
a legal opinion. A distribution decision requires review of the resulting
manifest/archive plus the repository [LICENSE](../LICENSE).

| Component | Required evidence checked | License expectation | Source reference | Blocking condition |
| --- | --- | --- | --- | --- |
| Node.js runtime | Non-empty `/usr/local/LICENSE`; optional bundled npm/corepack/yarn license files collected when present. | Node.js license bundle (MIT and bundled notices); package source pin `24.23.0`. | `https://nodejs.org/dist/v24.23.0/` and `https://github.com/nodejs/node/tree/v24.23.0` | Missing or empty runtime license blocks. |
| Alpine base | `/etc/alpine-release` starts with `3.25.`; `alpine-baselayout`, `alpine-release`, `apk-tools` and `musl` present in `/lib/apk/db/installed`. | Recognized license expression from the APK `L:` metadata (e.g. `GPL-2.0-only`, `MIT`). | APK `U:` upstream URL plus Alpine aports `3.25-stable` paths (`main/alpine-baselayout`, `main/alpine-base`, `main/apk-tools`, `main/musl`). | Missing package, missing/unrecognized license metadata, missing source URL or wrong Alpine release blocks. |
| BusyBox | `busybox` package present with recognized license metadata. | GPL-2.0 family (`GPL-2.0-only` in the pinned image). | APK `U:` URL (`https://busybox.net/`) and Alpine aports `main/busybox` at `3.25-stable`. | Missing package, non-GPL-family metadata or missing source URL blocks. |
| OpenSSL | `libcrypto3` and `libssl3` present with matching versions. | Apache-2.0 (or legacy OpenSSL identifier). | APK `U:` URL (`https://www.openssl.org/`) and Alpine aports `main/openssl` at `3.25-stable`. | Missing library, version mismatch, unrecognized license or missing source URL blocks. |
| FFmpeg | `ffmpeg` and `ffmpeg-libs` present with matching versions; both installed explicitly by the recipe. Pinned `aom-doc=3.15.3-r0` and `rav1e-doc=0.8.1-r0` are installed explicitly to provide license documents for the transitive AV1 library dependencies. | GPL/LGPL family metadata (`GPL-2.0-or-later AND LGPL-2.1-or-later` in the pinned Alpine package). | APK `U:` URL (`https://ffmpeg.org/`) and Alpine aports `community/ffmpeg` at `3.25-stable`. | Missing package, version mismatch, unrecognized license or missing source URL blocks. |
| Other Alpine packages | Every installed package has `P`, `V`, recognized `L:` license metadata and a valid HTTP(S) `U:` source URL; all packages are recorded in the manifest, `NOTICE.txt`, `SOURCE-OFFERS.md` and the APK database snapshot. | Recognized SPDX-style license expression (rejects `unknown`, `NOASSERTION`, `custom`, `UNLICENSED`, empty or malformed values) except the exact known AOM/rav1e packages in the next row. | Each package's APK `U:` metadata plus Alpine aports branch reference. | Any installed package with missing/unrecognized license metadata or missing source URL blocks. |
| Alpine AOM/rav1e custom-license packages | `aom-libs` and `aom-doc` must have exact `L:BSD-2-Clause AND custom`; `rav1e-libs` and `rav1e-doc` must have exact `L:BSD-2-Clause custom`. AOM requires `/usr/share/doc/aom/LICENSE` (BSD-2-Clause with Alliance for Open Media copyright) and `/usr/share/doc/aom/PATENTS` (Alliance for Open Media Patent License 1.0). rav1e requires `/usr/share/doc/rav1e/PATENTS` (Alliance for Open Media Patent License 1.0) plus repository `LICENSES/rav1e-BSD-2-Clause.txt` matching the exact upstream rav1e `v0.8.1` LICENSE (SHA-256 `2dd0a109751e939dec3f80ddcfbc1ba91553f18c574399e85c159632182a2c0a`). All required files are collected and archived, with file hashes/references recorded per package and profile in the manifest. | `BSD-2-Clause` plus the Alliance for Open Media Patent License 1.0 for the Alpine `custom` component. | Alpine aports `main/aom` and `community/rav1e` at `3.25-stable`, `https://aomedia.org/`, and `https://github.com/xiph/rav1e/tree/v0.8.1` / `https://raw.githubusercontent.com/xiph/rav1e/v0.8.1/LICENSE`. | Missing/mismatched required license file, unknown package or non-exact expression using `custom`, or missing source reference blocks with `distribution_ready: false`. |
| Ring-MQTT fork | `/opt/ring-mqtt/LICENSE` contains MIT text with `Copyright (c) 2022 tsightler`; `/opt/ring-mqtt/package.json` names `ring-mqtt` and declares MIT; `/opt/ring-mqtt/fork-revision` and `/opt/ring-mqtt/fork-source-sha256` match the pins in the repository Dockerfile. | MIT. | `https://github.com/micschr0/ring-mqtt/tree/960b199afd02e36aa1d8c4badbde92807a92fe54` and the matching archive URL; raw Git archive SHA-256 `424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14`. | Missing/changed license text, missing package manifest or pin mismatch blocks. |
| npm production dependencies | `/opt/ring-mqtt/node_modules` package trees (including scoped and nested packages); every package has non-empty bundled license/notice text or recognized `license`/`licenses` metadata from its `package.json`; every direct dependency declared in the fork `package.json` is installed. | Each package's own license metadata/text; metadata-only packages are recorded in the manifest and `metadata/npm-packages.json`. Explicit `UNLICENSED`/unrecognized metadata blocks. | `https://registry.npmjs.org/<name>/<version>` plus the package's declared repository URL when present. | Missing package, missing/unrecognized license, missing direct dependency or missing source identity blocks. |
| Go toolchain, modules and `ringstream` | `/opt/ring-mqtt/ringstream/ringstream` present, non-empty and executable; `/usr/share/licenses/ringstream/toolchain/LICENSE` and `PATENTS` non-empty; module license directories `<module>@<version>` contain non-empty notices; required direct module roots (`github.com/google/uuid`, `github.com/gorilla/websocket`, `github.com/pion/interceptor`, `github.com/pion/rtcp`, `github.com/pion/rtp`, `github.com/pion/webrtc/v4`) are present. | Go BSD-style toolchain license plus `PATENTS`; each module's own license notices. | `https://go.dev/dl/go1.27.5.src.tar.gz`, `https://github.com/golang/go/tree/go1.27.5`, and for each collected module `https://proxy.golang.org/<escaped-module>/@v/<version>.zip` and `https://pkg.go.dev/<module>@<version>`. | Missing binary, toolchain notice, module notice or required direct module blocks. |
| Repository notices | [`LICENSE`](../LICENSE), [`LICENSES/Apache-2.0.txt`](../LICENSES/Apache-2.0.txt) and [`LICENSES/rav1e-BSD-2-Clause.txt`](../LICENSES/rav1e-BSD-2-Clause.txt) are read from the repository root passed as `--repo-root` (`$GITHUB_WORKSPACE` in the workflow). `LICENSE` is non-empty MIT text with `Copyright (c) 2022 tsightler` and `Copyright (c) 2026 micschr0 contributors`; the Apache file is non-empty text containing `Apache License` and `Version 2.0`; the rav1e notice is the exact upstream `v0.8.1` BSD-2-Clause LICENSE with `Copyright (c) 2017-2023, the rav1e contributors` (SHA-256 `2dd0a109751e939dec3f80ddcfbc1ba91553f18c574399e85c159632182a2c0a`, source `https://raw.githubusercontent.com/xiph/rav1e/v0.8.1/LICENSE`). All three files and hashes are recorded in the manifest `repository` section and archived under `repository/`. The obsolete v5 go2rtc MIT license notice was removed after confirming no tracked Markdown link referenced it. | Repository MIT attribution, retained Apache-2.0 notice and required upstream rav1e BSD-2-Clause notice. | Repository files (`LICENSE`, `LICENSES/Apache-2.0.txt`, `LICENSES/rav1e-BSD-2-Clause.txt`), `https://github.com/xiph/rav1e/tree/v0.8.1` and the upstream rav1e LICENSE URL. | Missing, empty or changed repository license/Apache-2.0/rav1e notice blocks with `distribution_ready: false`. |

Source references are pointers to pinned upstream commits, package metadata,
module proxies or Alpine aports paths; they are not a bundled full source
archive. Any required source availability review must be completed together
with the separate release approval.

## Collection script usage and local validation

`test/collect-licenses.py` uses only the Python standard library and accepts
either an extracted rootfs or an OCI archive:

```bash
# OCI archive path used by the workflow (no container is started).
python3 test/collect-licenses.py \
  --oci-tar ring-mqtt-app-amd64.oci.tar \
  --repo-root . \
  --platform linux/amd64 \
  --output licenses \
  --fork-revision 960b199afd02e36aa1d8c4badbde92807a92fe54 \
  --fork-source-sha256 424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14

# Or an extracted rootfs (for example from an offline docker create/export
# step that never starts the container and is not needed by this workflow).
python3 test/collect-licenses.py --rootfs extracted-rootfs --repo-root . --output licenses
```

`--repo-root` defaults to the repository containing the script and is passed
explicitly as `$GITHUB_WORKSPACE` by the workflow. The optional arguments
`--alpine-branch`, `--go-version` and `--node-version`
default to the pins in this document and are passed explicitly by the workflow
from the committed Dockerfile values. Exit code `0` means all required
components and obligations verified (`status: "pass"`, `distribution_ready:
true`); exit code `1` means blocked obligations or invalid input, with details
in stderr and `blocking_issues` in `license-manifest.json`. The OCI reader
validates blob digests, rejects absolute/`..` member paths, applies OCI
whiteouts, and ignores attestation manifests when selecting the AMD64 image.

Synthetic unit tests (no network, Docker or real image required):

```bash
python3 test/test_collect_licenses.py -v
```

They exercise a positive rootfs fixture, a positive BuildKit-shaped OCI archive
fixture with an attestation manifest, and negative fixtures covering missing
Alpine packages/licenses, missing Node/fork/Go notices, pin mismatches, missing
npm licenses/direct dependencies, unrecognized `UNLICENSED` metadata, empty
license text, unsupported platforms and OCI path traversal. They also cover
repository `LICENSE`/`LICENSES/Apache-2.0.txt` and rav1e notice inclusion,
upstream and own copyright attribution, Apache text validation, known AOM/rav1e
`custom` license evidence positive/negative coverage (missing/mismatched
required AOM/rav1e files, repository rav1e notice SHA-256/content, unknown
`custom` package/expression rejection) and blocked missing/changed repository
notices (10 passing tests). Repository checks
that can be run offline are `python3 test/check-docs.py`,
`python3 test/check-ci.py`, `python3 test/check-renovate.py`,
`python3 test/test_verify_pins.py -v`, and
`actionlint .github/workflows/release-evidence.yml` (using pinned actionlint
`1.7.12`). CI runs `python3 test/test_collect_licenses.py -v` and
`python3 test/test_verify_pins.py -v`.

## Retention and disclosure boundaries

- The final signed artifact uses `retention-days: 90`. GitHub's documented
  maximum artifact retention for public repositories is 90 days (private
  repositories allow up to 400 days, but this repository's public mode and
  portability make 90 days the practical cap). The intermediate unsigned
  artifact uses `retention-days: 1` and exists only to hand the build output to
  the OIDC-scoped signing job. For run 50904491941, signed artifact
  `17482767827` (`128,916,523` bytes) expires after 90 days and unsigned
  artifact `17483171356` (`128,909,474` bytes) after 1 day; preserve a verified
  copy of the signed bundle before expiry if durable retention is required.
- Actions artifacts and logs are temporary and expire. They are **not** a
  durable release archive; a maintainer must copy the verified signed artifact
  and verification outputs to an approved long-term storage location before
  expiry if the release decision requires retention. The workflow does not rely
  on GitHub attestation retention or `actions/attest-*`.
- Only public source/package metadata, public license texts, checksums, run
  identity and synthetic verification markers enter the bundle. No Ring
  credentials, tokens, private state, `/data` files, MQTT credentials or host
  paths are collected. The workflow never starts the app image, so no Ring or
  Supervisor network access is possible.
- Artifact visibility follows repository visibility: this is a public
  repository, so Actions artifacts and the signed checksum are readable by
  anyone with repository read access, and keyless signing records the signed
  blob digest and certificate in the public Sigstore transparency log. Do not
  add private evidence to the bundle; use the separate release approval before
  making any release artifact public.
- No image or OCI archive is pushed to a registry, no GitHub release is
  created, and no package is published by this workflow. The workflow's only
  external writes are the Actions artifact upload and, during keyless signing,
  the Sigstore transparency-log entry for the evidence checksum.

## Required separate approval and unverified gaps

Run 50904491941 verified the release-evidence pipeline on tested candidate
`d6efb31`/tree `8f88ce`. **Distribution and publication remain blocked pending
a separate explicit release approval** naming the target repository, ref,
commit, app version, artifact checksums, signature identity, license evidence
and verification results. The following were verified by run 50904491941:

- actual BuildKit `v0.35.2` build of the current source package, pinned Syft
  scanner `1.13.0` execution, SPDX/SLSA attestation binding and
  `test/verify-oci.py` verification against the real OCI archive;
- `test/collect-licenses.py` against the real built image metadata
  (`status: pass`, `distribution_ready: true`, `10/10` required components,
  `128` Alpine packages, `185` npm packages, `25` Go modules, `227` collected
  files, `0` warnings, `0` blocking issues);
- keyless `cosign sign-blob` using GitHub OIDC, Sigstore bundle generation,
  certificate identity/issuer verification and signed/unsigned artifact
  upload/download; the downloaded signed artifact checksum and local
  `cosign verify-blob` check were confirmed by the lead;
- actual license/notice archive contents, outer and license checksum files,
  and run metadata.

Remaining open items:

- **Retention:** GitHub Actions artifacts and logs expire (signed artifact
  `17482767827` after 90 days, unsigned `17483171356` after 1 day for run
  50904491941); preserve a verified signed copy before expiry if the release
  decision requires durable retention. The workflow does not rely on GitHub
  attestation retention or `actions/attest-*`.
- **Publication and distribution:** any registry push, image signature or
  publication, GitHub release, tag, package upload or deployment is explicitly
  out of scope and requires separate approval; none occurred.
- **Other operator gates:** real Ring login/2FA, devices, media playback,
  hardware, actual app MQTT broker connection after Ring login and Supervisor
  MQTT service resolution, browser test (`CHROME_BIN`), hosted Renovate and
  branch protection, runtime Protection Mode/AppArmor/UID/`CapEff`
  measurements, `verify-supervisor-lab` preflight and non-AMD64 architectures
  remain open as tracked in [Release Evidence](RELEASE.md) and
  [Test Report](TEST-REPORT.md).
- **Local execution limits:** the BuildKit/OCI/license pipeline was not run
  locally in this sandbox because its Docker daemon cannot execute build `RUN`
  steps or start containers; local tests cover synthetic fixtures only.
