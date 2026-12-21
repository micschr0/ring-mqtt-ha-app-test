#!/usr/bin/env python3
"""Offline policy checks for standard CI, workflows, Dockerfile and size budget."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def require(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def check_workflows() -> None:
    ci = read(".github/workflows/ci.yml")
    require("pull_request_target" not in ci, "ci.yml must not use pull_request_target")
    require("secrets." not in ci, "ci.yml must not reference secrets")
    require("contents: read" in ci, "ci.yml must declare contents: read")
    require("permissions:\n  contents: read" in ci, "ci.yml permissions must be contents: read")
    require("cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in ci, "CI must cancel only pull_request runs")
    require("concurrency:" in ci and "group:" in ci, "CI must define concurrency")
    require("cache: npm" in ci, "setup-node must enable npm caching")
    require("cache-dependency-path:" in ci and "renovate.json" in ci, "npm cache key must include renovate.json")
    require("npm_config_cache: ${{ github.workspace }}/.npm-cache" in ci, "CI must direct npm cache to the restored cache")
    require("package-manager-cache: false" not in ci, "CI must not disable package-manager caching")
    require("npx --yes --package renovate@45.44.5 -- renovate-config-validator --strict" in ci, "CI must validate renovate.json with the pinned official validator")
    for command in (
        "python3 test/check-renovate.py",
        "python3 test/check-ci.py",
        "python3 test/check-docs.py",
        "python3 test/verify-pins.py",
        "python3 test/test_verify_oci.py -v",
        "python3 test/test_verify_pins.py -v",
        "python3 test/test_collect_licenses.py -v",
        "python3 test/test_check_image_size.py -v",
    ):
        require(command in ci, f"CI is missing check: {command}")
    require("python3 -m pip install --disable-pip-version-check --no-deps" in ci, "CI must retain pinned schema install")

    amd64 = read(".github/workflows/verify-amd64.yml")
    require("pull_request_target" not in amd64 and "secrets." not in amd64, "verify-amd64 must not use privileged triggers or secrets")
    require("permissions:\n  contents: read" in amd64, "verify-amd64 permissions must be contents: read")
    require('python3 test/check-image-size.py "$image"' in amd64, "verify-amd64 must enforce the image size budget")
    require("Image size=%s bytes" in amd64, "verify-amd64 summary must report image size")
    for marker in (
        "revision_pattern=",
        "checksum_pattern=",
        "archive_sha256=",
        "/opt/ring-mqtt/ringstream/ringstream",
        "ARG BUILD_VERSION=",
        "docker buildx build --platform linux/amd64",
    ):
        require(marker in amd64, f"verify-amd64 lost existing build assertion: {marker}")

    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        require("pull_request_target" not in text, f"{path.name} must not use pull_request_target")
        require("secrets." not in text, f"{path.name} must not reference secrets")
        require("permissions: write" not in text and "write-all" not in text, f"{path.name} must remain read-only/unprivileged")
        if path.name in ("ci.yml", "verify-amd64.yml"):
            require("contents: read" in text, f"{path.name} must restrict contents to read")

    release = read(".github/workflows/release-evidence.yml")
    require("permissions:\n  contents: read" in release, "release-evidence must restrict contents to read")
    require(
        "--repo-root \"$GITHUB_WORKSPACE\"" in release,
        "release-evidence must pass the checked-out repository root to the license collector",
    )
    require(
        "! -path './SHA256SUMS'" in release and "! -name SHA256SUMS" not in release,
        "release-evidence outer SHA256SUMS must exclude only the root ./SHA256SUMS file",
    )
    oci_outputs = re.findall(r'--output\s+"([^"]*type=oci[^"]*)"', release)
    require(
        len(oci_outputs) == 1,
        f"release-evidence must define exactly one OCI build output, found {len(oci_outputs)}",
    )
    oci_attributes = dict(
        part.split("=", 1) for part in oci_outputs[0].split(",") if "=" in part
    )
    require(
        oci_attributes.get("name", "").strip() not in ("", "$oci", "${oci}"),
        "release-evidence OCI output must set an explicit non-empty image name so "
        "SPDX/SLSA attestation subjects match the platform image manifest",
    )
    require(
        oci_attributes.get("name") == "ring-mqtt-app:${APP_VERSION}",
        "release-evidence OCI output must name the image ring-mqtt-app:${APP_VERSION}",
    )


def check_dockerfile() -> None:
    dockerfile = read("ring-mqtt/Dockerfile")
    require(dockerfile.startswith("# syntax=docker/dockerfile:1\n"), "Dockerfile must keep the BuildKit syntax directive")
    for stage in ("node-base", "source", "builder", "deps", "runtime"):
        require(re.search(rf"^FROM\s+\S+\s+AS\s+{re.escape(stage)}\s*$", dockerfile, re.MULTILINE) is not None,
                f"Dockerfile is missing stage {stage}")
    require(
        re.search(r"^FROM\s+docker\.io/library/node:[^@\s]+@sha256:[0-9a-f]{64}(?:\s+AS\s+\S+)?\s*$", dockerfile, re.MULTILINE) is not None,
        "Dockerfile node base image must stay tag+digest pinned",
    )
    require(
        re.search(r"from=docker\.io/library/golang:[^@,\s]+@sha256:[0-9a-f]{64}", dockerfile) is not None,
        "Dockerfile Go toolchain must stay tag+digest pinned",
    )
    require(dockerfile.count("--mount=type=cache,target=/var/cache/apk") == 2, "APK cache mount must be used in source and runtime stages")
    require("--mount=type=cache,target=/root/.npm" in dockerfile, "npm cache mount is missing")
    require("--mount=type=cache,target=/go/pkg/mod" in dockerfile, "Go module cache mount is missing")
    require("--mount=type=cache,target=/root/.cache/go-build" in dockerfile, "Go build cache mount is missing")
    require("sharing=locked" in dockerfile, "cache mounts must serialize access")
    require(
        re.search(
            r"apk add --cache-dir=/var/cache/apk --cache-packages --update-cache --no-progress "
            r"ffmpeg=[0-9][A-Za-z0-9._-]* ffmpeg-libs=[0-9][A-Za-z0-9._-]*",
            dockerfile,
        )
        is not None,
        "final APK install must stay pinned and use the APK cache",
    )
    require("COPY --from=source /src/package.json /src/package-lock.json ./" in dockerfile,
            "dependency manifests must be copied into the deps stage")
    deps_position = dockerfile.index("COPY --from=source /src/package.json /src/package-lock.json ./")
    npm_position = dockerfile.index("npm ci --omit=dev --ignore-scripts --no-audit --fund=false")
    source_position = dockerfile.index("COPY --from=source /src/ring-mqtt.js /src/LICENSE ./")
    require(deps_position < npm_position < source_position, "dependencies must be installed before application source is copied")
    require("COPY --from=source /src/package-lock.json" not in dockerfile.split("FROM node-base AS runtime", 1)[1],
            "runtime stage must not carry package-lock.json")
    require("COPY --from=source /src ./" not in dockerfile, "runtime stage must not copy the whole fork tree")
    require(dockerfile.count("revision=") >= 1 and dockerfile.count("archive_sha256=") >= 1, "fork pins missing")
    require("Fork source TAR SHA-256 mismatch" in dockerfile, "fork archive SHA-256 verification missing")
    require("git get-tar-commit-id" in dockerfile, "archive embedded commit verification missing")
    require("GOTOOLCHAIN=local" in dockerfile and "-mod=readonly -trimpath -ldflags '-s -w'" in dockerfile,
            "Go build flags changed")
    require("CGO_ENABLED=0" in dockerfile, "Go build must stay static")
    manifest_version = re.search(
        r'^version: "([0-9]+\.[0-9]+\.[0-9]+)"$',
        read("ring-mqtt/config.yaml"),
        re.MULTILINE,
    )
    require(manifest_version is not None, "manifest version missing")
    require(
        dockerfile.count(f"ARG BUILD_VERSION={manifest_version.group(1)}") == 1,
        "Dockerfile BUILD_VERSION default must match the manifest version",
    )
    require("ENTRYPOINT [\"node\", \"supervisor.mjs\"]" in dockerfile, "entrypoint changed")
    require("io.hass.type=\"app\"" in dockerfile and "io.hass.arch=\"amd64\"" in dockerfile,
            "app labels changed")
    require(not re.search(r"^[ \t]*USER[ \t]", dockerfile, re.MULTILINE), "Dockerfile must not add USER")


def check_size_budget() -> None:
    script = read("test/check-image-size.py")
    require("BUDGET_MIB = 400" in script, "image size budget must remain 400 MiB")
    require("BUDGET_BYTES = BUDGET_MIB * 1024 * 1024" in script, "budget must be computed in bytes")
    require("EXPECTED_ARCH = \"amd64\"" in script, "size budget must be AMD64 only")
    docs = read("docs/RELEASE.md") + read("docs/ARCHITECTURE.md")
    require("400 MiB" in docs, "docs must document the 400 MiB budget")
    require("check-image-size.py" in docs, "docs must name the size budget checker")
    require("docker image inspect" in docs, "docs must document the measurement method")


def main() -> int:
    check_workflows()
    check_dockerfile()
    check_size_budget()
    print("PASS: CI concurrency/npm cache, workflow permissions/pins, Dockerfile cache mounts and image size budget policy are valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
