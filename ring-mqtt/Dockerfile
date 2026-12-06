FROM docker.io/library/node:24.23.0-alpine3.25@sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54 AS node

FROM node AS source
WORKDIR /src
RUN set -eu; \
    revision=3dc47ee884a18a926f2ecbc06eec8b86fecc8ec9; \
    apk add --no-cache git=2.56.1-r0; \
    archive=/tmp/fork-source.tar; \
    git init -q /tmp/fork; \
    git -C /tmp/fork fetch --depth=1 https://github.com/micschr0/ring-mqtt.git "$revision"; \
    test "$(git -C /tmp/fork rev-parse FETCH_HEAD)" = "$revision"; \
    git -C /tmp/fork -c tar.umask=0002 archive --format=tar FETCH_HEAD > "$archive"; \
    printf '%s  %s\n' 2aaae36f9b8e22e91d89721e33a63fb16369142a1da27d7a99247dd894293d4b "$archive" | sha256sum -c -; \
    test "$(git get-tar-commit-id < "$archive")" = "$revision"; \
    tar -xf "$archive"; \
    rm -rf /tmp/fork "$archive"; \
    printf '%s\n' "$revision" > /fork-revision

FROM --platform=$BUILDPLATFORM docker.io/library/golang:1.27.4-bookworm@sha256:ce59b41415e2524ae99926fe1f37ce48ba8c194dcbd2a56a65436cdcefa2bd34 AS media
WORKDIR /build
COPY --from=source /src/scripts/build-go2rtc.sh /src/scripts/go2rtc-main.go /src/scripts/go2rtc-rtsp.patch ./
ARG TARGETARCH
RUN set -eu; \
    mkdir -p /out/licenses/toolchain; \
    GOOS=linux GOARCH="$TARGETARCH" sh ./build-go2rtc.sh /out/go2rtc; \
    printf '%s  %s\n' b0dcf4855af5a72b4dfbd9117c207b330f4cc35658576a0b5351d6e2becac546 /out/go2rtc.LICENSE | sha256sum -c -; \
    cp /out/go2rtc.LICENSE /out/licenses/LICENSE; \
    goroot=$(go env GOROOT); \
    cp "$goroot/LICENSE" "$goroot/PATENTS" /out/licenses/toolchain/; \
    go version -m /out/go2rtc > /tmp/buildinfo; \
    awk '$1 == "dep" {print $2 "@" $3}' /tmp/buildinfo > /tmp/modules; \
    cache=$(go env GOMODCACHE); \
    while IFS= read -r module; do \
        mkdir -p "/out/licenses/$module"; \
        find "$cache/$module" -maxdepth 1 -type f \
            \( -iname 'license*' -o -iname 'copying*' -o -iname 'notice*' -o -name PATENTS \) \
            -exec cp {} "/out/licenses/$module/" +; \
        test -n "$(ls -A "/out/licenses/$module")"; \
    done < /tmp/modules

FROM node AS application
WORKDIR /opt/ring-mqtt
COPY --from=source /src/package.json /src/package-lock.json ./
COPY --from=source /src/vendor/ ./vendor/
RUN node -e '\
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
    }' \
    && npm ci --omit=dev --ignore-scripts --no-audit --fund=false
COPY --from=source /src/ring-mqtt.js /src/LICENSE /fork-revision ./
COPY --from=source /src/lib/ ./lib/
COPY --from=source /src/devices/ ./devices/
COPY --from=source --chmod=755 /src/scripts/start-stream.sh /src/scripts/monitor-stream.sh ./scripts/

FROM node AS runtime
RUN apk add --no-cache bash=5.3.9-r2 ffmpeg=9.1-r0 ffmpeg-libs=9.1-r0 \
    jq=1.8.2-r0 mosquitto-clients=2.1.4-r0 \
    && encoders=$(/usr/bin/ffmpeg -hide_banner -encoders) \
    && for encoder in libx264 libopus aac; do \
        if ! printf '%s\n' "$encoders" | awk -v name="$encoder" '$2 == name { found=1 } END { exit !found }'; then \
            echo "Missing FFmpeg encoder: $encoder" >&2; exit 1; \
        fi; \
    done
COPY --from=media /out/go2rtc /usr/local/bin/go2rtc
COPY --from=media /out/licenses/ /usr/share/licenses/go2rtc/
ARG BUILD_VERSION=2026.12.4
LABEL io.hass.type="addon" \
      io.hass.name="Ring-MQTT (AMD64-Vorschau)" \
      io.hass.version="${BUILD_VERSION}" \
      org.opencontainers.image.source="https://github.com/micschr0/ring-mqtt-ha-app-test"
WORKDIR /opt/ring-mqtt
COPY --from=application /opt/ring-mqtt/ ./
COPY supervisor.mjs ./
ENTRYPOINT ["node", "supervisor.mjs"]
