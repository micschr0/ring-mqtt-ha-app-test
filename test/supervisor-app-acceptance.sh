#!/usr/bin/env bash
# shellcheck disable=SC2016
# Synthetic proof for the guest logic in
# .github/workflows/verify-supervisor-app.yml: dynamic candidate binding,
# the build-repaired 2026.12.1 baseline constants (original authentic source
# commit 0979af3/tree 20047ef plus the single busybox pin update), the fetch
# refspec remap, option filtering, repository identity, numeric version
# ordering, fresh-install path and the restore gate ordering. It also checks
# the workflow's trigger and hard constraints.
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
extract fresh-guest-script-begin fresh-guest-script-end > "$work/fresh-guest.sh"
extract logic-begin logic-end > "$work/logic.sh"
extract restore-gates-begin restore-gates-end > "$work/restore.sh"
extract entity-logic-begin entity-logic-end > "$work/entity_logic.py"
extract entity-script-begin entity-script-end > "$work/entity.py"

bash -n "$work/guest.sh"
bash -n "$work/fresh-guest.sh"
bash -n "$work/logic.sh"
if command -v shellcheck >/dev/null 2>&1; then
    shellcheck -s sh -x "$work/guest.sh"
    shellcheck -s sh -x "$work/fresh-guest.sh"
fi
pass 'guest scripts syntax'

python3 -m py_compile "$work/entity.py"
pass 'entity helper syntax'

REPO_URL='https://github.com/micschr0/ring-mqtt-ha-app-test'
# shellcheck disable=SC1091
. "$work/logic.sh"

baseline=$(fetch_refspec baseline)
[[ $baseline == '+refs/heads/main:refs/remotes/origin/verify-amd64' ]] ||
    die 'baseline refspec does not remap the existing main branch to origin/verify-amd64'
[[ $baseline != *':refs/remotes/origin/main'* ]] ||
    die 'baseline refspec can move origin/main'
candidate=$(fetch_refspec candidate)
[[ $candidate == '+refs/heads/verify/supervisor-app:refs/remotes/origin/verify-supervisor-app' ]] ||
    die 'candidate refspec is not the pinned verify/supervisor-app refspec'
[[ $candidate != *':refs/remotes/origin/main'* ]] ||
    die 'candidate refspec can move the pinned origin/main'
[[ $candidate != "$baseline" ]] || die 'candidate refspec reuses the baseline refspec'
if fetch_refspec other >/dev/null 2>&1; then
    die 'unknown refspec name was accepted'
fi
grep -Fq 'sup_git fetch --no-tags --depth=1 origin "$BASELINE_SHA"' "$work/guest.sh" ||
    die 'baseline fetch is not pinned by commit SHA'
grep -Fq 'sup_git update-ref refs/remotes/origin/main "$BASELINE_SHA"' "$work/guest.sh" ||
    die 'baseline origin/main is not pinned to the baseline commit'
grep -Fq 'sup_git config --local --replace-all remote.origin.fetch "$(fetch_refspec baseline)"' \
    "$work/guest.sh" ||
    die 'baseline store refspec is not selected through the logic helper'
# Simulate a store fetch against an existing remote main branch while
# origin/main stays pinned to the baseline commit.
git init -q --bare "$work/refspec-remote.git"
git init -q "$work/refspec-seed"
git -C "$work/refspec-seed" symbolic-ref HEAD refs/heads/main
git -C "$work/refspec-seed" -c user.name=Synthetic -c user.email=synthetic@example.invalid \
    commit --allow-empty -q -m baseline
baseline_commit=$(git -C "$work/refspec-seed" rev-parse HEAD)
git -C "$work/refspec-seed" remote add origin "$work/refspec-remote.git"
git -C "$work/refspec-seed" push -q origin main
git -C "$work/refspec-remote.git" symbolic-ref HEAD refs/heads/main
git clone -q "$work/refspec-remote.git" "$work/refspec-clone"
git -C "$work/refspec-seed" -c user.name=Synthetic -c user.email=synthetic@example.invalid \
    commit --allow-empty -q -m candidate
candidate_commit=$(git -C "$work/refspec-seed" rev-parse HEAD)
git -C "$work/refspec-seed" push -q origin main
git -C "$work/refspec-clone" update-ref refs/remotes/origin/main "$baseline_commit"
git -C "$work/refspec-clone" config --local --replace-all remote.origin.fetch "$baseline"
git -C "$work/refspec-clone" fetch -q origin
[[ $(git -C "$work/refspec-clone" rev-parse refs/remotes/origin/main) == "$baseline_commit" ]] ||
    die 'baseline fetch remap moved the pinned origin/main'
[[ $(git -C "$work/refspec-clone" rev-parse refs/remotes/origin/verify-amd64) == \
    "$candidate_commit" ]] ||
    die 'baseline fetch remap did not update the unused verify-amd64 ref from remote main'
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

version_lt 2026.12.1 2026.12.8 || die '2026.12.1 baseline must sort before 2026.12.8'
if version_lt 2026.12.8 2026.12.1; then die 'candidate must not sort before baseline'; fi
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
# The pattern intentionally contains literal shell variables.
# shellcheck disable=SC2016
grep -Fq 'ha backups restore "$BACKUP_SLUG" --app "$APP_ID"' "$work/restore.sh" ||
    die 'restore is not the app-scoped Supervisor restore'
grep -Fq 'assert_identity "$BASELINE_VERSION" "$BASELINE_STAGE" "restore"' "$work/restore.sh" ||
    die 'restore does not expect the 2026.12.1 experimental baseline'
grep -Fq 'restore did not restore the retired 2026.12.1 options' "$work/restore.sh" ||
    die 'restore does not verify the retired baseline options'
grep -Fq 'restored ring-state digest' "$work/restore.sh" ||
    die 'restore does not verify the private state digest'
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

if grep -Eq '/(home|Users|root)/' "$work/guest.sh" "$work/fresh-guest.sh" "$work/logic.sh" \
    "$work/restore.sh" "$work/entity.py"; then
    die 'extracted test logic contains a local host path'
fi
for script in guest.sh fresh-guest.sh; do
    grep -Fq "REPO_URL='https://github.com/micschr0/ring-mqtt-ha-app-test'" "$work/$script" ||
        die "$script: canonical repository URL is missing"
    grep -Fq "REPO_ID='0d33c41d'" "$work/$script" ||
        die "$script: canonical repository ID is missing"
    grep -Fq "APP_ID='0d33c41d_ring_mqtt_test'" "$work/$script" ||
        die "$script: canonical app ID is missing"
    [ "$(grep -Fc "CANDIDATE_SHA='__CANDIDATE_SHA__'" "$work/$script")" -eq 1 ] ||
        die "$script: candidate SHA placeholder is not unique"
    [ "$(grep -Fc "CANDIDATE_TREE='__CANDIDATE_TREE__'" "$work/$script")" -eq 1 ] ||
        die "$script: candidate tree placeholder is not unique"
    grep -Fq "CANDIDATE_VERSION='2026.12.8'" "$work/$script" ||
        die "$script: candidate version is missing"
    grep -Fq "CANDIDATE_FORK='960b199afd02e36aa1d8c4badbde92807a92fe54'" "$work/$script" ||
        die "$script: candidate fork marker expectation is missing"
    if grep -Fq 'ha apps uninstall' "$work/$script"; then
        die "$script: baseline uninstallation must not be used"
    fi
done
pass 'candidate binding placeholders'

for script in guest.sh fresh-guest.sh; do
    grep -Fq "= 'true ghcr.io/home-assistant/qemux86-64-homeassistant:2026.12.3' ] &&" "$work/$script" ||
        die "$script: readiness does not require the Home Assistant 2026.12.3 image"
    grep -Fq '$supervisor.data.version == "2026.12.4"' "$work/$script" ||
        die "$script: readiness does not require Supervisor 2026.12.4"
    grep -Fq '$supervisor.data.arch == "amd64" and $supervisor.data.healthy == true' "$work/$script" ||
        die "$script: readiness does not require a healthy amd64 Supervisor"
    grep -Fq '$supervisor.data.supported == true and $core.data.version == "2026.12.3") |' "$work/$script" ||
        die "$script: readiness does not require a supported Supervisor and Core 2026.12.3"
    if grep -Eq 'qemux86-64-homeassistant:2026\.12\.1|\$supervisor\.data\.version == "2026\.12\.0"|\$core\.data\.version == "2026\.12\.1"' "$work/$script"; then
        die "$script: readiness still expects stale Supervisor or Core pins"
    fi
done
grep -Fq 'select($os.data.version == "18.4" and $supervisor.data.version == "2026.12.4"' "$work/guest.sh" ||
    die 'upgrade guest readiness does not require HAOS 18.4'
grep -Fq -- "--arg haos '18.4'" "$work/fresh-guest.sh" ||
    die 'fresh guest readiness does not pin HAOS 18.4'
grep -Fq 'select($os.data.version == $haos and $supervisor.data.version == "2026.12.4"' "$work/fresh-guest.sh" ||
    die 'fresh guest readiness does not require HAOS 18.4 with the pinned Supervisor'
pass 'guest readiness version pins'

grep -Fq "BASELINE_SHA='b7030f26f3195890e3a00310bc05a0c7e62ccb5d'" "$work/guest.sh" ||
    die 'build-repaired 2026.12.1 baseline commit is not pinned'
if grep -Fq "BASELINE_SHA='0979af33180daa0c650c70f7ad7c4861ee608920'" "$work/guest.sh"; then
    die 'workflow still fetches the unmodified original baseline commit'
fi
grep -Fq "BASELINE_TREE='fba0adf5f866b5e0df4e25dc43ce229463387113'" "$work/guest.sh" ||
    die 'build-repaired 2026.12.1 baseline package tree is not pinned'
grep -Fq "BASELINE_VERSION='2026.12.1'" "$work/guest.sh" ||
    die '2026.12.1 baseline version is not pinned'
grep -Fq "BASELINE_STAGE='experimental'" "$work/guest.sh" ||
    die '2026.12.1 baseline stage is not experimental'
for needed in \
    'Repaired 2026.12.1 baseline (2026-12-21):' \
    '0979af33180daa0c650c70f7ad7c4861ee608920' \
    '20047ef79389451b5b2486fe1b0531a1a335deea' \
    'b7030f26f3195890e3a00310bc05a0c7e62ccb5d' \
    'fba0adf5f866b5e0df4e25dc43ce229463387113' \
    'busybox=1.37.0-r32 -> busybox=1.37.0-r35' \
    'Alpine v3.24' \
    '2026-12-21'; do
    grep -Fq "$needed" "$work/guest.sh" ||
        die "workflow does not document repaired baseline provenance: $needed"
done
if grep -Fq 'BASELINE_FORK' "$work/guest.sh" "$work/fresh-guest.sh"; then
    die '2026.12.1 baseline must not carry a fork marker expectation'
fi
if grep -Eq '474950a9523299b50fbe6095e8534f4245d709a4|afa7ca29cf23dc9b746608be7c80c2a2c77fa321|1690ccee291fbc6d50860b3ca2f82e760357d781|79e12085d68ba34d612f84e4a604fc162f626993|f37a6b0a9e6d53f8119722ea1360bc9e8be10162' "$workflow"; then
    die 'workflow still contains stale candidate or historical baseline hashes'
fi
grep -Fq 'CANDIDATE_SHA=$GITHUB_SHA' "$workflow" ||
    die 'candidate SHA is not bound to the triggering HEAD'
grep -Fq 'CANDIDATE_SHA == "$GITHUB_SHA"' "$workflow" ||
    die 'workflow does not assert candidate SHA equals GITHUB_SHA'
grep -Fq 'git/commits/$CANDIDATE_SHA' "$workflow" ||
    die 'workflow does not resolve the triggering commit through the GitHub API'
grep -Fq 'git/trees/$root_tree' "$workflow" ||
    die 'workflow does not resolve the root tree through the GitHub API'
grep -Fq 'select(.path == "ring-mqtt" and .type == "tree")' "$workflow" ||
    die 'workflow does not select the ring-mqtt tree entry'
grep -Fq 'CANDIDATE_SHA=%s\nCANDIDATE_TREE=%s' "$workflow" ||
    die 'workflow does not export the resolved candidate SHA and tree'
grep -Fq 'text.count(token) != 1' "$workflow" ||
    die 'workflow does not enforce exact placeholder injection'
pass 'dynamic candidate binding and build-repaired 2026.12.1 baseline pin'

grep -Fq "SHARED_OPTION_KEYS='" "$work/guest.sh" ||
    die 'upgrade guest does not define retained shared option keys'
grep -Fq "REMOVED_OPTION_KEYS='[\"branch\",\"legacy_ingress_password\",\"allow_insecure_mqtt\",\"legacy_ingress_admin_ids\"]'" "$work/guest.sh" ||
    die 'upgrade guest does not define the retired option keys'
grep -Fq '"debug":"false"' "$work/guest.sh" ||
    die 'baseline options do not exercise the old string debug type'
grep -Fq '.data.options.debug == "false"' "$work/guest.sh" ||
    die 'baseline API assertion does not check the string debug option'
grep -Fq 'assert_candidate_option_keys' "$work/guest.sh" ||
    die 'upgrade guest does not check candidate option keys'
grep -Fq 'assert_no_removed_options' "$work/guest.sh" ||
    die 'upgrade guest does not check removed option filtering'
if ! grep -Fq 'OPTION-API-DIFF' "$work/guest.sh" ||
    ! grep -Fq 'OPTION-FILE-DIFF' "$work/guest.sh"; then
    die 'upgrade guest does not record option differences'
fi
grep -Fq 'upgrade /data/ring-state.json digest' "$work/guest.sh" ||
    die 'upgrade guest does not verify private state preservation'
if ! grep -Fq 'upgrade retained Supervisor API shared options' "$work/guest.sh" ||
    ! grep -Fq 'upgrade retained app-visible shared options' "$work/guest.sh"; then
    die 'upgrade guest does not verify retained shared options'
fi
if grep -Fq 'assert_eq "$UPGRADE_OPTIONS" "$BASELINE_OPTIONS"' "$work/guest.sh"; then
    die 'upgrade guest still asserts an identical whole options digest'
fi
grep -Fq 'assert_no_fork baseline' "$work/guest.sh" ||
    die 'baseline start does not assert the absence of the fork marker'
grep -Fq 'assert_no_fork restore' "$work/guest.sh" ||
    die 'baseline restore does not assert the absence of the fork marker'
grep -Fq 'assert_fork "$CANDIDATE_FORK" upgrade' "$work/guest.sh" ||
    die 'upgrade does not assert the candidate fork marker'
grep -Fq 'ha apps update "$APP_ID"' "$work/guest.sh" ||
    die 'upgrade does not use the in-place Supervisor update'
grep -Fq 'ha apps install "$APP_ID"' "$work/guest.sh" ||
    die 'baseline install is missing'
pass 'baseline options and upgrade gates'

mapfile -t fresh_gates < <(sed -n 's/^gate //p' "$work/fresh-guest.sh")
fresh_expected=(
    boot-readiness
    repository-identity
    store-candidate
    fresh-default-options
    configure-fresh
    fresh-install
)
[[ ${fresh_gates[*]} == "${fresh_expected[*]}" ]] ||
    die "fresh-install gates differ: ${fresh_gates[*]}"
grep -Fq 'fresh install target is already installed' "$work/fresh-guest.sh" ||
    die 'fresh install does not refuse an existing installation'
grep -Fq 'fresh install app data already exists' "$work/fresh-guest.sh" ||
    die 'fresh install does not refuse dirty app data'
grep -Fq 'ha apps install "$APP_ID"' "$work/fresh-guest.sh" ||
    die 'fresh install does not install the candidate'
if grep -Fq 'ha apps update "$APP_ID"' "$work/fresh-guest.sh"; then
    die 'fresh install must not reuse the upgrade path'
fi
grep -Fq 'EXPECTED_DEFAULT_OPTIONS=' "$work/fresh-guest.sh" ||
    die 'fresh install does not check the exact default options'
grep -Fq '"enable_cameras":false' "$work/fresh-guest.sh" ||
    die 'fresh default options do not require enable_cameras=false'
grep -Fq '"debug":false' "$work/fresh-guest.sh" ||
    die 'fresh default options do not require debug=false'
grep -Fq '.data.options.debug == false and .data.options.enable_cameras == false' "$work/fresh-guest.sh" ||
    die 'fresh install does not assert default debug and camera options'
grep -Fq 'fresh install defaults contain removed options' "$work/fresh-guest.sh" ||
    die 'fresh install does not check for removed options'
grep -Fq 'chmod 644' "$work/fresh-guest.sh" ||
    die 'fresh install does not seed a permissive state file to verify normalization'
grep -Fq "assert_eq \"\$(stat -c '%a' \"\$APP_DATA/ring-state.json\")\" 600 'fresh ring-state.json mode'" "$work/fresh-guest.sh" ||
    die 'fresh install does not verify ring-state.json mode 0600'
grep -Fq 'assert_fork "$CANDIDATE_FORK" fresh' "$work/fresh-guest.sh" ||
    die 'fresh install does not assert the candidate fork marker'
grep -Fq 'wait_ready' "$work/fresh-guest.sh" ||
    die 'fresh install does not verify ingress readiness'
pass 'fresh installation path'

line_of() {
    grep -n -Fx "$1" "$work/guest.sh" | head -1 | cut -d: -f1
}
declare -A line
for gate in start-baseline media-helper-loopback media-helper media-helper-stop \
    media-helper-restart entity-baseline entity-negative-name entity-negative-entity-id \
    upgrade-candidate entity-upgrade restored-ready entity-restore core-backup core-diverge \
    core-restore-command core-app-identity core-value-reverted core-entity-digest \
    core-app-running final-state entity-final; do
    value=$(line_of "gate $gate")
    [ -n "$value" ] || die "missing gate $gate"
    line[$gate]=$value
done
(( line[upgrade-candidate] < line[media-helper-loopback] )) || die 'media loopback gate is too early'
(( line[media-helper-loopback] < line[media-helper] )) || die 'media helper gate is too early'
(( line[media-helper] < line[media-helper-stop] )) || die 'media stop gate is too early'
(( line[media-helper-stop] < line[media-helper-restart] )) || die 'media restart gate is too early'
(( line[media-helper-restart] < line[entity-upgrade] )) || die 'media restart gate is too late'
(( line[start-baseline] < line[entity-baseline] )) || die 'entity baseline gate is too early'
(( line[entity-baseline] < line[entity-negative-name] )) || die 'negative name gate is too early'
(( line[entity-negative-name] < line[entity-upgrade] )) || die 'negative name gate is too late'
(( line[entity-negative-entity-id] < line[entity-upgrade] )) || die 'negative entity gate is too late'
(( line[upgrade-candidate] < line[entity-upgrade] )) || die 'entity upgrade gate is too early'
(( line[restored-ready] < line[entity-restore] )) || die 'entity restore gate is too early'
(( line[entity-restore] < line[core-backup] )) || die 'core backup gate is too early'
(( line[core-backup] < line[core-diverge] )) || die 'core divergence gate is too early'
(( line[core-diverge] < line[core-restore-command] )) || die 'core restore gate is too early'
(( line[core-restore-command] < line[core-app-identity] )) || die 'core identity gate is too early'
(( line[core-app-identity] < line[core-value-reverted] )) || die 'core value gate is too early'
(( line[core-value-reverted] < line[core-entity-digest] )) || die 'core digest gate is too early'
(( line[core-entity-digest] < line[core-app-running] )) || die 'core running gate is too early'
(( line[core-app-running] < line[final-state] )) || die 'core running gate is too late'
(( line[final-state] < line[entity-final] )) || die 'entity final gate is too early'
pass 'entity gate ordering'

grep -Fq "ha backups new --name ring-mqtt-full-core" "$work/guest.sh" ||
    die 'full Core backup is missing'
if grep -Eq 'ha backups new --name ring-mqtt-full-core.*--app' "$work/guest.sh"; then
    die 'the Core backup is filtered to one app instead of full'
fi
# The pattern intentionally contains literal shell variables.
# shellcheck disable=SC2016
grep -Fq 'ha backups restore "$CORE_BACKUP_SLUG"' "$work/guest.sh" ||
    die 'full Core restore is missing'
# The pattern intentionally contains a literal shell variable.
# shellcheck disable=SC2016
if grep -Eq 'ha backups restore "\$CORE_BACKUP_SLUG".*--app' "$work/guest.sh"; then
    die 'the Core restore is app-scoped instead of full'
fi
if ! grep -Fq '.data.type' "$work/guest.sh" ||
    ! grep -Fq "full backup type" "$work/guest.sh"; then
    die 'the backup type is not asserted'
fi
grep -Fq 'input_text/create' "$work/guest.sh" ||
    die 'the Core API change does not create an input helper'
grep -Fq 'save_persistent_states' "$work/guest.sh" ||
    die 'persistent Core state is not saved before the backup'
grep -Fq '/config/.storage/input_text' "$work/guest.sh" ||
    die 'the Core helper storage is not flushed before the backup'
if grep -Eq 'evidence[^|]*livestream|printf[^|]*LIVESTREAM_(USER|PASS)' "$work/guest.sh"; then
    die 'the synthetic livestream credentials are written to the log'
fi
pass 'core backup and media gate wiring'

grep -Fxq 'permissions: {}' "$workflow" || die 'workflow permissions are not empty'
grep -Fq 'branches: [verify/supervisor-app]' "$workflow" ||
    die 'workflow does not trigger only on verify/supervisor-app'
grep -Fq "github.repository == 'micschr0/ring-mqtt-ha-app-test'" "$workflow" ||
    die 'workflow has no repository guard'
grep -Fq 'github.event.repository.fork == false' "$workflow" ||
    die 'workflow has no fork guard'
grep -Fq 'mode: [upgrade, fresh]' "$workflow" ||
    die 'workflow does not run independent upgrade and fresh-install jobs'
grep -Fq 'fail-fast: false' "$workflow" ||
    die 'matrix jobs could cancel each other'
grep -Fq 'ACCEPTANCE_MODE: ${{ matrix.mode }}' "$workflow" ||
    die 'workflow does not select the matrix acceptance mode'
if grep -Fq 'actions/checkout' "$workflow"; then die 'workflow checks out sources'; fi
if grep -Fq 'secrets.' "$workflow"; then die 'workflow references secrets'; fi
pass 'workflow guards'

printf 'All supervisor app acceptance logic tests passed.\n'
