FROM docker.io/library/node:24.23.0-alpine3.25@sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54

WORKDIR /opt/ring-mqtt
RUN --mount=type=bind,from=docker.io/library/golang:1.27.4-bookworm@sha256:ce59b41415e2524ae99926fe1f37ce48ba8c194dcbd2a56a65436cdcefa2bd34,source=/usr/local/go,target=/usr/local/go \
    set -eu; \
    revision=f37a6b0a9e6d53f8119722ea1360bc9e8be10162; \
    apk add --no-cache --virtual .build-deps git=2.56.1-r0; \
    build=$(mktemp -d); \
    archive="$build/fork-source.tar"; \
    git init -q "$build/fork"; \
    git -C "$build/fork" fetch --depth=1 https://github.com/micschr0/ring-mqtt.git "$revision"; \
    test "$(git -C "$build/fork" rev-parse FETCH_HEAD)" = "$revision"; \
    git -C "$build/fork" -c tar.umask=0002 archive --format=tar FETCH_HEAD > "$archive"; \
    printf '%s  %s\n' 574333cec9e70e6fdc288843ef6a2e6f5e5def9726b9d6d8775fc6d11bb8d024 "$archive" | sha256sum -c -; \
    test "$(git get-tar-commit-id < "$archive")" = "$revision"; \
    src="$build/src"; \
    mkdir "$src"; \
    tar -xf "$archive" -C "$src"; \
    printf '%s\n' "$revision" > fork-revision; \
    export PATH="/usr/local/go/bin:$PATH" GOPATH="$build/go" GOCACHE="$build/go-cache" npm_config_cache="$build/npm-cache"; \
    licenses=/usr/share/licenses/go2rtc; \
    mkdir -p "$licenses/toolchain"; \
    sh "$src/scripts/build-go2rtc.sh" "$build/go2rtc"; \
    go2rtc_version=$("$build/go2rtc" -version); \
    printf '%s\n' "$go2rtc_version" | grep -Fx 'Ring-MQTT RTSP publisher: loopback only'; \
    printf '%s  %s\n' b0dcf4855af5a72b4dfbd9117c207b330f4cc35658576a0b5351d6e2becac546 "$build/go2rtc.LICENSE" | sha256sum -c -; \
    mv "$build/go2rtc" /usr/local/bin/go2rtc; \
    mv "$build/go2rtc.LICENSE" "$licenses/LICENSE"; \
    goroot=$(go env GOROOT); \
    cp "$goroot/LICENSE" "$goroot/PATENTS" "$licenses/toolchain/"; \
    go version -m /usr/local/bin/go2rtc > "$build/buildinfo"; \
    awk '$1 == "dep" {print $2 "@" $3}' "$build/buildinfo" > "$build/modules"; \
    cache=$(go env GOMODCACHE); \
    while IFS= read -r module; do \
        mkdir -p "$licenses/$module"; \
        find "$cache/$module" -maxdepth 1 -type f \
            \( -iname 'license*' -o -iname 'copying*' -o -iname 'notice*' -o -name PATENTS \) \
            -exec cp {} "$licenses/$module/" +; \
        test -n "$(ls -A "$licenses/$module")"; \
    done < "$build/modules"; \
    cp -R "$src/package.json" "$src/package-lock.json" "$src/vendor" ./; \
    node -e '\
    for (const [path, pkg] of Object.entries(require("./package-lock.json").packages)) { \
        if (pkg.dev) continue; \
        if (/^\d+\.\d+\.\d+-/.test(pkg.version ?? "")) { \
            console.error(`Prerelease in the fork lockfile: ${path}@${pkg.version}`); \
            process.exitCode = 1; \
        } \
        if (path.endsWith("/ffmpeg-for-homebridge")) { \
            console.error("The fork must use system FFmpeg for video."); \
            process.exitCode = 1; \
        } \
    }'; \
    npm ci --omit=dev --ignore-scripts --no-audit --fund=false; \
    cp -R "$src/ring-mqtt.js" "$src/LICENSE" "$src/lib" "$src/devices" ./; \
    mkdir scripts; \
    install -m 755 "$src/scripts/start-stream.sh" "$src/scripts/monitor-stream.sh" scripts/; \
    rm -rf "$build"; \
    apk del .build-deps

RUN apk add --no-cache bash=5.3.9-r2 ffmpeg=9.1-r0 ffmpeg-libs=9.1-r0 \
    jq=1.8.2-r0 mosquitto-clients=2.1.4-r0 \
    && encoders=$(/usr/bin/ffmpeg -hide_banner -encoders) \
    && for encoder in libx264 libopus aac; do \
        if ! printf '%s\n' "$encoders" | awk -v name="$encoder" '$2 == name { found=1 } END { exit !found }'; then \
            echo "Missing FFmpeg encoder: $encoder" >&2; exit 1; \
        fi; \
    done
ARG BUILD_VERSION=2026.12.7
LABEL io.hass.type="addon" \
      io.hass.name="Ring-MQTT (AMD64-Vorschau)" \
      io.hass.version="${BUILD_VERSION}" \
      org.opencontainers.image.source="https://github.com/micschr0/ring-mqtt-ha-app-test"
COPY supervisor.mjs ./
ENTRYPOINT ["node", "supervisor.mjs"]
