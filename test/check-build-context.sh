#!/usr/bin/env bash
# Prove tracked files, ignore rules and the Docker build context exclude agent
# instructions, local evidence, dependencies and private runtime files.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo"

fail() {
    printf 'FAIL: %s\n' "$*" >&2
    exit 1
}

excluded_tracked='(^|/)(AGENTS\.md|CLAUDE\.md|\.agent-work|node_modules|local-evidence|evidence)(/|$)|(^|/)(ring-state\.json|options\.json|config\.json|\.env(\.[^/]*)?)$'
if git ls-files | grep -E "$excluded_tracked"; then
    fail 'excluded agent, evidence, dependency or runtime files are tracked'
fi
printf 'PASS tracked files exclude agent instructions, local evidence, node_modules and runtime secrets\n'

for path in \
    AGENTS.md \
    CLAUDE.md \
    .agent-work/example \
    node_modules/example \
    local-evidence/example \
    evidence/example \
    ring-mqtt/fork-source.tar \
    ring-mqtt/options.json \
    ring-mqtt/ring-state.json; do
    git check-ignore --no-index -q "$path" ||
        fail ".gitignore does not exclude $path"
done
printf 'PASS .gitignore excludes agent files, local evidence, node_modules and private runtime files\n'

[[ $(head -n 1 ring-mqtt/.dockerignore) == '**' ]] ||
    fail 'ring-mqtt/.dockerignore must start with a deny-all rule'
allowed=$(sed -n 's/^!//p' ring-mqtt/.dockerignore | sort)
expected=$'Dockerfile\nsupervisor.mjs\nweb-hardening.mjs'
if [[ $allowed != "$expected" ]]; then
    fail "ring-mqtt/.dockerignore allowlist differs: ${allowed//$'\n'/ }"
fi
for file in Dockerfile supervisor.mjs web-hardening.mjs; do
    [[ -f ring-mqtt/$file ]] || fail "allowed build-context file is missing: ring-mqtt/$file"
done
if grep -E '^![^/]*(^|/)?(AGENTS\.md|CLAUDE\.md|\.agent-work|node_modules|local-evidence|evidence)' ring-mqtt/.dockerignore; then
    fail 'ring-mqtt/.dockerignore allows an excluded path'
fi
printf 'PASS ring-mqtt/.dockerignore keeps a strict three-file build context\n'

printf 'All build-context and secret exclusion checks passed.\n'
