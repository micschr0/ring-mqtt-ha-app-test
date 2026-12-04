# Ring-MQTT v5.9.3 provides the application sources and S6 compatibility files.
FROM docker.io/tsightler/ring-mqtt:5.9.3@sha256:4a4e0db460d7023aa5851ff25491401fd23b2fd153b7269af481f0953cd6f00a AS upstream
FROM docker.io/library/node:22.23.5-alpine3.24@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a AS node-runtime
FROM --platform=$BUILDPLATFORM docker.io/library/node:22.23.5-alpine3.24@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a AS node-build

FROM --platform=$BUILDPLATFORM docker.io/tsightler/ring-mqtt:5.9.3@sha256:4a4e0db460d7023aa5851ff25491401fd23b2fd153b7269af481f0953cd6f00a AS source
FROM node-build AS prepare
WORKDIR /app/ring-mqtt
COPY --from=source /app/ring-mqtt/lib/ ./lib/
COPY --from=source /app/ring-mqtt/devices/ ./devices/
COPY --from=source /app/ring-mqtt/scripts/ ./scripts/
COPY --from=source /app/ring-mqtt/ring-mqtt.js /app/ring-mqtt/LICENSE ./
COPY upstream.patch /tmp/upstream.patch
COPY overlay/package.json overlay/package-lock.json ./
COPY overlay/ffmpeg-path/ ./ffmpeg-path/
COPY overlay/lib/ ./lib/
RUN apk add --no-cache git \
    && git apply --recount /tmp/upstream.patch \
    && npm ci --omit=dev --ignore-scripts --no-audit --fund=false

FROM node-build AS dev-source
WORKDIR /src
RUN apk add --no-cache git \
    && git init -q \
    && git fetch --depth=1 https://github.com/tsightler/ring-mqtt.git 593a65025f6e30a1a5762e6f904c6305a1a422fb \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = 593a65025f6e30a1a5762e6f904c6305a1a422fb
COPY dev/upstream.patch /tmp/dev.patch
RUN git apply --check /tmp/dev.patch && git apply /tmp/dev.patch

FROM --platform=$BUILDPLATFORM docker.io/library/golang:1.27.4-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280 AS ringstream
ARG TARGETOS
ARG TARGETARCH
ARG TARGETVARIANT
WORKDIR /src
COPY --from=dev-source /src/ringstream/ ./
# Keep the module build independent of its parent checkout's .git metadata.
RUN apk add --no-cache ffmpeg=8.1.4-r0 ffmpeg-libs=8.1.4-r0 \
    && go test -mod=readonly ./... \
    && GOOS="$TARGETOS" GOARCH="$TARGETARCH" GOARM="${TARGETVARIANT#v}" CGO_ENABLED=0 \
       go build -mod=readonly -buildvcs=false -trimpath -ldflags="-s -w" -o /ringstream .

FROM --platform=$BUILDPLATFORM docker.io/library/golang:1.27.4-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280 AS stable-go2rtc
ARG TARGETOS
ARG TARGETARCH
ARG TARGETVARIANT
WORKDIR /src
RUN apk add --no-cache git \
    && git init -q \
    && git fetch --depth=1 https://github.com/AlexxIT/go2rtc.git e220416fd477324be6d4e85491b1b2903a8bf4ee \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = e220416fd477324be6d4e85491b1b2903a8bf4ee
COPY stable-go2rtc.patch /tmp/stable-go2rtc.patch
COPY stable-rtsp_test.go pkg/rtsp/stable-rtsp_test.go
RUN git apply /tmp/stable-go2rtc.patch \
    && go test -mod=readonly ./pkg/rtsp \
    && GOOS="$TARGETOS" GOARCH="$TARGETARCH" GOARM="${TARGETVARIANT#v}" CGO_ENABLED=0 \
       go build -mod=readonly -trimpath -ldflags="-s -w" -o /go2rtc .

FROM dev-source AS dev-prepare
RUN mkdir -p /app/ring-mqtt/ringstream \
    && cp -a lib devices scripts ring-mqtt.js LICENSE /app/ring-mqtt/
WORKDIR /app/ring-mqtt
COPY dev/package.json dev/package-lock.json ./
COPY overlay/ffmpeg-path/ ./ffmpeg-path/
COPY overlay/lib/ ./lib/
RUN sed -i 's|@tsightler/ring-client-api/rest-client|./ring-client/rest-client.js|' lib/web-service.js \
    && npm ci --omit=dev --ignore-scripts --no-audit --fund=false
RUN --mount=type=bind,source=dev/login-log.test.mjs,target=/app/ring-mqtt/login-log.test.mjs \
    node --test login-log.test.mjs

FROM node-runtime AS runtime-base
RUN apk add --no-cache bash curl jq tzdata xz mosquitto-clients=2.1.2-r1 \
    busybox=1.37.0-r32 ffmpeg=8.1.4-r0 ffmpeg-libs=8.1.4-r0 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 zlib=1.4-r0

FROM runtime-base AS runtime
ARG BUILD_VERSION=2026.12.1
ARG BUILD_REVISION
ENV S6_BEHAVIOUR_IF_STAGE2_FAILS=2 \
    S6_CMD_WAIT_FOR_SERVICES=1 \
    S6_CMD_WAIT_FOR_SERVICES_MAXTIME=0 \
    S6_SERVICES_GRACETIME=10000
LABEL io.hass.type="addon" \
      io.hass.name="Ring-MQTT with Video Streaming (Test)" \
      io.hass.version="${BUILD_VERSION}" \
      org.opencontainers.image.title="Ring-MQTT with Video Streaming (Test)" \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.source="https://github.com/micschr0/ring-mqtt-ha-app-test" \
      org.opencontainers.image.revision="${BUILD_REVISION}"

COPY --from=upstream /init /init
COPY --from=upstream /package/ /package/
COPY --from=upstream /command/ /command/
COPY --from=upstream /etc/s6-overlay/s6-rc.d/ /etc/s6-overlay/s6-rc.d/
COPY --from=upstream /usr/lib/bashio/ /usr/lib/bashio/
COPY --link --from=prepare /app/ring-mqtt/ /opt/ring-mqtt/
COPY --link --from=dev-prepare /app/ring-mqtt/ /opt/ring-mqtt-dev/
COPY --link --from=ringstream /ringstream /opt/ring-mqtt-dev/ringstream/ringstream
COPY --link --from=stable-go2rtc /go2rtc /usr/local/bin/go2rtc
COPY --link --from=stable-go2rtc /src/LICENSE /usr/share/licenses/go2rtc/LICENSE
COPY --link --chmod=755 overlay/cont-init /etc/cont-init.d/ring-mqtt.sh
COPY --link --chmod=755 overlay/service /etc/services.d/ring-mqtt/run
COPY --chmod=755 overlay/finish /etc/services.d/ring-mqtt/finish
EXPOSE 55123/tcp 8554/tcp
ENV PATH="/usr/lib/bashio:/command:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENTRYPOINT ["/init"]
CMD []
