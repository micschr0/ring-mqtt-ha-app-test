#!/usr/bin/env bash
# Fetch the pinned Ring-MQTT fork archive, verify its commit and SHA-256, then
# run the fork's production audit, Node tests and Go tests from the v6 repo.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
dockerfile=$repo/ring-mqtt/Dockerfile

for tool in git sha256sum tar npm node go; do
    command -v "$tool" >/dev/null 2>&1 || {
        printf 'FAIL: required tool not found: %s\n' "$tool" >&2
        exit 1
    }
done

mapfile -t revisions < <(
    sed -nE 's/^[[:blank:]]*revision=([0-9a-f]{40});[[:blank:]]*\\$/\1/p' "$dockerfile"
)
mapfile -t archive_digests < <(
    sed -nE 's/^[[:blank:]]*archive_sha256=([0-9a-f]{64});[[:blank:]]*\\$/\1/p' "$dockerfile"
)
if (( ${#revisions[@]} != 1 )); then
    printf 'FAIL: expected exactly one revision=<40 hex>; declaration in %s\n' "$dockerfile" >&2
    exit 1
fi
if (( ${#archive_digests[@]} != 1 )); then
    printf 'FAIL: expected exactly one archive_sha256=<64 hex>; declaration in %s\n' "$dockerfile" >&2
    exit 1
fi
revision=${revisions[0]}
expected_sha256=${archive_digests[0]}

work=$(mktemp -d "${TMPDIR:-/tmp}/ring-mqtt-fork-tests.XXXXXX")
trap 'rm -rf "$work"' EXIT

printf 'Fetching Ring-MQTT fork commit %s...\n' "$revision"
git init -q "$work/fork"
git -C "$work/fork" fetch -q --depth=1 https://github.com/micschr0/ring-mqtt.git "$revision"
actual_revision=$(git -C "$work/fork" rev-parse FETCH_HEAD)
if [[ $actual_revision != "$revision" ]]; then
    printf 'FAIL: fetched commit %s, expected %s\n' "$actual_revision" "$revision" >&2
    exit 1
fi

archive=$work/fork-source.tar
git -C "$work/fork" -c tar.umask=0002 archive --format=tar FETCH_HEAD > "$archive"
actual_sha256=$(sha256sum "$archive")
actual_sha256=${actual_sha256%% *}
if [[ $actual_sha256 != "$expected_sha256" ]]; then
    printf 'FAIL: fork source TAR SHA-256 %s, expected %s\n' \
        "$actual_sha256" "$expected_sha256" >&2
    exit 1
fi
embedded_revision=$(git -C "$work/fork" get-tar-commit-id < "$archive")
if [[ $embedded_revision != "$revision" ]]; then
    printf 'FAIL: archive embeds commit %s, expected %s\n' \
        "$embedded_revision" "$revision" >&2
    exit 1
fi
printf 'Verified fork archive: commit=%s sha256=%s\n' "$revision" "$actual_sha256"
printf 'Toolchain: node %s, npm %s, go %s\n' \
    "$(node --version)" "$(npm --version)" "$(go version | awk '{print $3}')"

mkdir "$work/src"
tar -xf "$archive" -C "$work/src"
cd "$work/src"

printf '\n== npm ci --ignore-scripts ==\n'
npm ci --ignore-scripts

printf '\n== npm audit --omit=dev and signatures ==\n'
npm audit --omit=dev
npm audit signatures

printf '\n== node --test ==\n'
if [[ -z ${CHROME_BIN:-} ]]; then
    printf 'Note: CHROME_BIN is unset; the browser test is skipped by node --test.\n'
fi
node --test

printf '\n== go test ./... and go vet ./... (ringstream) ==\n'
(
    cd ringstream
    go test ./...
    go vet ./...
)

printf '\nAll fork checks passed for %s.\n' "$revision"
