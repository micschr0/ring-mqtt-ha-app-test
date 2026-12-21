#!/usr/bin/env bash
# Fetch the pinned Ring-MQTT fork into a temporary directory, verify the commit
# and raw Git archive SHA-256, install production dependencies, and run the
# supervisor launcher/startup tests against the prepared source.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
fork_url=https://github.com/micschr0/ring-mqtt.git
revision=960b199afd02e36aa1d8c4badbde92807a92fe54
archive_sha256=424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14

work=$(mktemp -d "${TMPDIR:-/tmp}/ring-mqtt-fork.XXXXXX")
trap 'rm -rf "$work"' EXIT

fork="$work/fork"
archive="$work/fork-source.tar"
src="$work/src"
mkdir "$src"

git init -q "$fork"
git -C "$fork" fetch --depth=1 "$fork_url" "$revision"
test "$(git -C "$fork" rev-parse FETCH_HEAD)" = "$revision"
git -C "$fork" -c tar.umask=0002 archive --format=tar FETCH_HEAD > "$archive"

actual_sha256=$(sha256sum "$archive")
actual_sha256=${actual_sha256%% *}
if [[ $actual_sha256 != "$archive_sha256" ]]; then
    printf 'Fork source TAR SHA-256 mismatch: %s\n' "$actual_sha256" >&2
    exit 1
fi
test "$(git get-tar-commit-id < "$archive")" = "$revision"
tar -xf "$archive" -C "$src"
printf 'Verified fork %s with archive SHA-256 %s\n' "$revision" "$actual_sha256"

(
    cd "$src"
    export npm_config_cache="$work/npm-cache"
    npm ci --omit=dev --ignore-scripts --no-audit --fund=false
    npm audit --omit=dev
    npm audit signatures
)
cp "$repo/ring-mqtt/web-hardening.mjs" "$src/web-hardening.mjs"

node "$repo/test/supervisor-startup.mjs" "$src"
(
    cd "$src"
    node --test test/recording-discovery.test.js
)
node "$repo/test/fork-security.mjs" "$src"
