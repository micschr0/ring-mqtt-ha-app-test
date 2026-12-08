#!/usr/bin/env bash
# Synthetic proof for the guest logic in
# .github/workflows/verify-supervisor-app.yml: the fetch refspec remap, the
# repository identity check, numeric version ordering and the restore gate
# ordering. It also checks the workflow's trigger and hard constraints.
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
workflow=$repo/.github/workflows/verify-supervisor-app.yml
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

extract() {
    awk -v begin="# $1" -v end="# $2" '
        $0 ~ "^ *" begin "$" { inside = 1; match($0, /^ */); indent = RLENGTH; next }
        $0 ~ "^ *" end "$" { inside = 0; next }
        inside { print substr($0, indent + 1) }
    ' "$workflow"
}

pass() { printf 'PASS %s\n' "$1"; }
die() { printf 'FAIL %s\n' "$1" >&2; exit 1; }

extract guest-script-begin guest-script-end > "$work/guest.sh"
extract logic-begin logic-end > "$work/logic.sh"
extract restore-gates-begin restore-gates-end > "$work/restore.sh"
extract entity-logic-begin entity-logic-end > "$work/entity_logic.py"

bash -n "$work/guest.sh"
if command -v shellcheck >/dev/null 2>&1; then
    shellcheck -s sh -x "$work/guest.sh"
fi
pass 'guest script syntax'

REPO_URL='https://github.com/micschr0/ring-mqtt-ha-app-test'
ORIGINAL_FETCH=
# shellcheck disable=SC1091
. "$work/logic.sh"

baseline=$(fetch_refspec baseline)
[[ $baseline == '+refs/heads/verify/amd64:refs/remotes/origin/verify-amd64' ]] ||
    die 'baseline refspec is not the pinned verify/amd64 refspec'
[[ $baseline != *':refs/remotes/origin/main'* ]] ||
    die 'baseline refspec can move origin/main'
candidate=$(fetch_refspec candidate)
[[ $candidate == '+refs/heads/main:refs/remotes/origin/main' ]] ||
    die 'candidate refspec is not the canonical main refspec'
ORIGINAL_FETCH='+refs/heads/*:refs/remotes/origin/*'
[[ $(fetch_refspec candidate) == "$ORIGINAL_FETCH" ]] ||
    die 'candidate refspec does not reuse the recorded original'
pass 'refspec remap decision'

[[ $(repository_id "$REPO_URL") == 0d33c41d ]] ||
    die 'canonical URL does not derive repository id 0d33c41d'
[[ $(repository_id "${REPO_URL}/") != 0d33c41d ]] ||
    die 'a trailing slash must derive a different repository id'
[[ $(repository_id "${REPO_URL}.git") != 0d33c41d ]] ||
    die 'a .git suffix must derive a different repository id'
[[ "$(repository_id "$REPO_URL")_ring_mqtt_test" == 0d33c41d_ring_mqtt_test ]] ||
    die 'derived full app id is wrong'
pass 'repository identity'

version_lt 2026.12.7 2026.12.8 || die 'baseline must sort before candidate'
if version_lt 2026.12.8 2026.12.7; then die 'candidate must not sort before baseline'; fi
if version_lt 2026.12.8 2026.12.8; then die 'equal versions must not compare less'; fi
version_lt 2026.12.9 2026.12.10 || die 'version comparison must be numeric'
set +e
version_lt 2026.12 2026.12.1
rc=$?
set -e
[[ $rc -eq 2 ]] || die 'malformed version must be rejected with status 2'
pass 'version comparison'

mapfile -t gates < <(sed -n 's/^gate //p' "$work/restore.sh")
expected=(
    store-offer-before-restore
    restore-command
    store-offer-after-restore
    restored-version
    restored-fork
    restored-options
    restored-data
    restored-ready
)
[[ ${gates[*]} == "${expected[*]}" ]] ||
    die "restore gates differ: ${gates[*]}"
index_of() {
    local i
    for i in "${!gates[@]}"; do
        if [[ ${gates[$i]} == "$1" ]]; then
            printf '%s\n' "$i"
            return 0
        fi
    done
    return 1
}
previous=-1
for name in "${expected[@]}"; do
    current=$(index_of "$name") || die "missing restore gate $name"
    (( current > previous )) || die "restore gate $name is out of order"
    previous=$current
done
grep -Fq 'ha backups restore "$BACKUP_SLUG" --app "$APP_ID"' "$work/restore.sh" ||
    die 'restore is not the app-scoped Supervisor restore'
pass 'restore assertion ordering'

python3 - "$work/entity_logic.py" <<'PY'
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("entity_logic", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

base = {
    "unique_id": "ring_mqtt_lab_motion",
    "entity_id": "binary_sensor.ring_mqtt_lab_entity",
    "name": "Ring MQTT Lab Custom",
    "friendly_name": "Ring MQTT Lab Custom",
    "state": "on",
    "matches": 1,
    "duplicates": 0,
}
assert module.diff_snapshot(base, dict(base)) == []
for key, value in (
    ("unique_id", "other"),
    ("entity_id", "binary_sensor.other"),
    ("name", "Other"),
    ("friendly_name", "Other"),
    ("state", "off"),
    ("matches", 2),
    ("duplicates", 1),
):
    changed = dict(base)
    changed[key] = value
    assert module.diff_snapshot(base, changed), key
PY
pass 'entity snapshot comparison'

grep -Fq "eclipse-mosquitto@sha256:fa12172a051310efe5bcb7a6a11b77bd5faacb82cbacd7742aa758bf024fd8e4" "$work/guest.sh" ||
    die 'broker image is not pinned by the expected digest'
grep -Fq '"unique_id":"ring_mqtt_lab_motion"' "$work/guest.sh" ||
    die 'synthetic discovery unique_id is missing'
grep -Fq '"name":"Lab Motion"' "$work/guest.sh" ||
    die 'synthetic discovery name is missing'
grep -Fq "CUSTOM_ENTITY_ID='binary_sensor.ring_mqtt_lab_entity'" "$work/guest.sh" ||
    die 'custom entity_id is missing'
grep -Fq "CUSTOM_ENTITY_NAME='Ring MQTT Lab Custom'" "$work/guest.sh" ||
    die 'custom friendly name is missing'
pass 'entity fixture constants'

line_of() {
    grep -n -F "$1" "$work/guest.sh" | head -1 | cut -d: -f1
}
declare -A line
for gate in start-baseline entity-baseline entity-negative-name entity-negative-entity-id \
    upgrade-candidate entity-upgrade restored-ready entity-restore final-state entity-final; do
    value=$(line_of "gate $gate")
    [ -n "$value" ] || die "missing gate $gate"
    line[$gate]=$value
done
(( line[start-baseline] < line[entity-baseline] )) || die 'entity baseline gate is too early'
(( line[entity-baseline] < line[entity-negative-name] )) || die 'negative name gate is too early'
(( line[entity-negative-name] < line[entity-upgrade] )) || die 'negative name gate is too late'
(( line[entity-negative-entity-id] < line[entity-upgrade] )) || die 'negative entity gate is too late'
(( line[upgrade-candidate] < line[entity-upgrade] )) || die 'entity upgrade gate is too early'
(( line[restored-ready] < line[entity-restore] )) || die 'entity restore gate is too early'
(( line[entity-restore] < line[final-state] )) || die 'entity restore gate is too late'
(( line[final-state] < line[entity-final] )) || die 'entity final gate is too early'
pass 'entity gate ordering'

grep -Fxq 'permissions: {}' "$workflow" || die 'workflow permissions are not empty'
grep -Fq 'branches: [verify/supervisor-app]' "$workflow" ||
    die 'workflow does not trigger only on verify/supervisor-app'
grep -Fq "github.repository == 'micschr0/ring-mqtt-ha-app-test'" "$workflow" ||
    die 'workflow has no repository guard'
grep -Fq 'github.event.repository.fork == false' "$workflow" ||
    die 'workflow has no fork guard'
if grep -Fq 'actions/checkout' "$workflow"; then die 'workflow checks out sources'; fi
if grep -Fq 'secrets.' "$workflow"; then die 'workflow references secrets'; fi
pass 'workflow guards'

printf 'All supervisor app acceptance logic tests passed.\n'
