# syntax=docker/dockerfile:1
FROM docker.io/library/node:24.23.0-alpine3.25@sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54

WORKDIR /opt/ring-mqtt
RUN --mount=type=bind,from=docker.io/library/golang:1.27.5-bookworm@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e,source=/usr/local/go,target=/usr/local/go \
    set -eu; \
    revision=960b199afd02e36aa1d8c4badbde92807a92fe54; \
    archive_sha256=424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14; \
    apk add --no-cache --virtual .build-deps git=2.56.1-r0; \
    build=$(mktemp -d); \
    archive="$build/fork-source.tar"; \
    git init -q "$build/fork"; \
    git -C "$build/fork" fetch --depth=1 https://github.com/micschr0/ring-mqtt.git "$revision"; \
    test "$(git -C "$build/fork" rev-parse FETCH_HEAD)" = "$revision"; \
    git -C "$build/fork" -c tar.umask=0002 archive --format=tar FETCH_HEAD > "$archive"; \
    actual_sha256=$(sha256sum "$archive"); \
    actual_sha256=${actual_sha256%% *}; \
    test "$actual_sha256" = "$archive_sha256" || { echo "Fork source TAR SHA-256 mismatch: $actual_sha256" >&2; exit 1; }; \
    test "$(git get-tar-commit-id < "$archive")" = "$revision"; \
    src="$build/src"; \
    mkdir "$src"; \
    tar -xf "$archive" -C "$src"; \
    printf '%s\n' "$revision" > fork-revision; \
    printf '%s\n' "$actual_sha256" > fork-source-sha256; \
    export PATH="/usr/local/go/bin:$PATH" GOTOOLCHAIN=local GOPATH="$build/go" GOCACHE="$build/go-cache" npm_config_cache="$build/npm-cache"; \
    mkdir ringstream; \
    CGO_ENABLED=0 go -C "$src/ringstream" build -mod=readonly -trimpath -ldflags '-s -w' \
        -o /opt/ring-mqtt/ringstream/ringstream .; \
    licenses=/usr/share/licenses/ringstream; \
    mkdir -p "$licenses/toolchain"; \
    goroot=$(go env GOROOT); \
    cp "$goroot/LICENSE" "$goroot/PATENTS" "$licenses/toolchain/"; \
    go version -m /opt/ring-mqtt/ringstream/ringstream > "$build/buildinfo"; \
    awk '$1 == "dep" {print $2 "@" $3}' "$build/buildinfo" > "$build/modules"; \
    test -s "$build/modules"; \
    cache=$(go env GOMODCACHE); \
    while IFS= read -r module; do \
        mkdir -p "$licenses/$module"; \
        find "$cache/$module" -maxdepth 1 -type f \
            \( -iname 'license*' -o -iname 'copying*' -o -iname 'notice*' -o -name PATENTS \) \
            -exec cp {} "$licenses/$module/" +; \
        test -n "$(ls -A "$licenses/$module")"; \
    done < "$build/modules"; \
    cp "$src/package.json" "$src/package-lock.json" ./; \
    node -e '\
    for (const [path, pkg] of Object.entries(require("./package-lock.json").packages)) { \
        if (pkg.dev) continue; \
        if (/^\d+\.\d+\.\d+-/.test(pkg.version ?? "")) { \
            console.error("Prerelease in the fork lockfile: " + path + "@" + pkg.version); \
            process.exitCode = 1; \
        } \
        if (path.endsWith("/ffmpeg-for-homebridge")) { \
            console.error("The fork must use system FFmpeg for video."); \
            process.exitCode = 1; \
        } \
    }'; \
    npm ci --omit=dev --ignore-scripts --no-audit --fund=false; \
    cp -R "$src/ring-mqtt.js" "$src/LICENSE" "$src/lib" "$src/devices" ./; \
    rm -rf "$build"; \
    apk del .build-deps

RUN set -eu; \
    apk add --no-cache ffmpeg=9.1-r0 ffmpeg-libs=9.1-r0; \
    encoders=$(mktemp); \
    /usr/bin/ffmpeg -hide_banner -encoders > "$encoders"; \
    for encoder in libx264 libopus aac; do \
        if ! awk -v name="$encoder" '$2 == name { found=1 } END { exit !found }' "$encoders"; then \
            echo "Missing FFmpeg encoder: $encoder" >&2; exit 1; \
        fi; \
    done; \
    rm "$encoders"
ARG BUILD_VERSION=2026.12.8
ARG BUILD_REVISION=unknown
LABEL io.hass.type="app" \
      io.hass.name="Ring-MQTT" \
      io.hass.description="Connect Ring devices to Home Assistant over MQTT." \
      io.hass.version="${BUILD_VERSION}" \
      io.hass.arch="amd64" \
      org.opencontainers.image.title="Ring-MQTT" \
      org.opencontainers.image.description="Connect Ring devices to Home Assistant over MQTT." \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/micschr0/ring-mqtt-ha-app-test" \
      org.opencontainers.image.revision="${BUILD_REVISION}"
COPY supervisor.mjs web-hardening.mjs ./
ENTRYPOINT ["node", "supervisor.mjs"]
