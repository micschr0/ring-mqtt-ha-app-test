FROM --platform=$BUILDPLATFORM docker.io/library/golang:1.27.4-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280 AS build
ARG TARGETOS
ARG TARGETARCH
ARG TARGETVARIANT
WORKDIR /src
COPY launcher/ ./
RUN go test ./... \
    && GOOS="$TARGETOS" GOARCH="$TARGETARCH" GOARM="${TARGETVARIANT#v}" CGO_ENABLED=0 \
       go build -trimpath -o /launcher .

FROM --platform=$BUILDPLATFORM docker.io/library/golang:1.27.4-alpine@sha256:70bd7ddea8b6cbe5d6943cde279d6b67feb10cc924fb9100d1d8757c1575b280 AS go2rtc-build
ARG TARGETOS
ARG TARGETARCH
ARG TARGETVARIANT
WORKDIR /src
RUN apk add --no-cache git \
    && git init -q \
    && git fetch --depth=1 https://github.com/AlexxIT/go2rtc.git e220416fd477324be6d4e85491b1b2903a8bf4ee \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = e220416fd477324be6d4e85491b1b2903a8bf4ee
COPY upstream.patch /tmp/upstream.patch
COPY ha-signaling_test.go pkg/hass/ha-signaling_test.go
COPY ha-discovery_test.go internal/hass/ha-discovery_test.go
COPY homekit-policy_test.go internal/homekit/homekit-policy_test.go
COPY homekit-media_test.go internal/homekit/homekit-media_test.go
COPY homekit-hds_test.go pkg/homekit/homekit-hds_test.go
COPY lan-policy_test.go internal/app/lan-policy_test.go
COPY config-policy_test.go internal/api/config-policy_test.go
COPY hap-handshake_test.go pkg/hap/hap-handshake_test.go
RUN git apply --recount /tmp/upstream.patch \
    && go test -mod=readonly ./pkg/hass ./pkg/hap ./pkg/homekit ./internal/app ./internal/api ./internal/hass \
       ./internal/homekit ./internal/rtmp ./internal/webrtc ./internal/wyoming \
    && GOOS="$TARGETOS" GOARCH="$TARGETARCH" GOARM="${TARGETVARIANT#v}" CGO_ENABLED=0 \
       go build -mod=readonly -trimpath -ldflags="-s -w" -o /go2rtc .

FROM ghcr.io/alexxit/go2rtc:1.10.0@sha256:1908d097d1747e52abc5d17b337869d8bc7c3929938b7d26606550b23287752f
ARG BUILD_VERSION=2026.12.1
ARG BUILD_REVISION
RUN apk add --no-cache busybox=1.37.0-r32 ffmpeg=8.1.4-r0 ffmpeg-libs=8.1.4-r0 ffplay=8.1.4-r0 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 zlib=1.4-r0
LABEL io.hass.type="addon" \
      io.hass.name="go2rtc companion (Test)" \
      io.hass.version="${BUILD_VERSION}" \
      org.opencontainers.image.version="${BUILD_VERSION}" \
      org.opencontainers.image.source="https://github.com/micschr0/ring-mqtt-ha-app-test" \
      org.opencontainers.image.revision="${BUILD_REVISION}"
COPY --from=build /launcher /usr/local/bin/go2rtc-launcher
COPY --from=go2rtc-build /go2rtc /usr/local/bin/go2rtc
COPY --from=go2rtc-build /src/LICENSE /usr/local/share/licenses/go2rtc/LICENSE
CMD ["/usr/local/bin/go2rtc-launcher"]
