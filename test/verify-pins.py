#!/usr/bin/env python3
"""Verify Docker, BuildKit, release-tool, Go and Alpine APK pins against official sources.

The script reads the pins from ring-mqtt/Dockerfile,
.github/workflows/verify-amd64.yml, .github/workflows/release-evidence.yml and
the manual E2E workflows verify-supervisor-app.yml and verify-supervisor-lab.yml,
then checks them with read-only network requests against Docker Hub's registry,
GitHub release checksum assets, go.dev and the official Alpine indexes.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "ring-mqtt-pin-check/1"
ACCEPT_MANIFEST = ", ".join(
    [
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ]
)


def fail(message: str) -> None:
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def request(url: str, headers: dict[str, str] | None = None, method: str = "GET"):
    merged = {"User-Agent": USER_AGENT}
    merged.update(headers or {})
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=merged, method=method)
            with urllib.request.urlopen(req, timeout=30) as response:
                body = response.read() if method != "HEAD" else b""
                return body, response.headers
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(1 + attempt)
    fail(f"request failed for {url}: {last_error}")


def registry_index_digest(repository: str, tag: str) -> str:
    query = urllib.parse.urlencode(
        {"service": "registry.docker.io", "scope": f"repository:{repository}:pull"}
    )
    token_body, _ = request(f"https://auth.docker.io/token?{query}")
    try:
        token = json.loads(token_body)["token"]
    except (ValueError, KeyError) as error:
        fail(f"cannot read registry token response: {error}")
    url = f"https://registry-1.docker.io/v2/{repository}/manifests/{tag}"
    body, headers = request(
        url,
        {"Authorization": f"Bearer {token}", "Accept": ACCEPT_MANIFEST},
    )
    computed = "sha256:" + hashlib.sha256(body).hexdigest()
    advertised = headers.get("Docker-Content-Digest")
    if advertised and advertised != computed:
        fail(f"{repository}:{tag} manifest digest header {advertised} != computed {computed}")
    return computed


def parse_release_cosign_pins(release_workflow: str) -> tuple[str, str]:
    cosign_version = re.search(
        r"^[ \t]*COSIGN_VERSION:\s*(v[0-9]+\.[0-9]+\.[0-9]+)\s*$",
        release_workflow,
        re.MULTILINE,
    )
    cosign_sha256 = re.search(
        r"^[ \t]*COSIGN_SHA256:\s*([0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    if not cosign_version or not cosign_sha256:
        fail("release-evidence.yml must pin COSIGN_VERSION and COSIGN_SHA256")
    if "cosign-release: ${{ env.COSIGN_VERSION }}" not in release_workflow:
        fail("release-evidence.yml cosign installer must use env.COSIGN_VERSION")
    if '"$COSIGN_SHA256"' not in release_workflow:
        fail("release-evidence.yml cosign binary verification must use $COSIGN_SHA256")
    return cosign_version.group(1), cosign_sha256.group(1)


def parse_e2e_cosign_pins(name: str, text: str) -> tuple[str, str]:
    versions = re.findall(
        r"^[ \t]*COSIGN_VERSION:[ \t]*(v[0-9]+\.[0-9]+\.[0-9]+)[ \t]*$",
        text,
        re.MULTILINE,
    )
    checksums = re.findall(
        r"^[ \t]*COSIGN_SHA256:[ \t]*([0-9a-f]{64})[ \t]*$",
        text,
        re.MULTILINE,
    )
    if len(versions) != 1 or len(checksums) != 1:
        fail(
            f"{name} must pin exactly one COSIGN_VERSION and one COSIGN_SHA256 "
            "in the workflow environment"
        )
    env_block = re.search(
        r"^env:\n  COSIGN_VERSION:[ \t]*(v[0-9]+\.[0-9]+\.[0-9]+)[ \t]*\n"
        r"  COSIGN_SHA256:[ \t]*([0-9a-f]{64})[ \t]*$",
        text,
        re.MULTILINE,
    )
    if not env_block:
        fail(
            f"{name} must declare COSIGN_VERSION and COSIGN_SHA256 together "
            "in workflow-level env"
        )
    if (env_block.group(1), env_block.group(2)) != (versions[0], checksums[0]):
        fail(f"{name} has unexpected COSIGN_VERSION or COSIGN_SHA256 values")
    if "cosign-release: ${{ env.COSIGN_VERSION }}" not in text:
        fail(f"{name} cosign installer must use env.COSIGN_VERSION")
    if '"$COSIGN_SHA256"' not in text:
        fail(f"{name} cosign binary verification must use $COSIGN_SHA256")
    if '"$(command -v cosign)" | sha256sum --strict -c -' not in text:
        fail(f"{name} must verify the installed cosign binary hash")
    return versions[0], checksums[0]


def validate_e2e_cosign_pins(
    workflows: dict[str, str],
    expected_version: str,
    expected_sha256: str,
) -> dict[str, tuple[str, str]]:
    required = ("verify-supervisor-app.yml", "verify-supervisor-lab.yml")
    if set(workflows) != set(required):
        fail("Cosign consistency check requires both manual E2E workflows")
    pins: dict[str, tuple[str, str]] = {}
    for name in required:
        version, checksum = parse_e2e_cosign_pins(name, workflows[name])
        if version != expected_version or checksum != expected_sha256:
            fail(
                "Cosign pin mismatch between release-evidence.yml "
                f"({expected_version} {expected_sha256}) and "
                f"{name} ({version} {checksum})"
            )
        pins[name] = (version, checksum)
    return pins


def parse_pins():
    dockerfile = (ROOT / "ring-mqtt" / "Dockerfile").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "verify-amd64.yml").read_text(
        encoding="utf-8"
    )
    release_workflow = (
        ROOT / ".github" / "workflows" / "release-evidence.yml"
    ).read_text(encoding="utf-8")
    app_workflow = (
        ROOT / ".github" / "workflows" / "verify-supervisor-app.yml"
    ).read_text(encoding="utf-8")
    lab_workflow = (
        ROOT / ".github" / "workflows" / "verify-supervisor-lab.yml"
    ).read_text(encoding="utf-8")

    node = re.search(
        r"^FROM\s+docker\.io/library/node:([^@\s]+)@(sha256:[0-9a-f]{64})"
        r"(?:\s+AS\s+\S+)?\s*$",
        dockerfile,
        re.MULTILINE | re.IGNORECASE,
    )
    if not node:
        fail("ring-mqtt/Dockerfile must pin docker.io/library/node:<tag>@sha256:<digest>")
    node_tag, node_digest = node.group(1), node.group(2)

    alpine = re.search(r"-alpine(\d+\.\d+)$", node_tag)
    if not alpine:
        fail(f"cannot derive Alpine branch from Node tag {node_tag}")
    alpine_branch = alpine.group(1)

    go = re.search(
        r"from=docker\.io/library/golang:([^@,\s]+)@(sha256:[0-9a-f]{64})", dockerfile
    )
    if not go:
        fail("ring-mqtt/Dockerfile must pin docker.io/library/golang:<tag>@sha256:<digest>")
    go_tag, go_digest = go.group(1), go.group(2)

    buildkit = re.search(
        r"buildkit='moby/buildkit:v([^']+)@(sha256:[0-9a-f]{64})'", workflow
    )
    if not buildkit:
        fail(
            ".github/workflows/verify-amd64.yml must pin "
            "buildkit='moby/buildkit:v<version>@sha256:<digest>'"
        )
    buildkit_tag = "v" + buildkit.group(1)
    buildkit_digest = buildkit.group(2)
    if '--driver-opt "image=$buildkit"' not in workflow:
        fail("verify-amd64.yml must pass the pinned buildkit image to buildx create")

    release_buildkit = re.search(
        r"^[ \t]*BUILDKIT_IMAGE:\s*moby/buildkit:(v[0-9.]+)@(sha256:[0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    if not release_buildkit:
        fail("release-evidence.yml must pin BUILDKIT_IMAGE: moby/buildkit:<tag>@sha256:<digest>")
    if (
        release_buildkit.group(1) != buildkit_tag
        or release_buildkit.group(2) != buildkit_digest
    ):
        fail(
            "BuildKit pin mismatch between verify-amd64.yml "
            f"({buildkit_tag} {buildkit_digest}) and release-evidence.yml "
            f"({release_buildkit.group(1)} {release_buildkit.group(2)})"
        )
    if '--driver-opt "image=$BUILDKIT_IMAGE"' not in release_workflow:
        fail("release-evidence.yml must pass $BUILDKIT_IMAGE to buildx create")

    buildx_version = re.search(
        r"^[ \t]*BUILDX_VERSION:\s*(v[0-9]+\.[0-9]+\.[0-9]+)\s*$",
        release_workflow,
        re.MULTILINE,
    )
    buildx_sha256 = re.search(
        r"^[ \t]*BUILDX_SHA256:\s*([0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    if not buildx_version or not buildx_sha256:
        fail("release-evidence.yml must pin BUILDX_VERSION and BUILDX_SHA256")
    if (
        "https://github.com/docker/buildx/releases/download/${BUILDX_VERSION}/"
        "buildx-${BUILDX_VERSION}.linux-amd64" not in release_workflow
    ):
        fail("release-evidence.yml Buildx download URL must use $BUILDX_VERSION")
    if '"$BUILDX_SHA256"' not in release_workflow:
        fail("release-evidence.yml Buildx checksum verification must use $BUILDX_SHA256")

    syft = re.search(
        r"^[ \t]*SYFT_SCANNER_IMAGE:\s*docker/buildkit-syft-scanner:"
        r"([^@\s]+)@(sha256:[0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    if not syft:
        fail("release-evidence.yml must pin SYFT_SCANNER_IMAGE tag and digest")
    if (
        'scanner="$SYFT_SCANNER_IMAGE"' not in release_workflow
        or '--sbom="generator=$scanner"' not in release_workflow
    ):
        fail("release-evidence.yml must pass the pinned Syft scanner to --sbom")

    cosign_version, cosign_sha256 = parse_release_cosign_pins(release_workflow)
    e2e_cosign_pins = validate_e2e_cosign_pins(
        {
            "verify-supervisor-app.yml": app_workflow,
            "verify-supervisor-lab.yml": lab_workflow,
        },
        cosign_version,
        cosign_sha256,
    )

    flat = re.sub(r"\\\n", " ", dockerfile)
    apk_pins: list[tuple[str, str]] = []
    for command in re.finditer(r"\bapk add\b([^;]+)", flat):
        tokens = command.group(1).split()
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token in ("--virtual", "--cache-dir", "--repository"):
                index += 2
                continue
            if token.startswith("-"):
                index += 1
                continue
            if "=" not in token:
                fail(f"unpinned apk package in Dockerfile: {token}")
            name, version = token.split("=", 1)
            if not re.fullmatch(r"[0-9][A-Za-z0-9._-]*", version):
                fail(f"invalid apk version pin: {token}")
            apk_pins.append((name, version))
            index += 1
    if not apk_pins:
        fail("no pinned apk packages found in ring-mqtt/Dockerfile")

    return {
        "node_tag": node_tag,
        "node_digest": node_digest,
        "go_tag": go_tag,
        "go_digest": go_digest,
        "buildkit_tag": buildkit_tag,
        "buildkit_digest": buildkit_digest,
        "buildx_version": buildx_version.group(1),
        "buildx_sha256": buildx_sha256.group(1),
        "syft_scanner_tag": syft.group(1),
        "syft_scanner_digest": syft.group(2),
        "cosign_version": cosign_version,
        "cosign_sha256": cosign_sha256,
        "e2e_cosign_pins": e2e_cosign_pins,
        "alpine_branch": alpine_branch,
        "apk_pins": apk_pins,
    }


def check_go_stable(go_tag: str) -> None:
    go_version = "go" + go_tag.split("-", 1)[0]
    releases_body, _ = request("https://go.dev/dl/?mode=json")
    try:
        releases = json.loads(releases_body)
    except ValueError as error:
        fail(f"cannot parse go.dev release list: {error}")
    stable = {
        release["version"]
        for release in releases
        if release.get("stable") and isinstance(release.get("version"), str)
    }
    if go_version not in stable:
        fail(f"{go_version} is not listed as a current stable release by go.dev: {sorted(stable)}")
    print(f"PASS go stable  {go_version} (go.dev/dl)")


def check_release_checksum(
    repository: str,
    tag: str,
    checksum_asset: str,
    artifact_name: str,
    expected: str,
) -> None:
    url = f"https://github.com/{repository}/releases/download/{tag}/{checksum_asset}"
    body, _ = request(url)
    try:
        lines = body.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        fail(f"cannot decode {url}: {error}")
    entries: dict[str, str] = {}
    for line in lines:
        parts = line.split()
        if len(parts) < 2:
            continue
        digest = parts[0].lower()
        name = parts[1].lstrip("*")
        if name == artifact_name:
            entries[name] = digest
    if artifact_name not in entries:
        fail(f"{url} has no checksum entry for {artifact_name}")
    if entries[artifact_name] != expected:
        fail(
            f"{repository} {tag} {artifact_name} checksum "
            f"{entries[artifact_name]} != committed {expected}"
        )
    print(
        f"PASS release checksum  {repository} {tag} {artifact_name} "
        f"{expected} ({checksum_asset})"
    )


def check_alpine_apks(branch: str, pins: list[tuple[str, str]]) -> None:
    indexes: dict[tuple[str, str], list[str]] = {}
    for repository in ("main", "community"):
        url = (
            f"https://dl-cdn.alpinelinux.org/alpine/v{branch}/{repository}/x86_64/"
            "APKINDEX.tar.gz"
        )
        body, _ = request(url)
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
            member = archive.extractfile("APKINDEX")
            if member is None:
                fail(f"{url} does not contain APKINDEX")
            index_text = member.read().decode("utf-8")
        for paragraph in index_text.split("\n\n"):
            name = version = ""
            for line in paragraph.splitlines():
                if line.startswith("P:"):
                    name = line[2:]
                elif line.startswith("V:"):
                    version = line[2:]
            if name and version:
                indexes.setdefault((name, version), []).append(repository)

    for name, version in sorted(set(pins)):
        repositories = indexes.get((name, version))
        if not repositories:
            fail(f"Alpine v{branch} x86_64 indexes do not contain {name}={version}")
        repository = repositories[0]
        url = (
            f"https://dl-cdn.alpinelinux.org/alpine/v{branch}/{repository}/x86_64/"
            f"{name}-{version}.apk"
        )
        request(url, method="HEAD")
        print(f"PASS alpine apk  {name}={version} (v{branch} {repository} x86_64)")


def main() -> None:
    pins = parse_pins()

    for label, repository, tag, expected in (
        ("node image", "library/node", pins["node_tag"], pins["node_digest"]),
        ("go image", "library/golang", pins["go_tag"], pins["go_digest"]),
        (
            "buildkit image",
            "moby/buildkit",
            pins["buildkit_tag"],
            pins["buildkit_digest"],
        ),
        (
            "syft scanner image",
            "docker/buildkit-syft-scanner",
            pins["syft_scanner_tag"],
            pins["syft_scanner_digest"],
        ),
    ):
        actual = registry_index_digest(repository, tag)
        if actual != expected:
            fail(f"{label} {repository}:{tag} digest {actual} != committed {expected}")
        print(f"PASS {label}  {repository}:{tag} {expected}")
    print(
        "PASS buildkit consistency  "
        f"verify-amd64.yml and release-evidence.yml use {pins['buildkit_tag']} "
        f"{pins['buildkit_digest']}"
    )

    check_release_checksum(
        "docker/buildx",
        pins["buildx_version"],
        "checksums.txt",
        f"buildx-{pins['buildx_version']}.linux-amd64",
        pins["buildx_sha256"],
    )
    check_release_checksum(
        "sigstore/cosign",
        pins["cosign_version"],
        "cosign_checksums.txt",
        "cosign-linux-amd64",
        pins["cosign_sha256"],
    )
    print(
        "PASS cosign consistency  "
        "release-evidence.yml, verify-supervisor-app.yml and "
        f"verify-supervisor-lab.yml use {pins['cosign_version']} "
        f"{pins['cosign_sha256']}"
    )

    check_go_stable(pins["go_tag"])
    check_alpine_apks(pins["alpine_branch"], pins["apk_pins"])
    print(
        f"All pins verified against official sources: Node {pins['node_tag']}, "
        f"Go {pins['go_tag']}, BuildKit {pins['buildkit_tag']}, "
        f"Buildx {pins['buildx_version']}, Syft scanner {pins['syft_scanner_tag']}, "
        f"Cosign {pins['cosign_version']} (release-evidence and E2E workflows consistent), "
        f"Alpine v{pins['alpine_branch']} ({len(set(pins['apk_pins']))} APK pins)."
    )


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as error:  # keep unexpected failures actionable
        fail(f"{type(error).__name__}: {error}")
