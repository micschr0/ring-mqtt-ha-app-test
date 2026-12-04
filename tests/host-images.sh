#!/usr/bin/env bash
set -euo pipefail

mode=${4:---amd64}
if [[ $# -lt 3 || $# -gt 4 || $1 != --isolated-host || ( $mode != --amd64 && $mode != --full-matrix ) ]]; then
    echo "Usage: bash tests/host-images.sh --isolated-host <trusted git archive.tar> <existing output directory> [--full-matrix]" >&2
    exit 2
fi

fail() { echo "$*" >&2; exit 1; }
full=false
tools=(git docker python3 tar curl ip ss timeout sha256sum realpath)
if [[ $mode == --full-matrix ]]; then
    full=true
    tools+=(skopeo jq)
fi
for tool in "${tools[@]}"; do
    command -v "$tool" >/dev/null || fail "Missing tool: $tool"
done
[[ $(uname -s):$(uname -m) == Linux:x86_64 ]] || fail "Use an isolated AMD64 Linux host or VM"
[[ -z ${DOCKER_HOST:-} && ${DOCKER_CONTEXT:-default} == default ]] ||
    fail "Use the default local Docker daemon (unset DOCKER_HOST and DOCKER_CONTEXT)"
export DOCKER_CONTEXT=default
unset DOCKER_DEFAULT_PLATFORM
[[ $(docker context inspect default --format '{{.Endpoints.docker.Host}}') == unix:///var/run/docker.sock ]] ||
    fail "The default context must use the local Docker socket"
daemon=$(docker info --format '{{.Name}} {{.ID}} {{.KernelVersion}} {{.OSType}}/{{.Architecture}}')
printf 'Docker daemon: %s\n' "$daemon"
[[ $daemon == *' linux/x86_64' && $daemon != *gvisor* ]] || fail "Use a native Linux Docker daemon outside gVisor"
docker network inspect bridge >/dev/null
platforms=(linux/amd64)
if [[ $full == true ]]; then
    platforms+=(linux/arm64 linux/arm/v6 linux/arm/v7)
fi
listeners=$(ss -H -lntu '( sport = :1984 or sport = :1985 or sport = :8443 or sport = :8554 or sport = :8555 )')
if [[ -n $listeners ]]; then
    fail "The test listener ports are already in use"
fi
ip -j -4 route show table all | python3 -c '
import ipaddress, json, sys
test = ipaddress.ip_network("172.30.32.0/23")
for route in json.load(sys.stdin):
    dest = route.get("dst", "default")
    if dest != "default" and test.overlaps(ipaddress.ip_network(dest, strict=False)):
        sys.exit(f"Test subnet conflicts with existing route: {dest}")
'

archive=$(realpath -e -- "$2")
revision=$(git get-tar-commit-id < "$archive") || fail "Provide an unmodified git archive of the candidate commit"
umask 077
output_parent=$(realpath -e -- "$3")
out=$(mktemp -d "$output_parent/ring-host.XXXXXXXX")
[[ $out != *,* ]] || fail "The output path cannot contain a comma"
printf 'Commit: %s\nEvidence: %s\n' "$revision" "$out"
printf '%s\n' "$revision" > "$out/revision"
sha256sum < "$archive" > "$out/source.sha256"
printf '%s\n' "$daemon" > "$out/daemon.txt"
docker buildx version > "$out/tools.txt"
if [[ $full == true ]]; then skopeo --version >> "$out/tools.txt"; fi
df -h -- "$out" "$(docker info --format '{{.DockerRootDir}}')" | tee "$out/disk.txt"
tar -tf "$archive" > "$out/source-files.txt"
excluded='(^|/)(AGENTS\.md|\.agent-work|\.git|node_modules)(/|$)'
if grep -E "$excluded" "$out/source-files.txt"; then fail "Unexpected files in source archive"; fi
mkdir "$out/source"
tar --same-permissions -xf "$archive" -C "$out/source"
cd "$out/source"
export BUILDX_CONFIG="$out/buildx"
export TMPDIR="$out"

buildkit=docker.io/moby/buildkit:v0.35.1@sha256:baf6138eb8c37644800c7c913fba051e840ebb9ba13eaf92d92ef9a1712d0b4c
scanner=docker.io/docker/buildkit-syft-scanner:1.13.0@sha256:a190379321cf51fba8c284a1834555b55e7bf58d577d574db23370461defc430
node=docker.io/library/node:22.23.5-alpine3.24@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a
id=${out##*.}
builder=ring-host-${id,,}
builder_container="buildx_buildkit_${builder}0"
builder_owner=
builder_id=
local_archive="$out/.smoke-image.tar"

owned_builder_id() {
    local details id
    details=$(docker container inspect --format '{{.Id}}{{range .Config.Env}}{{printf "\n%s" .}}{{end}}' "$builder_container") ||
        return 1
    id=${details%%$'\n'*}
    [[ $id =~ ^[0-9a-f]{64}$ ]] && grep -Fxq -- "RING_HOST_RUN=$builder_owner" <<< "$details" || return 1
    printf '%s\n' "$id"
}

cleanup() {
    local status=$? file id
    for file in "$out"/probe-*.cid; do
        [[ -s $file ]] || continue
        id=$(<"$file")
        if [[ $id =~ ^[0-9a-f]{64}$ ]]; then docker container rm -f "$id" >/dev/null 2>&1 || true; fi
    done
    if [[ -n $builder_owner && -z $builder_id ]]; then
        builder_id=$(owned_builder_id 2>/dev/null) || builder_id=
    fi
    # Buildx removes by name; remove only the verified container ID and keep its state volume.
    if [[ -n $builder_id ]]; then docker container rm -f "$builder_id" >/dev/null || true; fi
    rm -f -- "$local_archive"
    if (( status != 0 )); then echo "Incomplete run; see $out" >&2; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ $full == true ]]; then
    names=$(docker container ls --all --format '{{.Names}}') || fail "Could not check builder container names"
    volumes=$(docker volume ls --quiet) || fail "Could not check builder state volume names"
    if grep -Fxq -- "$builder_container" <<< "$names" || grep -Fxq -- "${builder_container}_state" <<< "$volumes"; then
        fail "Generated builder container or state volume already exists"
    fi
fi
for platform in "${platforms[@]}"; do
    # A real bind mount proves the daemon sees the same directory as the shell.
    actual=$(timeout 180s docker run --cidfile "$out/probe-${platform//\//-}.cid" --platform "$platform" --network none \
        --mount "type=bind,src=$out/revision,dst=/revision,readonly" \
        --entrypoint /bin/busybox "$node" cat /revision)
    [[ $actual == "$revision" ]] || fail "Runtime or bind mount failed for $platform"
    printf '%s OK\n' "$platform" | tee -a "$out/platform-probes.txt"
done
if [[ $full == true ]]; then
    builder_owner=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
    docker buildx create --name "$builder" --driver docker-container \
        --driver-opt "image=$buildkit,restart-policy=no,env.RING_HOST_RUN=$builder_owner" >/dev/null
    timeout 180s docker buildx inspect "$builder" --bootstrap >> "$out/tools.txt"
    builder_id=$(owned_builder_id) || fail "Could not verify ownership of the BuildKit container"
fi

import_oci() {
    local platform=$1 bundle=$2 os cpu variant config_path config_sha
    python3 tests/verify-oci.py "$bundle/image.oci.tar" "$platform" "$bundle" > "$bundle/manifest.json"
    IFS=/ read -r os cpu variant <<< "$platform"
    local selectors=(--override-os "$os" --override-arch "$cpu")
    if [[ -n $variant ]]; then selectors+=(--override-variant "$variant"); fi
    skopeo "${selectors[@]}" copy "oci-archive:$bundle/image.oci.tar" "docker-archive:$local_archive"
    config_path=$(tar -xOf "$local_archive" manifest.json | jq -er '
        if length == 1 and (.[0].RepoTags == [] or .[0].RepoTags == null)
        then .[0].Config else error("Expected one untagged image") end')
    config_sha=$(tar -xOf "$local_archive" "$config_path" | sha256sum | cut -d' ' -f1)
    jq -e --arg digest "sha256:$config_sha" '.config == $digest' "$bundle/manifest.json"
    docker load --input "$local_archive" | tee "$bundle/docker-load.log"
    rm -- "$local_archive"
}

build_and_test() {
    local app=$1 arch=$2 platform=$3 bundle=$4
    local version image
    version=$(sed -n 's/^version: "\([^"]*\)"$/\1/p' "$app/config.yaml")
    [[ $version =~ ^[0-9]{4}\.([1-9]|1[0-2])\.[1-9][0-9]*$ ]]
    local build_args=(--progress plain --platform "$platform"
        --build-arg "BUILD_VERSION=$version" --build-arg "BUILD_REVISION=$revision"
        --label "io.hass.arch=$arch")
    if [[ $full == true ]]; then
        # The OCI name is archive metadata for attestation subjects; it is never imported as a tag.
        timeout 60m docker buildx build --builder "$builder" "${build_args[@]}" \
            --provenance=mode=min --sbom="generator=$scanner" \
            --output "type=oci,dest=$bundle/image.oci.tar,name=ring-host/$app:$version-$arch,compression=gzip,force-compression=true" \
            "$app"
        import_oci "$platform" "$bundle"
        image=$(sed -n 's/^Loaded image ID: //p' "$bundle/docker-load.log")
    else
        # The Docker driver's exporter reports the local store's ID (config or manifest digest).
        timeout 60m docker buildx build --builder default "${build_args[@]}" \
            --output type=image --provenance=false --metadata-file "$bundle/build.json" "$app"
        image=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["containerimage.digest"])' "$bundle/build.json")
    fi
    [[ $image =~ ^sha256:[0-9a-f]{64}$ ]] || fail "Build or import did not report one full image ID"
    docker image inspect "$image" > "$bundle/image-inspect.json" || fail "Could not inspect image ID $image"
    python3 - "$bundle" "$image" "$arch" "$revision" "$full" <<'PY'
import json
from pathlib import Path
import sys

bundle, image_id, arch, revision, full = sys.argv[1:]
bundle = Path(bundle)
[image] = json.loads((bundle / "image-inspect.json").read_text())
labels = image["Config"]["Labels"]
if (
    image["Id"] != image_id
    or labels.get("io.hass.arch") != arch
    or labels.get("org.opencontainers.image.revision") != revision
):
    sys.exit("Unexpected image ID, architecture or revision")
if full == "true":
    manifest = json.loads((bundle / "manifest.json").read_text())
    if image["RootFS"]["Layers"] != manifest["diff_ids"]:
        sys.exit("Loaded image layer DiffIDs do not match the verified OCI archive")
PY
    docker run --rm --pull never --platform "$platform" --network none --entrypoint /bin/cat \
        "$image" /lib/apk/db/installed > "$bundle/apk-installed.txt"
    [[ -s $bundle/apk-installed.txt ]]
    if [[ $app == ring-mqtt ]]; then
        docker run --rm --pull never --platform "$platform" --network none --entrypoint /usr/local/bin/node \
            "$image" --version | grep -Fx v22.23.5
        docker run --rm --pull never --platform "$platform" --network none --entrypoint /usr/bin/ffmpeg \
            "$image" -hide_banner -encoders > "$bundle/encoders.txt"
        grep -q libx264 "$bundle/encoders.txt"
        grep -q libopus "$bundle/encoders.txt"
        docker run --rm --pull never --platform "$platform" --network none --entrypoint /bin/busybox \
            "$image" sha256sum /opt/ring-mqtt-dev/ringstream/ringstream > "$bundle/ringstream.sha256"
    fi
    bash tests/image-smoke.sh "$app" "$platform" "$image"
}

for entry in \
    'ring-mqtt amd64 linux/amd64' 'ring-mqtt aarch64 linux/arm64' \
    'ring-mqtt armhf linux/arm/v6' 'ring-mqtt armv7 linux/arm/v7' \
    'go2rtc-hevc-fix amd64 linux/amd64' 'go2rtc-hevc-fix aarch64 linux/arm64' \
    'go2rtc-hevc-fix armv7 linux/arm/v7'; do
    read -r app arch platform <<< "$entry"
    if [[ $full != true && $arch != amd64 ]]; then continue; fi
    bundle="$out/$app-$arch"
    mkdir "$bundle"
    printf 'Checking %s on %s\n' "$app" "$platform"
    build_and_test "$app" "$arch" "$platform" "$bundle" > "$bundle/run.log" 2>&1
    (
        cd "$bundle"
        shopt -s nullglob
        sha256sum -- ./*.json ./*.txt ./*.tar ./*.log ./*.sha256 > SHA256SUMS
        sha256sum -c SHA256SUMS
    )
    printf '%s %s OK\n' "$app" "$platform" | tee -a "$out/results.txt"
done
if [[ $full == true ]]; then
    printf 'Seven platform builds, OCI checks and smokes passed: %s\n' "$out"
else
    printf 'Both AMD64 builds and smokes passed: %s\n' "$out"
fi
