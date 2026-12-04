#!/usr/bin/env bash
set -euo pipefail

app=$1
platform=$2
image=$3
work=$(mktemp -d)
token=synthetic-supervisor-token
supervisor_image=docker.io/library/node:22.23.5-alpine3.24@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a

resource_id() {
    local id
    [[ -s "$work/$1.cid" ]] || return 1
    id=$(<"$work/$1.cid")
    [[ $id =~ ^[0-9a-f]{64}$ ]] || return 1
    printf '%s\n' "$id"
}

cleanup() {
    local result=$? role id
    for role in supervisor candidate dev bad-mqtt no-token; do
        if id=$(resource_id "$role"); then
            if (( result != 0 )); then docker logs "$id" >&2 || true; fi
            docker rm -f "$id" >/dev/null 2>&1 || true
        fi
    done
    if id=$(resource_id network); then
        docker network rm "$id" >/dev/null 2>&1 || true
    fi
    rm -r -- "$work" || true
    return "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

request() {
    docker exec "$supervisor" /bin/busybox wget -T 3 -qO- "$@"
}

supervisor_info() {
    request --header="Authorization: Bearer $token" http://172.30.32.2/info
}

mkdir -p "$work/data" "$work/config"
docker network create --internal --subnet 172.30.32.0/23 --gateway 172.30.32.1 "ring-smoke-${work##*/}" \
    > "$work/network.cid"
network=$(resource_id network)
# The CLI records the created ID before starting the process, including if start fails.
docker run -d --cidfile "$work/supervisor.cid" --network "$network" --ip 172.30.32.2 \
    --mount "type=bind,src=$PWD/tests/supervisor-smoke.mjs,dst=/supervisor-smoke.mjs,readonly" \
    --entrypoint /usr/local/bin/node "$supervisor_image" /supervisor-smoke.mjs
supervisor=$(resource_id supervisor)
for ((attempt=0; attempt<10; attempt++)); do
    if supervisor_info | grep -q '"supervisor":"2026.12.0"'; then break; fi
    if [[ "$(docker inspect --format '{{.State.Running}}' "$supervisor")" != true ]]; then break; fi
    sleep 1
done
if ! supervisor_info | grep -q '"supervisor":"2026.12.0"'; then
    echo "Synthetic Supervisor did not start or returned unexpected data" >&2
    exit 1
fi

common=(--pull never --cidfile "$work/candidate.cid" --platform "$platform" --add-host supervisor:172.30.32.2
    --add-host hassio:172.30.32.2 -e "SUPERVISOR_TOKEN=$token" -e "HASSIO_TOKEN=$token"
    --mount "type=bind,src=$work/data,dst=/data")
if [[ "$app" == ring-mqtt ]]; then
    printf '{"branch":"latest","mqtt_url":"mqtt://auto_username:auto_password@auto_hostname","debug":""}\n' \
        > "$work/data/options.json"
    cp "$work/data/options.json" "$work/data/config.json"
    docker run -d "${common[@]}" --network "$network" --ip 172.30.32.3 "$image"
    base=http://172.30.32.3:55123
    path=/get-state
else
    printf '{"core_api_password":"synthetic-core-password"}\n' > "$work/data/options.json"
    printf 'api:\n  listen: ":1984"\n  username: old-admin\n  password: synthetic-old-password\n' \
        > "$work/config/go2rtc.yaml"
    docker run -d "${common[@]}" --network host \
        --mount "type=bind,src=$work/config,dst=/config" "$image"
    base=http://172.30.32.1:1985
    path=/api
fi
candidate=$(resource_id candidate)

for ((attempt=0; attempt<45; attempt++)); do
    if request "$base/healthz"; then break; fi
    if [[ "$(docker inspect --format '{{.State.Running}}' "$candidate")" != true ]]; then exit 1; fi
    sleep 2
done
request "$base/healthz"
admin=(--header='X-Remote-User-Id: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
    --header='X-Remote-User-Groups: system-admin')
if denied=$(request -S "$base$path" 2>&1) || ! grep -Eq '^  HTTP/1\.[01] 403 ' <<< "$denied"; then
    echo "Unauthenticated Ingress request did not return HTTP 403: $denied" >&2
    exit 1
fi
request "${admin[@]}" "$base$path" | grep -Eq '"(connected|version)"'

if [[ "$app" == ring-mqtt ]]; then
    docker exec "$candidate" test -s /tmp/.bashio/service.info.mqtt.cache
    docker exec "$candidate" test ! -e /tmp/.bashio/addons.self.options.config.cache
    docker exec "$candidate" stat -c '%a' /tmp/.bashio | grep -Fx 700
    docker exec "$candidate" stat -c '%a' /data/rtsp-password | grep -Fx 600
    mkdir "$work/bad-mqtt"
    printf '{"mqtt_url":"mqtt://synthetic.invalid","allow_insecure_mqtt":false}\n' > "$work/bad-mqtt/options.json"
    status=0
    timeout 60s docker run --pull never --cidfile "$work/bad-mqtt.cid" --platform "$platform" --network "$network" \
        --add-host supervisor:172.30.32.2 -e "SUPERVISOR_TOKEN=$token" \
        --mount "type=bind,src=$work/bad-mqtt,dst=/data" "$image" > "$work/bad-mqtt.log" 2>&1 || status=$?
    if [[ "$status" != 1 ]]; then
        cat "$work/bad-mqtt.log" >&2
        exit 1
    fi
    grep -F 'Invalid app options or private state.' "$work/bad-mqtt.log"
    mkdir "$work/dev"
    printf '{"branch":"dev","mqtt_url":"mqtt://core-mosquitto"}\n' > "$work/dev/options.json"
    docker run -d --pull never --cidfile "$work/dev.cid" --platform "$platform" --network "$network" --ip 172.30.32.4 \
        --add-host supervisor:172.30.32.2 -e "SUPERVISOR_TOKEN=$token" \
        --mount "type=bind,src=$work/dev,dst=/data" "$image"
    dev=$(resource_id dev)
    for ((attempt=0; attempt<45; attempt++)); do
        if request http://172.30.32.4:55123/healthz; then break; fi
        if [[ "$(docker inspect --format '{{.State.Running}}' "$dev")" != true ]]; then exit 1; fi
        sleep 2
    done
    request "${admin[@]}" http://172.30.32.4:55123/get-state | grep -F '"connected":false'
    docker logs "$dev" 2>&1 | grep -F 'Starting Ring-MQTT dev (593a650) with ringstream.'
    timeout 45s docker exec -i -e RUNMODE=addon "$dev" \
        node --input-type=module - /opt/ring-mqtt-dev 172.30.32.4 < tests/ringstream-smoke.mjs
else
    curl --noproxy '*' --silent --output /dev/null --write-out '%{http_code}\n' -m 5 http://127.0.0.1:1984/api | grep -Fx 401
    curl --noproxy '*' --fail --silent --show-error -m 5 -u homeassistant:synthetic-core-password \
        http://127.0.0.1:1984/api | grep -F '"version"'
    if gateway=$(request http://172.30.32.1:1984/api 2>&1) || [[ "$gateway" != *"Connection refused"* ]]; then
        echo "Expected no Companion listener on the bridge gateway: $gateway" >&2
        exit 1
    fi
fi

status=0
timeout 25s docker run --pull never --cidfile "$work/no-token.cid" --platform "$platform" --network none \
    --mount "type=bind,src=$work/data,dst=/data,readonly" "$image" > "$work/no-token.log" 2>&1 || status=$?
if [[ "$status" != 1 ]]; then
    echo "Expected exit 1 without a Supervisor token; got $status" >&2
    cat "$work/no-token.log" >&2
    exit 1
fi
grep -Fi 'missing Supervisor token' "$work/no-token.log"
