#!/usr/bin/env bash
# Synthetic proof for the guest readiness probe in
# .github/workflows/verify-supervisor-lab.yml: Core answers the state API over
# the Supervisor Unix socket, and both the status and the state must be right.
set -euo pipefail

workflow=$(cd "$(dirname "$0")/.." && pwd)/.github/workflows/verify-supervisor-lab.yml
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

extract() {
    awk -v begin="# $1" -v end="# $2" '
        $0 ~ "^ *" begin "$" { inside = 1; match($0, /^ */); indent = RLENGTH; next }
        $0 ~ "^ *" end "$" { inside = 0; next }
        inside { print substr($0, indent + 1) }
    ' "$workflow"
}

extract guest-script-begin guest-script-end > "$work/guest.sh"
extract readiness-probe-begin readiness-probe-end > "$work/readiness.sh"
bash -n "$work/guest.sh"
bash -n "$work/readiness.sh"
grep -qx 'core_api_ready() {' "$work/readiness.sh"

mkdir "$work/bin"
cat > "$work/bin/docker" <<'SH'
#!/bin/sh
state=${FAKE_HOMEASSISTANT_RUNNING:-true}
image=${FAKE_HOMEASSISTANT_IMAGE:-ghcr.io/home-assistant/qemux86-64-homeassistant:2026.12.3}
case $1 in
    inspect) printf '%s %s\n' "$state" "$image" ;;
    exec) shift 3; exec "$@" ;;
    *) exit 2 ;;
esac
SH
cat > "$work/bin/ha" <<'SH'
#!/bin/sh
haos=${FAKE_HAOS_VERSION:-18.4}
supervisor=${FAKE_SUPERVISOR_VERSION:-2026.12.4}
arch=${FAKE_SUPERVISOR_ARCH:-amd64}
healthy=${FAKE_SUPERVISOR_HEALTHY:-true}
supported=${FAKE_SUPERVISOR_SUPPORTED:-true}
core=${FAKE_CORE_VERSION:-2026.12.3}
machine=${FAKE_CORE_MACHINE:-qemux86-64}
case "$1 $2" in
    "os info") printf '{"result":"ok","data":{"version":"%s"}}\n' "$haos" ;;
    "supervisor info") printf '{"result":"ok","data":{"version":"%s","arch":"%s","healthy":%s,"supported":%s}}\n' "$supervisor" "$arch" "$healthy" "$supported" ;;
    "core info") printf '{"result":"ok","data":{"version":"%s","machine":"%s"}}\n' "$core" "$machine" ;;
    *) exit 3 ;;
esac
SH
cat > "$work/bin/date" <<'SH'
#!/bin/sh
n=$(cat "$CLOCK_FILE")
echo "$n"
echo $((n + 200)) > "$CLOCK_FILE"
SH
printf '#!/bin/sh\nexit 0\n' > "$work/bin/sleep"
cat > "$work/bin/df" <<'SH'
#!/bin/sh
printf 'Filesystem 1K-blocks Used Available Use%% Mounted on\n/dev/vda8 30000000 2000000 28000000 7%% /mnt/data\n'
SH
chmod +x "$work/bin"/*
export PATH="$work/bin:$PATH"

serve() { # socket status body
    python3 - "$1" "$2" "$3" <<'PY' &
import socket
import sys

path, status, body = sys.argv[1], int(sys.argv[2]), sys.argv[3].encode()
with socket.socket(socket.AF_UNIX) as server:
    server.bind(path)
    server.listen(1)
    connection, _ = server.accept()
    with connection:
        request = b""
        while b"\r\n\r\n" not in request:
            chunk = connection.recv(4096)
            if not chunk:
                break
            request += chunk
        if not request.startswith(b"GET /api/core/state "):
            sys.exit(f"unexpected request: {request!r}")
        connection.sendall(
            b"HTTP/1.1 %d Synthetic\r\nContent-Type: application/json\r\n"
            b"Content-Length: %d\r\nConnection: close\r\n\r\n%s" % (status, len(body), body)
        )
PY
    serve_pid=$!
    for _ in $(seq 100); do
        if [ -S "$1" ]; then return 0; fi
        sleep 0.05
    done
    echo "fake socket $1 did not appear" >&2
    return 1
}

readiness() { # socket
    SUPERVISOR_CORE_API_SOCKET=$1 bash -c '. "$1"; core_api_ready' _ "$work/readiness.sh"
}

expect_ready() { # name socket answer status body
    local log="$work/$1.log"
    serve "$2" "$3" "$4"
    local pid=$serve_pid
    if ! readiness "$2" > "$log" 2>&1; then
        echo "FAIL $1: probe rejected a ready Core" >&2
        cat "$log" >&2
        exit 1
    fi
    grep -qx "core API: /api/core/state RUNNING" "$log"
    if ! wait "$pid"; then
        echo "FAIL $1: fake Core did not serve the probe request" >&2
        exit 1
    fi
    echo "PASS $1"
}

expect_not_ready() { # name socket
    local log="$work/$1.log"
    if readiness "$2" > "$log" 2>&1; then
        echo "FAIL $1: probe accepted a Core that is not ready" >&2
        cat "$log" >&2
        exit 1
    fi
    if grep -Eqi 'authorization|bearer|password|secret|token' "$log"; then
        echo "FAIL $1: log contains credential material" >&2
        cat "$log" >&2
        exit 1
    fi
    echo "PASS $1"
}

expect_answer() { # name status body
    serve "$work/$1.sock" "$2" "$3"
    local pid=$serve_pid
    expect_not_ready "$1" "$work/$1.sock"
    if ! wait "$pid"; then
        echo "FAIL $1: fake Core did not serve the probe request" >&2
        exit 1
    fi
}

expect_rejected() { # name env assignment...
    local name=$1
    shift
    local sock="$work/$name.sock"
    local log="$work/$name.log"
    serve "$sock" 200 '{"state": "RUNNING"}'
    local pid=$serve_pid
    echo 1000 > "$work/clock"
    if env PATH="$work/bin:$PATH" CLOCK_FILE="$work/clock" SUPERVISOR_CORE_API_SOCKET="$sock" "$@" \
        bash -eu "$work/guest.sh" > "$log" 2>&1; then
        echo "FAIL $name: guest script accepted mismatched readiness metadata" >&2
        kill "$pid" 2>/dev/null || true
        cat "$log" >&2
        exit 1
    fi
    if ! grep -q 'Readiness timeout. Last observed: ' "$log"; then
        echo "FAIL $name: guest script did not time out on mismatched readiness metadata" >&2
        kill "$pid" 2>/dev/null || true
        cat "$log" >&2
        exit 1
    fi
    if ! wait "$pid"; then
        echo "FAIL $name: fake Core did not serve the timeout diagnostic probe" >&2
        exit 1
    fi
    echo "PASS $name"
}

expect_ready '200-running' "$work/200-running.sock" 200 '{"state": "RUNNING"}'
expect_answer '200-starting' 200 '{"state": "STARTING"}'
expect_answer '401-unauthorized' 401 '{"message": "Unauthorized"}'
expect_answer '404-not-found' 404 '{"message": "Not Found"}'
expect_answer '200-invalid-json' 200 '<html>not json</html>'
expect_not_ready 'unreachable' "$work/absent.sock"

if env -u SUPERVISOR_CORE_API_SOCKET bash -c '. "$1"; core_api_ready' _ "$work/readiness.sh" \
    > "$work/no-env.log" 2>&1; then
    echo 'FAIL no-env: probe accepted a container without the socket variable' >&2
    exit 1
fi
grep -q 'SUPERVISOR_CORE_API_SOCKET is missing' "$work/no-env.log"
echo 'PASS no-env'

echo 1000 > "$work/clock"
if PATH="$work/bin:$PATH" CLOCK_FILE="$work/clock" SUPERVISOR_CORE_API_SOCKET="$work/absent.sock" \
    bash -eu "$work/guest.sh" > "$work/timeout.log" 2>&1; then
    echo 'FAIL timeout: guest script claimed readiness without a ready Core' >&2
    cat "$work/timeout.log" >&2
    exit 1
fi
grep -q 'Readiness timeout. Last observed: ' "$work/timeout.log"
grep -Fq '"haos":"18.4"' "$work/timeout.log"
grep -Fq '"version":"2026.12.4"' "$work/timeout.log"
grep -Fq '"version":"2026.12.3"' "$work/timeout.log"
if grep -Eq '"version":"2026\.12\.(0|1)"' "$work/timeout.log"; then
    echo 'FAIL timeout: log still reports stale Supervisor or Core pins' >&2
    cat "$work/timeout.log" >&2
    exit 1
fi
if grep -Eqi 'authorization|bearer|password|secret|token' "$work/timeout.log"; then
    echo 'FAIL timeout: log contains credential material' >&2
    cat "$work/timeout.log" >&2
    exit 1
fi
echo 'PASS timeout'

expect_rejected 'old-supervisor' FAKE_SUPERVISOR_VERSION=2026.12.0
expect_rejected 'old-core' FAKE_CORE_VERSION=2026.12.1
expect_rejected 'old-homeassistant-image' \
    FAKE_HOMEASSISTANT_IMAGE=ghcr.io/home-assistant/qemux86-64-homeassistant:2026.12.1
expect_rejected 'wrong-haos' FAKE_HAOS_VERSION=18.3
expect_rejected 'wrong-arch' FAKE_SUPERVISOR_ARCH=arm64
expect_rejected 'unhealthy-supervisor' FAKE_SUPERVISOR_HEALTHY=false
expect_rejected 'unsupported-supervisor' FAKE_SUPERVISOR_SUPPORTED=false
expect_rejected 'stopped-container' FAKE_HOMEASSISTANT_RUNNING=false

echo 1000 > "$work/clock"
serve "$work/boot.sock" 200 '{"state": "RUNNING"}'
boot=$serve_pid
PATH="$work/bin:$PATH" CLOCK_FILE="$work/clock" SUPERVISOR_CORE_API_SOCKET="$work/boot.sock" \
    bash -eu "$work/guest.sh" > "$work/boot.log" 2>&1
if ! wait "$boot"; then
    echo 'FAIL boot-evidence: fake Core did not serve the probe request' >&2
    exit 1
fi
grep -Fq '"haos":"18.4"' "$work/boot.log"
grep -Fq '"supervisor":{"version":"2026.12.4","arch":"amd64","healthy":true,"supported":true}' "$work/boot.log"
grep -Fq '"core":{"version":"2026.12.3","machine":"qemux86-64"}' "$work/boot.log"
grep -qx 'core API: /api/core/state RUNNING' "$work/boot.log"
grep -q 'Mounted on' "$work/boot.log"
echo 'PASS boot-evidence'
