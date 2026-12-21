#!/usr/bin/env python3
"""Verify Docker, BuildKit, Go and Alpine APK pins against official sources.

The script reads the pins from ring-mqtt/Dockerfile and
.github/workflows/verify-amd64.yml, then checks them with read-only network
requests against Docker Hub's registry, go.dev and the official Alpine indexes.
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


def parse_pins():
    dockerfile = (ROOT / "ring-mqtt" / "Dockerfile").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "verify-amd64.yml").read_text(
        encoding="utf-8"
    )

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
    ):
        actual = registry_index_digest(repository, tag)
        if actual != expected:
            fail(f"{label} {repository}:{tag} digest {actual} != committed {expected}")
        print(f"PASS {label}  {repository}:{tag} {expected}")

    check_go_stable(pins["go_tag"])
    check_alpine_apks(pins["alpine_branch"], pins["apk_pins"])
    print(
        f"All pins verified against official sources: Node {pins['node_tag']}, "
        f"Go {pins['go_tag']}, BuildKit {pins['buildkit_tag']}, "
        f"Alpine v{pins['alpine_branch']} ({len(set(pins['apk_pins']))} APK pins)."
    )


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as error:  # keep unexpected failures actionable
        fail(f"{type(error).__name__}: {error}")
