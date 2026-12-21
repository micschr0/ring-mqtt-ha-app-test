#!/usr/bin/env python3
"""Collect and verify license, notice and source-reference evidence for the image.

The verifier accepts either an extracted root filesystem or an OCI image archive
produced by BuildKit. It reads the installed Alpine package database, npm
production package metadata and license files, the Ring-MQTT fork license and
pins, the Node.js runtime license, the repository LICENSE and Apache-2.0
notice under --repo-root, and the Go toolchain/module license notices copied by
ring-mqtt/Dockerfile into /usr/share/licenses/ringstream.

It writes a structured license-manifest.json, a packaged license/notice archive
(licenses-and-notices.tar.gz) and SHA256SUMS. Any missing required component,
missing/unrecognized license obligation or missing source reference blocks the
result with a non-zero exit code.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import stat
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCHEMA = "ring-mqtt-license-evidence/v1"
PLATFORM = "linux/amd64"
OCI_INDEX_MEDIA_TYPE = "application/vnd.oci.image.index.v1+json"
OCI_MANIFEST_MEDIA_TYPES = {
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
}

DEFAULT_FORK_REVISION = "960b199afd02e36aa1d8c4badbde92807a92fe54"
DEFAULT_FORK_SOURCE_SHA256 = (
    "424493a2f6da15ab49fa16db71a26ad05465a8edc040ee3933e7fca41b3b8f14"
)
DEFAULT_ALPINE_BRANCH = "3.25"
DEFAULT_GO_VERSION = "1.27.5"
DEFAULT_NODE_VERSION = "24.23.0"
REPOSITORY_LICENSE_PATH = "LICENSE"
REPOSITORY_APACHE_PATH = "LICENSES/Apache-2.0.txt"
REPOSITORY_RAV1E_LICENSE_PATH = "LICENSES/rav1e-BSD-2-Clause.txt"
REPOSITORY_RAV1E_VERSION = "0.8.1"
REPOSITORY_RAV1E_SOURCE_URL = (
    "https://raw.githubusercontent.com/xiph/rav1e/v0.8.1/LICENSE"
)
REPOSITORY_RAV1E_PROJECT_URL = "https://github.com/xiph/rav1e/tree/v0.8.1"
REPOSITORY_RAV1E_LICENSE_SHA256 = (
    "2dd0a109751e939dec3f80ddcfbc1ba91553f18c574399e85c159632182a2c0a"
)
REPOSITORY_RAV1E_ATTRIBUTION = "Copyright (c) 2017-2023, the rav1e contributors"
REPOSITORY_UPSTREAM_COPYRIGHT = "Copyright (c) 2022 tsightler"
REPOSITORY_OWN_COPYRIGHT = "Copyright (c) 2026 micschr0 contributors"

# Alpine's literal "custom" license token is accepted only for these exact
# package/expression pairs, and only when every required accompanying license
# file is present in the image or repository, has the expected content, and is
# archived by this collector.
ALPINE_CUSTOM_LICENSE_PROFILES: dict[str, dict[str, Any]] = {
    "aom": {
        "meaning": "Alliance for Open Media Patent License 1.0",
        "license_components": [
            "BSD-2-Clause",
            "Alliance for Open Media Patent License 1.0",
        ],
        "rootfs_files": [
            {
                "path": "usr/share/doc/aom/LICENSE",
                "description": "AOM BSD-2-Clause LICENSE with Alliance for Open Media copyright",
                "markers": [
                    "Copyright (c) 2016, Alliance for Open Media",
                    "Redistribution and use in source and binary forms",
                    "THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS",
                ],
            },
            {
                "path": "usr/share/doc/aom/PATENTS",
                "description": "Alliance for Open Media Patent License 1.0",
                "markers": [
                    "Alliance for Open Media Patent License 1.0",
                    "1.1. Patent License.",
                ],
            },
        ],
        "repository_files": [],
        "aports": [("main", "aom")],
        "upstream_urls": ["https://aomedia.org/"],
    },
    "rav1e": {
        "meaning": "Alliance for Open Media Patent License 1.0",
        "license_components": [
            "BSD-2-Clause",
            "Alliance for Open Media Patent License 1.0",
        ],
        "rootfs_files": [
            {
                "path": "usr/share/doc/rav1e/PATENTS",
                "description": "Alliance for Open Media Patent License 1.0",
                "markers": [
                    "Alliance for Open Media Patent License 1.0",
                    "1.1. Patent License.",
                ],
            }
        ],
        "repository_files": [
            {
                "path": REPOSITORY_RAV1E_LICENSE_PATH,
                "description": "Upstream rav1e v0.8.1 BSD-2-Clause LICENSE notice",
                "expected_sha256": REPOSITORY_RAV1E_LICENSE_SHA256,
                "markers": [
                    "BSD 2-Clause License",
                    REPOSITORY_RAV1E_ATTRIBUTION,
                    "Redistribution and use in source and binary forms",
                ],
                "source_url": REPOSITORY_RAV1E_SOURCE_URL,
                "project_url": REPOSITORY_RAV1E_PROJECT_URL,
                "version": REPOSITORY_RAV1E_VERSION,
                "attribution": REPOSITORY_RAV1E_ATTRIBUTION,
            }
        ],
        "aports": [("community", "rav1e")],
        "upstream_urls": [
            REPOSITORY_RAV1E_PROJECT_URL,
            REPOSITORY_RAV1E_SOURCE_URL,
        ],
    },
}
KNOWN_CUSTOM_ALPINE_PACKAGES: dict[str, dict[str, str]] = {
    "aom-libs": {"expression": "BSD-2-Clause AND custom", "profile": "aom"},
    "aom-doc": {"expression": "BSD-2-Clause AND custom", "profile": "aom"},
    "rav1e-libs": {"expression": "BSD-2-Clause custom", "profile": "rav1e"},
    "rav1e-doc": {"expression": "BSD-2-Clause custom", "profile": "rav1e"},
}

# shortcut: notice files larger than 8 MiB are rejected; raise or stream if upstream notices grow past this limit.
MAX_ARCHIVE_FILE_BYTES = 8 * 1024 * 1024
LICENSE_FILE_RE = re.compile(
    r"(?i)^(?:licen[cs]e|copying|notice|copyright|patents?)(?:$|[._-].*)$"
)
# Direct modules pinned in the fork go.mod; transitive modules are collected and verified when present.
REQUIRED_GO_MODULE_ROOTS = (
    "github.com/google/uuid",
    "github.com/gorilla/websocket",
    "github.com/pion/interceptor",
    "github.com/pion/rtcp",
    "github.com/pion/rtp",
    "github.com/pion/webrtc/v4",
)
UNRECOGNIZED_LICENSE_WORDS = {
    "unknown",
    "noassertion",
    "unlicensed",
    "none",
    "custom",
}


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def normalize_license(value: Any) -> str | None:
    """Return a trimmed recognized license expression, or None."""
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    if not value or len(value) > 256:
        return None
    if not re.fullmatch(r"[A-Za-z0-9.+()/\-\s]+", value):
        return None
    words = re.findall(r"[A-Za-z0-9.+/\-]+", value)
    license_words = [
        word for word in words if word.upper() not in {"AND", "OR", "WITH"}
    ]
    if not license_words:
        return None
    if any(word.lower() in UNRECOGNIZED_LICENSE_WORDS for word in license_words):
        return None
    return value


def valid_http_url(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def normalize_root_relative(value: str) -> str:
    return value.lstrip("/")


def safe_tar_name(name: str) -> str:
    if not isinstance(name, str) or not name:
        raise ValueError("empty archive member name")
    name = name.replace("\\", "/")
    if name.startswith("/"):
        raise ValueError(f"absolute archive member path rejected: {name!r}")
    while name.startswith("./"):
        name = name[2:]
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise ValueError(f"archive member path escapes root: {name!r}")
    if not parts:
        return "."
    return "/".join(parts)


def resolve_in_root(root: Path, relative: str) -> Path | None:
    root_resolved = root.resolve()
    candidate = (root_resolved / normalize_root_relative(relative)).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None
    return candidate


def read_bytes_in_root(root: Path, relative: str) -> bytes | None:
    path = resolve_in_root(root, relative)
    if path is None:
        return None
    try:
        mode = path.stat().st_mode
    except OSError:
        return None
    if not stat.S_ISREG(mode):
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None


def parse_apk_installed(text: str) -> list[dict[str, Any]]:
    packages: list[dict[str, Any]] = []
    for paragraph in re.split(r"\n\s*\n", text):
        fields: dict[str, list[str]] = {}
        for line in paragraph.splitlines():
            if len(line) >= 2 and line[1] == ":":
                fields.setdefault(line[0], []).append(line[2:])
        if "P" not in fields:
            continue
        def first(name: str) -> str | None:
            values = fields.get(name)
            return values[0] if values else None

        packages.append(
            {
                "name": first("P") or "",
                "version": first("V") or "",
                "architecture": first("A") or "",
                "license_raw": first("L"),
                "origin": first("o"),
                "upstream_url": first("U"),
                "build_commit": first("c"),
                "description": first("T"),
            }
        )
    return sorted(packages, key=lambda item: (item["name"], item["version"]))


def package_repository_url(package: dict[str, Any]) -> str | None:
    repository = package.get("repository")
    if isinstance(repository, dict):
        repository = repository.get("url")
    if not isinstance(repository, str) or not repository.strip():
        return None
    value = repository.strip()
    if value.startswith("git+"):
        value = value[4:]
    elif value.startswith("git://"):
        value = "https://" + value[len("git://") :]
    elif value.startswith("github:"):
        value = "https://github.com/" + value[len("github:") :]
    if valid_http_url(value):
        return value
    return None


def package_license_value(package: dict[str, Any]) -> str | None:
    for key in ("license",):
        value = package.get(key)
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            candidate = value.get("type")
            if isinstance(candidate, str):
                return candidate
    licenses = package.get("licenses")
    if isinstance(licenses, list):
        values = []
        for entry in licenses:
            if isinstance(entry, str):
                values.append(entry)
            elif isinstance(entry, dict) and isinstance(entry.get("type"), str):
                values.append(entry["type"])
        if values:
            return " OR ".join(values)
    return None


def escape_go_module(module: str) -> str:
    result = []
    for character in module:
        if "A" <= character <= "Z":
            result.append("!" + character.lower())
        else:
            result.append(character)
    return "".join(result)


def blob_from_archive(
    archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo], descriptor: dict[str, Any]
) -> bytes:
    digest = descriptor.get("digest")
    if not isinstance(digest, str) or ":" not in digest:
        raise ValueError(f"OCI descriptor lacks digest: {descriptor!r}")
    algorithm, value = digest.split(":", 1)
    if algorithm != "sha256" or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError(f"OCI descriptor digest is not a sha256 digest: {digest}")
    name = f"blobs/{algorithm}/{value}"
    member = members.get(name)
    if member is None:
        raise ValueError(f"OCI archive is missing blob {name}")
    extracted = archive.extractfile(member)
    if extracted is None:
        raise ValueError(f"cannot read OCI blob {name}")
    data = extracted.read()
    actual = sha256_bytes(data)
    if actual != value:
        raise ValueError(f"OCI blob digest mismatch for {name}: {actual}")
    size = descriptor.get("size")
    if isinstance(size, int) and size != len(data):
        raise ValueError(
            f"OCI blob size mismatch for {name}: {len(data)} != {size}"
        )
    return data


def extract_oci_archive(archive_path: Path, platform: str, destination: Path) -> dict[str, Any]:
    if platform != PLATFORM:
        raise ValueError(f"only {PLATFORM} is supported, got {platform}")
    if not archive_path.is_file():
        raise ValueError(f"OCI archive does not exist: {archive_path}")
    with tarfile.open(archive_path, "r:*") as archive:
        members: dict[str, tarfile.TarInfo] = {}
        for member in archive.getmembers():
            if member.isfile():
                members[member.name.lstrip("./")] = member
        index_member = members.get("index.json")
        if index_member is None:
            raise ValueError("OCI archive lacks index.json")
        index_file = archive.extractfile(index_member)
        if index_file is None:
            raise ValueError("cannot read OCI index.json")
        index_bytes = index_file.read()
        index = json.loads(index_bytes)
        descriptors = index.get("manifests")
        if not isinstance(descriptors, list) or not descriptors:
            raise ValueError("OCI index has no manifests")

        def json_blob(descriptor: dict[str, Any]) -> Any:
            return json.loads(blob_from_archive(archive, members, descriptor))

        while (
            len(descriptors) == 1
            and descriptors[0].get("mediaType") == OCI_INDEX_MEDIA_TYPE
        ):
            nested = json_blob(descriptors[0])
            descriptors = nested.get("manifests", [])
            if not isinstance(descriptors, list) or not descriptors:
                raise ValueError("nested OCI index has no manifests")

        os_name, architecture, *variant = platform.split("/")
        candidates: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
        for descriptor in descriptors:
            annotations = descriptor.get("annotations") or {}
            if annotations.get("vnd.docker.reference.type") == "attestation-manifest":
                continue
            if descriptor.get("mediaType") not in OCI_MANIFEST_MEDIA_TYPES:
                continue
            platform_info = descriptor.get("platform") or {}
            if platform_info:
                if (
                    platform_info.get("os") != os_name
                    or platform_info.get("architecture") != architecture
                ):
                    continue
                if variant and platform_info.get("variant") not in (None, variant[0]):
                    continue
            manifest = json_blob(descriptor)
            config_descriptor = manifest.get("config")
            if not isinstance(config_descriptor, dict):
                raise ValueError("OCI image manifest lacks config descriptor")
            config = json_blob(config_descriptor)
            if (
                config.get("os") != os_name
                or config.get("architecture") != architecture
            ):
                continue
            candidates.append((descriptor, manifest, config))
        if len(candidates) != 1:
            raise ValueError(
                f"OCI archive must contain exactly one {platform} image manifest, "
                f"found {len(candidates)}"
            )
        manifest_descriptor, manifest, config = candidates[0]
        platform_descriptor = manifest_descriptor
        config_descriptor = manifest.get("config") or {}
        layers = manifest.get("layers")
        if not isinstance(layers, list) or not layers:
            raise ValueError("OCI image manifest has no layers")

        destination.mkdir(parents=True, exist_ok=True)
        for layer_descriptor in layers:
            layer_data = blob_from_archive(archive, members, layer_descriptor)
            with tarfile.open(fileobj=io.BytesIO(layer_data), mode="r:*") as layer:
                entries = list(layer)
                parsed: list[tuple[str, tarfile.TarInfo]] = []
                for entry in entries:
                    relative = safe_tar_name(entry.name)
                    parsed.append((relative, entry))
                # Whiteouts apply to lower layers before entries of this layer.
                for relative, entry in parsed:
                    base = posixpath.basename(relative)
                    if not base.startswith(".wh."):
                        continue
                    parent = destination / posixpath.dirname(relative)
                    if base == ".wh..wh..opq":
                        if parent.is_dir():
                            for child in parent.iterdir():
                                remove_path(child)
                    else:
                        target_name = base[len(".wh.") :]
                        if target_name:
                            remove_path(parent / target_name)
                for relative, entry in parsed:
                    base = posixpath.basename(relative)
                    if base.startswith(".wh."):
                        continue
                    if not entry.isfile():
                        continue
                    target = destination / relative
                    if destination.resolve() not in target.resolve().parents:
                        raise ValueError(f"archive member escapes extraction root: {relative}")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    extracted = layer.extractfile(entry)
                    if extracted is None:
                        continue
                    target.write_bytes(extracted.read())
                    os.chmod(target, entry.mode & 0o777 or 0o644)

        labels = {}
        config_section = config.get("config")
        if isinstance(config_section, dict) and isinstance(config_section.get("Labels"), dict):
            labels = dict(config_section["Labels"])
        return {
            "kind": "oci-tar",
            "platform": platform,
            "oci_layout_index_sha256": sha256_bytes(index_bytes),
            "platform_manifest_digest": platform_descriptor.get("digest"),
            "config_digest": config_descriptor.get("digest"),
            "labels": labels,
        }


def remove_path(path: Path) -> None:
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
    except FileNotFoundError:
        pass


class EvidenceCollector:
    def __init__(self, root: Path, args: argparse.Namespace, input_meta: dict[str, Any]):
        self.root = root.resolve()
        self.repo_root = Path(args.repo_root).resolve()
        self.args = args
        self.input_meta = input_meta
        self.control_issues: list[dict[str, Any]] = []
        self.control_warnings: list[dict[str, Any]] = []
        self.collected: dict[str, dict[str, Any]] = {}
        self.collected_bytes: dict[str, bytes] = {}
        self.repository_bytes: dict[str, bytes] = {}
        self.repository_records: dict[str, dict[str, Any]] = {}
        self.custom_license_evidence: dict[str, dict[str, Any]] = {}
        self.custom_license_records: dict[str, dict[str, dict[str, Any] | None]] = {}
        self.components: dict[str, dict[str, Any]] = {}
        self.alpine_packages: list[dict[str, Any]] = []
        self.alpine_by_name: dict[str, dict[str, Any]] = {}
        self.alpine_release_text: str | None = None
        self.apk_db_bytes: bytes | None = None
        self.fork_root_package: dict[str, Any] | None = None
        self.npm_packages: list[dict[str, Any]] = []
        self.go_binary: dict[str, Any] | None = None
        self.go_toolchain: dict[str, Any] = {}
        self.go_modules: list[dict[str, Any]] = []
        self.node_details: dict[str, Any] = {}

    def issue(
        self, component: str, code: str, message: str, severity: str = "error"
    ) -> None:
        entry = {
            "component": component,
            "code": code,
            "message": message,
            "severity": severity,
        }
        if severity == "error":
            self.control_issues.append(entry)
        else:
            self.control_warnings.append(entry)

    def collect_file(self, relative: str, category: str) -> dict[str, Any] | None:
        relative = normalize_root_relative(relative)
        path = resolve_in_root(self.root, relative)
        if path is None:
            return None
        try:
            mode = path.stat().st_mode
        except OSError:
            return None
        if not stat.S_ISREG(mode):
            return None
        size = path.stat().st_size
        if size > MAX_ARCHIVE_FILE_BYTES:
            self.issue(
                "collection",
                "license_file_too_large",
                f"license/notice file exceeds {MAX_ARCHIVE_FILE_BYTES} bytes: /{relative}",
            )
            return None
        data = path.read_bytes()
        digest = sha256_bytes(data)
        record = self.collected.get(relative)
        if record is None:
            record = {
                "rootfs_path": "/" + relative,
                "archive_path": "rootfs/" + relative,
                "sha256": digest,
                "size": len(data),
                "text_nonempty": bool(data.strip()),
                "categories": [],
            }
            self.collected[relative] = record
            self.collected_bytes[relative] = data
        if category not in record["categories"]:
            record["categories"].append(category)
        return record

    def read_text(self, relative: str) -> str | None:
        data = read_bytes_in_root(self.root, relative)
        if data is None:
            return None
        return data.decode("utf-8", errors="replace")

    def collect_repository_file(
        self, relative: str, category: str
    ) -> dict[str, Any] | None:
        relative = normalize_root_relative(relative)
        existing = self.repository_records.get(relative)
        if existing is not None:
            if category not in existing["categories"]:
                existing["categories"].append(category)
            return existing
        path = resolve_in_root(self.repo_root, relative)
        if path is None:
            return None
        try:
            mode = path.stat().st_mode
        except OSError:
            return None
        if not stat.S_ISREG(mode):
            return None
        size = path.stat().st_size
        if size > MAX_ARCHIVE_FILE_BYTES:
            self.issue(
                "repository-notices",
                "repository_file_too_large",
                f"repository license/notice file exceeds {MAX_ARCHIVE_FILE_BYTES} bytes: {relative}",
            )
            return None
        data = path.read_bytes()
        digest = sha256_bytes(data)
        archive_path = "repository/" + relative
        record = {
            "repository_path": "/" + relative,
            "archive_path": archive_path,
            "sha256": digest,
            "size": len(data),
            "text_nonempty": bool(data.strip()),
            "categories": [category],
        }
        self.repository_bytes[archive_path] = data
        self.repository_records[relative] = record
        return record

    def walk_files(self, relative_dir: str) -> list[str]:
        base = resolve_in_root(self.root, relative_dir)
        if base is None or not base.is_dir():
            return []
        result: list[str] = []
        for current, directories, files in os.walk(base, followlinks=False):
            current_path = Path(current)
            directories[:] = sorted(
                name
                for name in directories
                if not (current_path / name).is_symlink()
            )
            for name in sorted(files):
                file_path = current_path / name
                if file_path.is_symlink() or not file_path.is_file():
                    continue
                try:
                    relative = file_path.relative_to(self.root).as_posix()
                except ValueError:
                    continue
                result.append(relative)
        return sorted(result)

    def alpine_aports_url(self, repo: str, origin: str) -> str:
        return (
            f"https://gitlab.alpinelinux.org/alpine/aports/-/tree/"
            f"{self.args.alpine_branch}-stable/{repo}/{origin}"
        )

    def ensure_custom_license_evidence(self, profile_name: str) -> dict[str, Any]:
        cached = self.custom_license_evidence.get(profile_name)
        if cached is not None:
            return cached
        profile = ALPINE_CUSTOM_LICENSE_PROFILES[profile_name]
        source_references = sorted(
            {
                *(
                    self.alpine_aports_url(repo, origin)
                    for repo, origin in profile["aports"]
                ),
                *profile["upstream_urls"],
            }
        )
        files: list[dict[str, Any]] = []
        records: dict[str, dict[str, Any] | None] = {}
        valid = True

        for spec in profile["rootfs_files"]:
            relative = normalize_root_relative(spec["path"])
            record = self.collect_file(relative, "alpine-custom-license")
            records[relative] = record
            entry: dict[str, Any] = {
                "kind": "rootfs",
                "path": "/" + relative,
                "description": spec["description"],
                "present": record is not None,
                "content_valid": False,
                "required_markers": list(spec["markers"]),
            }
            if record is None:
                valid = False
                self.issue(
                    "alpine-packages",
                    "missing_custom_license_file",
                    f"Custom license evidence for {profile_name} requires /{relative} "
                    f"({spec['description']}), but the file is missing",
                )
            else:
                text = self.read_text(relative) or ""
                missing_markers = [
                    marker for marker in spec["markers"] if marker not in text
                ]
                entry.update(
                    {
                        "archive_path": record["archive_path"],
                        "sha256": record["sha256"],
                        "size": record["size"],
                    }
                )
                if not record["text_nonempty"] or missing_markers:
                    valid = False
                    entry["missing_markers"] = missing_markers
                    reasons = []
                    if not record["text_nonempty"]:
                        reasons.append("empty text")
                    if missing_markers:
                        reasons.append(f"missing markers: {missing_markers}")
                    self.issue(
                        "alpine-packages",
                        "mismatched_custom_license_file",
                        f"Custom license evidence /{relative} does not match "
                        f"{spec['description']}: " + "; ".join(reasons),
                    )
                else:
                    entry["content_valid"] = True
            files.append(entry)

        for spec in profile["repository_files"]:
            relative = normalize_root_relative(spec["path"])
            record = self.collect_repository_file(
                relative, "repository-third-party-license"
            )
            records[relative] = record
            entry = {
                "kind": "repository",
                "path": "/" + relative,
                "description": spec["description"],
                "present": record is not None,
                "content_valid": False,
                "required_markers": list(spec["markers"]),
                "expected_sha256": spec.get("expected_sha256"),
                "source_url": spec.get("source_url"),
                "project_url": spec.get("project_url"),
                "version": spec.get("version"),
                "attribution": spec.get("attribution"),
            }
            if record is None:
                valid = False
                self.issue(
                    "repository-notices",
                    "missing_custom_license_file",
                    f"Custom license evidence for {profile_name} requires repository "
                    f"/{relative} ({spec['description']}), but the file is missing",
                )
            else:
                text = self.repository_bytes[record["archive_path"]].decode(
                    "utf-8", errors="replace"
                )
                missing_markers = [
                    marker for marker in spec["markers"] if marker not in text
                ]
                expected = spec.get("expected_sha256")
                sha256_match = expected is None or record["sha256"] == expected
                entry.update(
                    {
                        "archive_path": record["archive_path"],
                        "sha256": record["sha256"],
                        "size": record["size"],
                        "sha256_match": sha256_match,
                    }
                )
                if (
                    not record["text_nonempty"]
                    or not sha256_match
                    or missing_markers
                ):
                    valid = False
                    entry["missing_markers"] = missing_markers
                    reasons = []
                    if not record["text_nonempty"]:
                        reasons.append("empty text")
                    if not sha256_match:
                        reasons.append(
                            f"SHA-256 {record['sha256']} does not match expected {expected}"
                        )
                    if missing_markers:
                        reasons.append(f"missing markers: {missing_markers}")
                    self.issue(
                        "repository-notices",
                        "mismatched_custom_license_file",
                        f"Custom license evidence repository /{relative} does not match "
                        f"{spec['description']}: " + "; ".join(reasons),
                    )
                else:
                    entry["content_valid"] = True
            files.append(entry)

        result = {
            "profile": profile_name,
            "meaning": profile["meaning"],
            "license_components": list(profile["license_components"]),
            "valid": valid,
            "license_files": [
                entry["path"] for entry in files if entry["present"]
            ],
            "source_references": source_references,
            "files": files,
        }
        self.custom_license_evidence[profile_name] = result
        self.custom_license_records[profile_name] = records
        return result

    def analyze_alpine(self) -> None:
        raw = read_bytes_in_root(self.root, "lib/apk/db/installed")
        if raw is None:
            self.issue(
                "alpine-packages",
                "missing_apk_metadata",
                "/lib/apk/db/installed is missing",
            )
            packages: list[dict[str, Any]] = []
        else:
            self.apk_db_bytes = raw
            packages = parse_apk_installed(raw.decode("utf-8", errors="replace"))
        if not packages and raw is not None:
            self.issue(
                "alpine-packages",
                "empty_apk_metadata",
                "/lib/apk/db/installed contains no packages",
            )

        for package in packages:
            name = package["name"]
            license_raw = package["license_raw"]
            license_value = normalize_license(license_raw)
            raw_normalized = (
                " ".join(license_raw.split())
                if isinstance(license_raw, str)
                else None
            )
            known_custom = KNOWN_CUSTOM_ALPINE_PACKAGES.get(name)
            custom_profile: str | None = None
            custom_evidence: dict[str, Any] | None = None
            if (
                known_custom is not None
                and raw_normalized == known_custom["expression"]
            ):
                custom_profile = known_custom["profile"]
                custom_evidence = self.ensure_custom_license_evidence(custom_profile)
                if custom_evidence["valid"]:
                    license_value = raw_normalized
                else:
                    license_value = None
            upstream_url = package["upstream_url"]
            source_valid = valid_http_url(upstream_url)
            package["license_expression"] = license_value
            package["license_valid"] = license_value is not None
            package["source_valid"] = source_valid
            package["source_references"] = []
            if valid_http_url(upstream_url):
                package["source_references"].append(upstream_url.strip())
            if package["origin"]:
                package["source_references"].append(
                    f"https://gitlab.alpinelinux.org/alpine/aports/-/tree/"
                    f"{self.args.alpine_branch}-stable"
                )
            if not name or not package["version"]:
                self.issue(
                    "alpine-packages",
                    "malformed_apk_metadata",
                    "Alpine package record lacks P or V metadata",
                )
            if license_value is None and custom_profile is not None:
                if custom_evidence is not None:
                    for reference in custom_evidence["source_references"]:
                        if reference not in package["source_references"]:
                            package["source_references"].append(reference)
                self.issue(
                    "alpine-packages",
                    "unverified_custom_license_evidence",
                    f"Alpine package {name} license {license_raw!r} is recognized only "
                    f"with complete {custom_profile} custom license evidence; required "
                    "license files are missing or mismatched",
                )
            elif license_value is None:
                self.issue(
                    "alpine-packages",
                    "missing_alpine_license_metadata",
                    f"Alpine package {name or '<unknown>'} lacks recognized license metadata: {license_raw!r}",
                )
            if not source_valid:
                self.issue(
                    "alpine-packages",
                    "missing_alpine_source_reference",
                    f"Alpine package {name or '<unknown>'} lacks a valid source URL: {upstream_url!r}",
                )
            if custom_profile is not None and custom_evidence is not None:
                for reference in custom_evidence["source_references"]:
                    if reference not in package["source_references"]:
                        package["source_references"].append(reference)
                package["license_metadata"] = {
                    "kind": "apk-installed-db+custom-license-evidence",
                    "field": "L",
                    "value": license_raw,
                    "evidence_profile": custom_profile,
                    "license_files": custom_evidence["license_files"],
                    "source_references": custom_evidence["source_references"],
                }
                package["license_files"] = custom_evidence["license_files"]
                package["custom_license_evidence"] = {
                    "profile": custom_profile,
                    "meaning": custom_evidence["meaning"],
                    "license_components": custom_evidence["license_components"],
                    "valid": custom_evidence["valid"],
                    "license_files": custom_evidence["license_files"],
                    "source_references": custom_evidence["source_references"],
                }
            else:
                package["license_metadata"] = {
                    "kind": "apk-installed-db",
                    "field": "L",
                    "value": license_raw,
                }
            package["source_reference"] = (
                upstream_url.strip() if valid_http_url(upstream_url) else None
            )

        self.alpine_packages = packages
        self.alpine_by_name = {package["name"]: package for package in packages}
        self.alpine_release_text = self.read_text("etc/alpine-release")
        custom_profiles = {
            profile_name: self.custom_license_evidence[profile_name]
            for profile_name in sorted(
                {
                    package.get("custom_license_evidence", {}).get("profile")
                    for package in packages
                }
                - {None}
            )
            if profile_name in self.custom_license_evidence
        }
        alpine_license_files = sorted(
            {
                path
                for package in packages
                for path in package.get("license_files", [])
            }
        )
        alpine_source_references = sorted(
            {
                reference
                for profile in custom_profiles.values()
                for reference in profile["source_references"]
            }
        )
        self.components["alpine-packages"] = {
            "present": bool(packages),
            "details": {
                "package_count": len(packages),
                "installed_db": "/lib/apk/db/installed",
                "custom_license_evidence": custom_profiles,
            },
            "license_metadata": [
                {
                    "kind": "apk-installed-db",
                    "path": "/lib/apk/db/installed",
                    "package_count": len(packages),
                }
            ]
            if packages
            else [],
            "license_files": alpine_license_files,
            "source_references": alpine_source_references,
        }

        if self.alpine_release_text is None:
            self.issue(
                "alpine-base",
                "missing_alpine_release",
                "/etc/alpine-release is missing",
            )
        elif not self.alpine_release_text.strip().startswith(
            self.args.alpine_branch + "."
        ):
            self.issue(
                "alpine-base",
                "unexpected_alpine_release",
                f"/etc/alpine-release {self.alpine_release_text.strip()!r} does not match "
                f"Alpine branch {self.args.alpine_branch}",
            )

        def require_packages(
            component: str,
            names: list[str],
            allowed_substrings: tuple[str, ...] | None,
            aports_paths: list[tuple[str, str]],
            extra_details: dict[str, Any] | None = None,
            same_version: bool = False,
        ) -> None:
            found = []
            for name in names:
                package = self.alpine_by_name.get(name)
                if package is None:
                    self.issue(
                        component,
                        "missing_required_package",
                        f"Required Alpine package {name} is not installed",
                    )
                    continue
                found.append(package)
                if not package["license_valid"]:
                    self.issue(
                        component,
                        "missing_license_metadata",
                        f"Required Alpine package {name} lacks recognized license metadata",
                    )
                elif allowed_substrings and not any(
                    token.lower() in package["license_expression"].lower()
                    for token in allowed_substrings
                ):
                    self.issue(
                        component,
                        "unexpected_license",
                        f"Alpine package {name} license {package['license_expression']!r} "
                        f"does not contain one of {list(allowed_substrings)}",
                    )
                if not package["source_valid"]:
                    self.issue(
                        component,
                        "missing_source_reference",
                        f"Required Alpine package {name} lacks a source reference",
                    )
            if (
                same_version
                and len(found) == len(names)
                and len({pkg["version"] for pkg in found}) > 1
            ):
                self.issue(
                    component,
                    "version_mismatch",
                    f"Required packages {names} have differing versions: "
                    + ", ".join(f"{pkg['name']}={pkg['version']}" for pkg in found),
                )
            references = []
            for repo, origin in aports_paths:
                references.append(self.alpine_aports_url(repo, origin))
            for package in found:
                if package["source_valid"]:
                    references.append(package["source_reference"])
            details = {
                "packages": [
                    {
                        "name": package["name"],
                        "version": package["version"],
                        "license": package["license_expression"],
                        "source_reference": package["source_reference"],
                    }
                    for package in found
                ],
                "source_references": sorted(set(ref for ref in references if ref)),
            }
            if extra_details:
                details.update(extra_details)
            self.components[component] = {
                "present": bool(found),
                "details": details,
                "license_metadata": [
                    package["license_metadata"] for package in found
                ],
                "source_references": details["source_references"],
                "license_files": [],
            }

        require_packages(
            "alpine-base",
            ["alpine-baselayout", "alpine-release", "apk-tools", "musl"],
            None,
            [
                ("main", "alpine-baselayout"),
                ("main", "alpine-base"),
                ("main", "apk-tools"),
                ("main", "musl"),
            ],
            {"alpine_release": (self.alpine_release_text or "").strip()},
        )
        require_packages(
            "busybox",
            ["busybox"],
            ("GPL-2.0", "GPL-3.0"),
            [("main", "busybox")],
        )
        require_packages(
            "openssl",
            ["libcrypto3", "libssl3"],
            ("Apache-2.0", "OpenSSL"),
            [("main", "openssl")],
            same_version=True,
        )
        require_packages(
            "ffmpeg",
            ["ffmpeg", "ffmpeg-libs"],
            ("GPL", "LGPL"),
            [("community", "ffmpeg")],
            same_version=True,
        )

    def analyze_node(self) -> None:
        license_record = self.collect_file("usr/local/LICENSE", "node-runtime-license")
        details: dict[str, Any] = {
            "version_pin": self.args.node_version,
            "source_references": [
                f"https://nodejs.org/dist/v{self.args.node_version}/",
                f"https://github.com/nodejs/node/tree/v{self.args.node_version}",
            ],
            "license_files": [],
        }
        if license_record is None:
            self.issue(
                "node-runtime",
                "missing_license_text",
                "/usr/local/LICENSE is missing",
            )
        elif not license_record["text_nonempty"]:
            self.issue(
                "node-runtime",
                "empty_license_text",
                "/usr/local/LICENSE is empty",
            )
        else:
            details["license_files"].append(license_record["rootfs_path"])
            details["license_sha256"] = license_record["sha256"]
            details["license_size"] = license_record["size"]
        for optional in (
            "usr/local/lib/node_modules/npm/LICENSE",
            "usr/local/lib/node_modules/corepack/LICENSE.md",
            "opt/yarn-v1.22.22/LICENSE",
        ):
            record = self.collect_file(optional, "node-bundled-license")
            if record is not None and record["text_nonempty"]:
                details.setdefault("bundled_license_files", []).append(
                    record["rootfs_path"]
                )
        self.node_details = details
        self.components["node-runtime"] = {
            "present": license_record is not None,
            "details": details,
            "license_metadata": [
                {
                    "kind": "bundled-license-text",
                    "path": "/usr/local/LICENSE",
                    "version_pin": self.args.node_version,
                }
            ]
            if license_record is not None
            else [],
            "source_references": details["source_references"],
        }

    def analyze_fork(self) -> None:
        license_record = self.collect_file("opt/ring-mqtt/LICENSE", "fork-license")
        license_text = self.read_text("opt/ring-mqtt/LICENSE")
        if license_record is None:
            self.issue(
                "ring-mqtt-fork",
                "missing_license_text",
                "/opt/ring-mqtt/LICENSE is missing",
            )
        elif not license_text or "MIT License" not in license_text:
            self.issue(
                "ring-mqtt-fork",
                "invalid_license_text",
                "/opt/ring-mqtt/LICENSE does not contain the MIT license text",
            )
        elif "Copyright (c) 2022 tsightler" not in license_text:
            self.issue(
                "ring-mqtt-fork",
                "missing_upstream_copyright",
                "/opt/ring-mqtt/LICENSE lacks the upstream copyright line",
            )

        package_record = self.collect_file(
            "opt/ring-mqtt/package.json", "fork-package-json"
        )
        package_json: dict[str, Any] | None = None
        if package_record is None:
            self.issue(
                "ring-mqtt-fork",
                "missing_package_json",
                "/opt/ring-mqtt/package.json is missing",
            )
        else:
            package_text = self.read_text("opt/ring-mqtt/package.json")
            try:
                package_json = json.loads(package_text or "")
            except ValueError as error:
                self.issue(
                    "ring-mqtt-fork",
                    "invalid_package_json",
                    f"/opt/ring-mqtt/package.json is invalid JSON: {error}",
                )
        if isinstance(package_json, dict):
            self.fork_root_package = package_json
            if package_json.get("name") != "ring-mqtt":
                self.issue(
                    "ring-mqtt-fork",
                    "unexpected_package_name",
                    f"Expected fork package name ring-mqtt, got {package_json.get('name')!r}",
                )
            if normalize_license(package_json.get("license")) != "MIT":
                self.issue(
                    "ring-mqtt-fork",
                    "missing_license_metadata",
                    f"Fork package.json must declare MIT, got {package_json.get('license')!r}",
                )

        revision_record = self.collect_file(
            "opt/ring-mqtt/fork-revision", "fork-source-pin"
        )
        archive_record = self.collect_file(
            "opt/ring-mqtt/fork-source-sha256", "fork-source-pin"
        )
        revision_text = self.read_text("opt/ring-mqtt/fork-revision")
        archive_text = self.read_text("opt/ring-mqtt/fork-source-sha256")
        if revision_record is None:
            self.issue(
                "ring-mqtt-fork",
                "missing_fork_revision",
                "/opt/ring-mqtt/fork-revision is missing",
            )
        elif (revision_text or "").strip() != self.args.fork_revision:
            self.issue(
                "ring-mqtt-fork",
                "fork_revision_mismatch",
                f"fork-revision {(revision_text or '').strip()!r} does not match "
                f"expected {self.args.fork_revision}",
            )
        if archive_record is None:
            self.issue(
                "ring-mqtt-fork",
                "missing_fork_archive_sha256",
                "/opt/ring-mqtt/fork-source-sha256 is missing",
            )
        elif (archive_text or "").strip() != self.args.fork_source_sha256:
            self.issue(
                "ring-mqtt-fork",
                "fork_archive_sha256_mismatch",
                f"fork-source-sha256 {(archive_text or '').strip()!r} does not match "
                f"expected {self.args.fork_source_sha256}",
            )

        source_refs = [
            f"https://github.com/micschr0/ring-mqtt/tree/{self.args.fork_revision}",
            f"https://github.com/micschr0/ring-mqtt/archive/{self.args.fork_revision}.tar.gz",
        ]
        details = {
            "package": {
                "name": (package_json or {}).get("name"),
                "version": (package_json or {}).get("version"),
                "license": (package_json or {}).get("license"),
            }
            if package_json is not None
            else None,
            "fork_revision": (revision_text or "").strip() if revision_text is not None else None,
            "fork_source_sha256": (archive_text or "").strip() if archive_text is not None else None,
            "expected_fork_revision": self.args.fork_revision,
            "expected_fork_source_sha256": self.args.fork_source_sha256,
            "license_files": [license_record["rootfs_path"]]
            if license_record is not None
            else [],
            "source_references": source_refs,
        }
        self.components["ring-mqtt-fork"] = {
            "present": license_record is not None and package_record is not None,
            "details": details,
            "license_metadata": [
                {
                    "kind": "license-text",
                    "path": "/opt/ring-mqtt/LICENSE",
                    "spdx": "MIT",
                },
                {
                    "kind": "package-json",
                    "path": "/opt/ring-mqtt/package.json",
                    "license": (package_json or {}).get("license"),
                },
            ]
            if package_json is not None
            else [],
            "source_references": source_refs,
            "license_files": details["license_files"],
        }

    def iter_npm_packages(self, relative_dir: str) -> list[tuple[str, str]]:
        base = resolve_in_root(self.root, relative_dir)
        if base is None or not base.is_dir():
            return []
        result: list[tuple[str, str]] = []

        def visit(directory: Path, prefix: str) -> None:
            try:
                entries = sorted(directory.iterdir(), key=lambda item: item.name)
            except OSError:
                return
            for entry in entries:
                if entry.is_symlink() or not entry.is_dir() or entry.name.startswith("."):
                    continue
                if entry.name.startswith("@"):
                    try:
                        scoped_entries = sorted(entry.iterdir(), key=lambda item: item.name)
                    except OSError:
                        continue
                    for scoped in scoped_entries:
                        if scoped.is_symlink() or not scoped.is_dir() or scoped.name.startswith("."):
                            continue
                        relative = f"{prefix}/{entry.name}/{scoped.name}"
                        result.append((relative, f"{entry.name}/{scoped.name}"))
                        nested = scoped / "node_modules"
                        if nested.is_dir() and not nested.is_symlink():
                            visit(nested, relative + "/node_modules")
                else:
                    relative = f"{prefix}/{entry.name}"
                    result.append((relative, entry.name))
                    nested = entry / "node_modules"
                    if nested.is_dir() and not nested.is_symlink():
                        visit(nested, relative + "/node_modules")

        visit(base, normalize_root_relative(relative_dir))
        return result

    def analyze_npm(self) -> None:
        root = resolve_in_root(self.root, "opt/ring-mqtt/node_modules")
        package_entries: list[dict[str, Any]] = []
        package_names: set[str] = set()
        root_dependencies: dict[str, Any] = {}
        if isinstance(self.fork_root_package, dict) and isinstance(
            self.fork_root_package.get("dependencies"), dict
        ):
            root_dependencies = self.fork_root_package["dependencies"]
        if root is None or not root.is_dir():
            self.issue(
                "ring-mqtt-npm-production-deps",
                "missing_node_modules",
                "/opt/ring-mqtt/node_modules is missing",
            )
        else:
            for relative_dir, _folder_name in self.iter_npm_packages(
                "opt/ring-mqtt/node_modules"
            ):
                package_json_rel = f"{relative_dir}/package.json"
                package_json_value: dict[str, Any] | None = None
                raw_text = self.read_text(package_json_rel)
                if raw_text is None:
                    self.issue(
                        "ring-mqtt-npm-production-deps",
                        "missing_npm_package_json",
                        f"/{package_json_rel} is missing",
                    )
                else:
                    try:
                        parsed = json.loads(raw_text)
                    except ValueError as error:
                        self.issue(
                            "ring-mqtt-npm-production-deps",
                            "invalid_npm_package_json",
                            f"/{package_json_rel} is invalid JSON: {error}",
                        )
                    else:
                        if isinstance(parsed, dict):
                            package_json_value = parsed
                        else:
                            self.issue(
                                "ring-mqtt-npm-production-deps",
                                "invalid_npm_package_json",
                                f"/{package_json_rel} is not a JSON object",
                            )
                name = (
                    package_json_value.get("name")
                    if isinstance(package_json_value, dict)
                    else None
                ) or relative_dir.rsplit("/node_modules/", 1)[-1]
                version = (
                    package_json_value.get("version")
                    if isinstance(package_json_value, dict)
                    else None
                )
                raw_license = (
                    package_license_value(package_json_value)
                    if isinstance(package_json_value, dict)
                    else None
                )
                normalized_license = normalize_license(raw_license)
                see_license_pointer = bool(
                    isinstance(raw_license, str)
                    and raw_license.strip().lower().startswith("see license in ")
                )
                fatal_license_metadata = bool(
                    raw_license is not None
                    and normalized_license is None
                    and not see_license_pointer
                )
                license_files: list[str] = []
                nonempty_license_file = False
                package_prefix = relative_dir + "/"
                for candidate in self.walk_files(relative_dir):
                    if not candidate.startswith(package_prefix):
                        continue
                    remainder = candidate[len(package_prefix) :]
                    # Nested node_modules are verified as separate packages.
                    if "/node_modules/" in "/" + remainder or remainder.startswith(
                        "node_modules/"
                    ):
                        continue
                    if not LICENSE_FILE_RE.match(posixpath.basename(candidate)):
                        continue
                    record = self.collect_file(candidate, "npm-license")
                    if record is None:
                        continue
                    license_files.append(record["rootfs_path"])
                    if record["text_nonempty"]:
                        nonempty_license_file = True
                if not name or not isinstance(version, str) or not version.strip():
                    self.issue(
                        "ring-mqtt-npm-production-deps",
                        "missing_npm_identity",
                        f"/{package_json_rel} lacks name or version",
                    )
                if fatal_license_metadata:
                    self.issue(
                        "ring-mqtt-npm-production-deps",
                        "unrecognized_license_metadata",
                        f"/{package_json_rel} has unrecognized license metadata {raw_license!r}",
                    )
                if not nonempty_license_file and not normalized_license:
                    self.issue(
                        "ring-mqtt-npm-production-deps",
                        "missing_npm_license",
                        f"npm package {name}@{version} lacks license text and recognized metadata",
                    )
                elif see_license_pointer and not nonempty_license_file:
                    self.issue(
                        "ring-mqtt-npm-production-deps",
                        "missing_referenced_license_file",
                        f"npm package {name}@{version} points to a license file that is absent",
                    )
                source_references = []
                if isinstance(name, str) and isinstance(version, str) and name and version:
                    source_references.append(
                        f"https://registry.npmjs.org/{name}/{version}"
                    )
                repository_url = (
                    package_repository_url(package_json_value)
                    if isinstance(package_json_value, dict)
                    else None
                )
                if repository_url:
                    source_references.append(repository_url)
                if not source_references:
                    self.issue(
                        "ring-mqtt-npm-production-deps",
                        "missing_npm_source_reference",
                        f"/{package_json_rel} lacks package identity for a source reference",
                    )
                record = {
                    "name": name,
                    "version": version,
                    "path": "/" + relative_dir,
                    "license_metadata": raw_license,
                    "license_expression": normalized_license,
                    "license_kind": "license-text+metadata"
                    if nonempty_license_file and normalized_license
                    else ("license-text" if nonempty_license_file else "package-json-metadata"),
                    "license_files": sorted(license_files),
                    "source_references": source_references,
                }
                package_entries.append(record)
                if isinstance(name, str):
                    package_names.add(name)

        direct_missing = []
        for dependency in sorted(root_dependencies):
            if dependency not in package_names:
                direct_missing.append(dependency)
                self.issue(
                    "ring-mqtt-npm-production-deps",
                    "missing_direct_dependency",
                    f"Direct production dependency {dependency} is not installed",
                )
        if root is not None and root.is_dir() and not package_entries:
            self.issue(
                "ring-mqtt-npm-production-deps",
                "empty_node_modules",
                "/opt/ring-mqtt/node_modules contains no packages",
            )
        self.npm_packages = sorted(package_entries, key=lambda item: (str(item["name"]), str(item["version"])))
        self.components["ring-mqtt-npm-production-deps"] = {
            "present": bool(package_entries),
            "details": {
                "package_count": len(package_entries),
                "direct_dependencies": sorted(root_dependencies),
                "missing_direct_dependencies": direct_missing,
                "root_package": {
                    "name": (self.fork_root_package or {}).get("name"),
                    "version": (self.fork_root_package or {}).get("version"),
                    "license": (self.fork_root_package or {}).get("license"),
                },
            },
            "license_metadata": [
                {"kind": "package-json-metadata-or-license-text", "count": len(package_entries)}
            ]
            if package_entries
            else [],
            "source_references": sorted(
                {
                    reference
                    for package in package_entries
                    for reference in package["source_references"]
                }
            ),
        }

    def analyze_go(self) -> None:
        binary_rel = "opt/ring-mqtt/ringstream/ringstream"
        binary_path = resolve_in_root(self.root, binary_rel)
        binary_present = False
        if binary_path is None or not binary_path.is_file():
            self.issue(
                "ringstream-go",
                "missing_ringstream_binary",
                "/opt/ring-mqtt/ringstream/ringstream is missing",
            )
        else:
            mode = binary_path.stat().st_mode
            digest, size = sha256_file(binary_path)
            binary_present = size > 0
            if size == 0:
                self.issue(
                    "ringstream-go",
                    "empty_ringstream_binary",
                    "/opt/ring-mqtt/ringstream/ringstream is empty",
                )
            if not mode & 0o111:
                self.issue(
                    "ringstream-go",
                    "non_executable_ringstream_binary",
                    "/opt/ring-mqtt/ringstream/ringstream has no executable permission",
                )
            self.go_binary = {
                "path": "/" + binary_rel,
                "sha256": digest,
                "size": size,
                "executable": bool(mode & 0o111),
            }

        toolchain_files = {
            "license": self.collect_file(
                "usr/share/licenses/ringstream/toolchain/LICENSE",
                "go-toolchain-license",
            ),
            "patents": self.collect_file(
                "usr/share/licenses/ringstream/toolchain/PATENTS",
                "go-toolchain-license",
            ),
        }
        toolchain_details = {
            "version_pin": self.args.go_version,
            "source_references": [
                f"https://go.dev/dl/go{self.args.go_version}.src.tar.gz",
                f"https://github.com/golang/go/tree/go{self.args.go_version}",
            ],
            "license_files": [],
        }
        for label, relative in (
            ("license", "usr/share/licenses/ringstream/toolchain/LICENSE"),
            ("patents", "usr/share/licenses/ringstream/toolchain/PATENTS"),
        ):
            record = toolchain_files[label]
            if record is None:
                self.issue(
                    "ringstream-go",
                    "missing_go_toolchain_license",
                    f"/{relative} is missing",
                )
            elif not record["text_nonempty"]:
                self.issue(
                    "ringstream-go",
                    "empty_go_toolchain_license",
                    f"/{relative} is empty",
                )
            else:
                toolchain_details["license_files"].append(record["rootfs_path"])
        self.go_toolchain = toolchain_details

        license_root_rel = "usr/share/licenses/ringstream"
        license_root = resolve_in_root(self.root, license_root_rel)
        module_files: dict[tuple[str, str], list[str]] = {}
        if license_root is None or not license_root.is_dir():
            self.issue(
                "ringstream-go",
                "missing_go_license_directory",
                "/usr/share/licenses/ringstream is missing",
            )
        else:
            for candidate in self.walk_files(license_root_rel):
                relative_inside = candidate[len(license_root_rel) + 1 :]
                if relative_inside.startswith("toolchain/"):
                    continue
                parts = relative_inside.split("/")
                index = next((i for i, part in enumerate(parts) if "@" in part), None)
                if index is None:
                    self.issue(
                        "ringstream-go",
                        "invalid_go_license_path",
                        f"Go license file is outside toolchain or module@version directory: /{candidate}",
                    )
                    continue
                module_part = parts[index]
                module_name_part, separator, version = module_part.partition("@")
                if not separator or not module_name_part or not version:
                    self.issue(
                        "ringstream-go",
                        "invalid_go_license_path",
                        f"Malformed Go module directory in /{candidate}",
                    )
                    continue
                module = "/".join(parts[:index] + [module_name_part])
                record = self.collect_file(candidate, "go-module-license")
                if record is None:
                    continue
                module_files.setdefault((module, version), []).append(candidate)

        modules: list[dict[str, Any]] = []
        for (module, version), files in sorted(module_files.items()):
            collected_files = [self.collected[rel] for rel in files if rel in self.collected]
            if not collected_files:
                continue
            nonempty = any(record["text_nonempty"] for record in collected_files)
            if not nonempty:
                self.issue(
                    "ringstream-go",
                    "empty_go_module_license",
                    f"Go module {module}@{version} has only empty license files",
                )
            if not re.fullmatch(r"[A-Za-z0-9._/\-]+", module) or not re.fullmatch(
                r"v[0-9][A-Za-z0-9.+\-]*", version
            ):
                self.issue(
                    "ringstream-go",
                    "invalid_go_module_identity",
                    f"Invalid Go module identity {module}@{version}",
                )
            escaped = escape_go_module(module)
            source_references = [
                f"https://proxy.golang.org/{escaped}/@v/{version}.zip",
                f"https://pkg.go.dev/{module}@{version}",
            ]
            modules.append(
                {
                    "module": module,
                    "version": version,
                    "license_files": sorted(record["rootfs_path"] for record in collected_files),
                    "source_references": source_references,
                }
            )
        if not modules and license_root is not None and license_root.is_dir():
            self.issue(
                "ringstream-go",
                "missing_go_module_licenses",
                "/usr/share/licenses/ringstream contains no module license directories",
            )
        present_modules = {module["module"] for module in modules}
        for required_module in REQUIRED_GO_MODULE_ROOTS:
            if required_module not in present_modules:
                self.issue(
                    "ringstream-go",
                    "missing_required_go_module",
                    f"Required Go module {required_module} has no collected license notice",
                )
        self.go_modules = modules
        source_references = list(toolchain_details["source_references"])
        for module in modules:
            source_references.extend(module["source_references"])
        self.components["ringstream-go"] = {
            "present": binary_present,
            "details": {
                "binary": self.go_binary,
                "toolchain": toolchain_details,
                "modules": modules,
                "module_count": len(modules),
            },
            "license_metadata": [
                {
                    "kind": "go-toolchain-and-module-notices",
                    "path": "/usr/share/licenses/ringstream",
                }
            ],
            "source_references": source_references,
            "license_files": toolchain_details["license_files"]
            + [
                path
                for module in modules
                for path in module["license_files"]
            ],
        }

    def analyze_repository(self) -> None:
        component = "repository-notices"
        rav1e_evidence = self.ensure_custom_license_evidence("rav1e")
        license_record = self.collect_repository_file(
            REPOSITORY_LICENSE_PATH, "repository-license"
        )
        apache_record = self.collect_repository_file(
            REPOSITORY_APACHE_PATH, "repository-apache-license"
        )
        rav1e_record = self.custom_license_records.get("rav1e", {}).get(
            REPOSITORY_RAV1E_LICENSE_PATH
        )
        rav1e_notice: dict[str, Any] = {
            "path": "/" + REPOSITORY_RAV1E_LICENSE_PATH,
            "archive_path": "repository/" + REPOSITORY_RAV1E_LICENSE_PATH,
            "version": REPOSITORY_RAV1E_VERSION,
            "spdx": "BSD-2-Clause",
            "attribution": REPOSITORY_RAV1E_ATTRIBUTION,
            "source_url": REPOSITORY_RAV1E_SOURCE_URL,
            "project_url": REPOSITORY_RAV1E_PROJECT_URL,
            "expected_sha256": REPOSITORY_RAV1E_LICENSE_SHA256,
        }
        rav1e_entry = next(
            (
                entry
                for entry in rav1e_evidence["files"]
                if entry["kind"] == "repository"
            ),
            None,
        )
        if rav1e_entry is not None:
            rav1e_notice.update(
                {
                    key: rav1e_entry[key]
                    for key in (
                        "present",
                        "content_valid",
                        "sha256",
                        "expected_sha256",
                        "size",
                        "missing_markers",
                    )
                    if key in rav1e_entry
                }
            )
        details: dict[str, Any] = {
            "license_files": [],
            "archive_files": [],
            "required_upstream_copyright": REPOSITORY_UPSTREAM_COPYRIGHT,
            "required_own_copyright": REPOSITORY_OWN_COPYRIGHT,
            "mit_license": REPOSITORY_LICENSE_PATH,
            "apache_license": REPOSITORY_APACHE_PATH,
            "rav1e_notice": rav1e_notice,
        }
        if license_record is None:
            self.issue(
                component,
                "missing_repository_license",
                f"Repository {REPOSITORY_LICENSE_PATH} is missing",
            )
        else:
            details["license_files"].append(license_record["repository_path"])
            details["archive_files"].append(license_record["archive_path"])
            details["license_sha256"] = license_record["sha256"]
            details["license_size"] = license_record["size"]
            license_text = self.repository_bytes[license_record["archive_path"]].decode(
                "utf-8", errors="replace"
            )
            if not license_record["text_nonempty"]:
                self.issue(
                    component,
                    "invalid_repository_license",
                    f"Repository {REPOSITORY_LICENSE_PATH} is empty",
                )
            else:
                if "MIT License" not in license_text:
                    self.issue(
                        component,
                        "invalid_repository_license",
                        f"Repository {REPOSITORY_LICENSE_PATH} does not contain the MIT license text",
                    )
                if REPOSITORY_UPSTREAM_COPYRIGHT not in license_text:
                    self.issue(
                        component,
                        "missing_repository_upstream_copyright",
                        f"Repository {REPOSITORY_LICENSE_PATH} lacks the upstream MIT copyright line",
                    )
                if REPOSITORY_OWN_COPYRIGHT not in license_text:
                    self.issue(
                        component,
                        "missing_repository_own_copyright",
                        f"Repository {REPOSITORY_LICENSE_PATH} lacks the own contribution copyright line",
                    )
        if apache_record is None:
            self.issue(
                component,
                "missing_repository_apache_license",
                f"Repository {REPOSITORY_APACHE_PATH} is missing",
            )
        else:
            details["license_files"].append(apache_record["repository_path"])
            details["archive_files"].append(apache_record["archive_path"])
            details["apache_license_sha256"] = apache_record["sha256"]
            details["apache_license_size"] = apache_record["size"]
            apache_text = self.repository_bytes[apache_record["archive_path"]].decode(
                "utf-8", errors="replace"
            )
            if not apache_record["text_nonempty"]:
                self.issue(
                    component,
                    "invalid_repository_apache_license",
                    f"Repository {REPOSITORY_APACHE_PATH} is empty",
                )
            elif "Apache License" not in apache_text or "Version 2.0" not in apache_text:
                self.issue(
                    component,
                    "invalid_repository_apache_license",
                    f"Repository {REPOSITORY_APACHE_PATH} does not contain the Apache License 2.0 text",
                )
        if rav1e_record is not None:
            details["license_files"].append(rav1e_record["repository_path"])
            details["archive_files"].append(rav1e_record["archive_path"])
            details["rav1e_license_sha256"] = rav1e_record["sha256"]
            details["rav1e_license_size"] = rav1e_record["size"]
        details["files"] = [
            record
            for record in (license_record, apache_record, rav1e_record)
            if record is not None
        ]
        license_metadata = []
        if license_record is not None:
            license_metadata.append(
                {
                    "kind": "repository-license-text",
                    "path": license_record["repository_path"],
                    "spdx": "MIT",
                }
            )
        if apache_record is not None:
            license_metadata.append(
                {
                    "kind": "repository-license-text",
                    "path": apache_record["repository_path"],
                    "spdx": "Apache-2.0",
                }
            )
        if rav1e_record is not None:
            license_metadata.append(
                {
                    "kind": "repository-third-party-license-text",
                    "path": rav1e_record["repository_path"],
                    "spdx": "BSD-2-Clause",
                    "version": REPOSITORY_RAV1E_VERSION,
                    "attribution": REPOSITORY_RAV1E_ATTRIBUTION,
                    "source_url": REPOSITORY_RAV1E_SOURCE_URL,
                    "sha256": rav1e_record["sha256"],
                }
            )
        self.components[component] = {
            "present": license_record is not None
            and apache_record is not None
            and rav1e_record is not None,
            "details": details,
            "license_metadata": license_metadata,
            "source_references": [
                "https://github.com/micschr0/ring-mqtt-ha-app-test",
                REPOSITORY_RAV1E_PROJECT_URL,
                REPOSITORY_RAV1E_SOURCE_URL,
            ],
            "license_files": details["license_files"],
        }

    def collect_system_files(self) -> None:
        for relative in self.walk_files("usr/share/licenses"):
            self.collect_file(relative, "system-license")
        for relative in self.walk_files("usr/share/doc"):
            if LICENSE_FILE_RE.match(posixpath.basename(relative)):
                self.collect_file(relative, "system-doc-license")

    def collect_all(self) -> None:
        self.analyze_alpine()
        self.analyze_node()
        self.analyze_fork()
        self.analyze_npm()
        self.analyze_go()
        self.analyze_repository()
        self.collect_system_files()

    def build_manifest(self) -> dict[str, Any]:
        component_order = [
            "node-runtime",
            "alpine-base",
            "alpine-packages",
            "busybox",
            "openssl",
            "ffmpeg",
            "ring-mqtt-fork",
            "ring-mqtt-npm-production-deps",
            "ringstream-go",
            "repository-notices",
        ]
        required_components = []
        for component_id in component_order:
            entry = dict(self.components.get(component_id, {}))
            issues = [
                issue
                for issue in self.control_issues
                if issue["component"] == component_id
            ]
            present = bool(entry.get("present", False))
            status = "blocked" if issues or not present else "verified"
            required_components.append(
                {
                    "id": component_id,
                    "required": True,
                    "present": present,
                    "status": status,
                    "license_metadata": entry.get("license_metadata", []),
                    "license_files": entry.get("license_files", []),
                    "source_references": entry.get("source_references", []),
                    "details": entry.get("details", {}),
                    "issues": issues,
                }
            )
        blocking_issues = list(self.control_issues)
        collected_files = sorted(
            self.collected.values(), key=lambda item: item["rootfs_path"]
        )
        for record in collected_files:
            record["categories"] = sorted(record["categories"])
        manifest = {
            "schema": SCHEMA,
            "generated_at": utc_now(),
            "input": self.input_meta,
            "policy": {
                "platform": PLATFORM,
                "fork_revision": self.args.fork_revision,
                "fork_source_sha256": self.args.fork_source_sha256,
                "alpine_branch": self.args.alpine_branch,
                "node_version": self.args.node_version,
                "go_version": self.args.go_version,
                "distribution_rule": (
                    "All required components and license/source obligations must "
                    "verify before distribution; this evidence does not replace "
                    "legal review or separate release approval."
                ),
            },
            "status": "blocked" if blocking_issues else "pass",
            "distribution_ready": not blocking_issues,
            "summary": {
                "required_components": len(required_components),
                "verified_components": sum(
                    1
                    for component in required_components
                    if component["status"] == "verified"
                ),
                "blocked_components": sum(
                    1
                    for component in required_components
                    if component["status"] == "blocked"
                ),
                "alpine_packages": len(self.alpine_packages),
                "npm_packages": len(self.npm_packages),
                "go_modules": len(self.go_modules),
                "collected_files": len(collected_files),
                "blocking_issues": len(blocking_issues),
                "warnings": len(self.control_warnings),
            },
            "blocking_issues": blocking_issues,
            "warnings": self.control_warnings,
            "required_components": required_components,
            "node": self.node_details,
            "alpine": {
                "release": (self.alpine_release_text or "").strip() or None,
                "packages": self.alpine_packages,
                "package_count": len(self.alpine_packages),
            },
            "npm": {
                "root_package": {
                    "name": (self.fork_root_package or {}).get("name"),
                    "version": (self.fork_root_package or {}).get("version"),
                    "license": (self.fork_root_package or {}).get("license"),
                    "dependencies": (self.fork_root_package or {}).get("dependencies", {}),
                },
                "packages": self.npm_packages,
                "package_count": len(self.npm_packages),
            },
            "go": {
                "binary": self.go_binary,
                "toolchain": self.go_toolchain,
                "modules": self.go_modules,
                "module_count": len(self.go_modules),
            },
            "repository": self.components.get("repository-notices", {}).get(
                "details", {}
            ),
            "collected_files": collected_files,
            "collected_file_count": len(collected_files),
            "outputs": {
                "manifest": "license-manifest.json",
                "archive": "licenses-and-notices.tar.gz",
                "checksums": "SHA256SUMS",
            },
        }
        return manifest


def render_notice(manifest: dict[str, Any]) -> str:
    lines = [
        "Ring-MQTT Home Assistant app - license and notice summary",
        f"Generated: {manifest['generated_at']}",
        f"Status: {manifest['status']}",
        f"Distribution ready: {str(manifest['distribution_ready']).lower()}",
        "",
        "Required components:",
    ]
    for component in manifest["required_components"]:
        lines.append(
            f"- {component['id']}: {component['status']} (present={str(component['present']).lower()})"
        )
        for reference in component["source_references"][:8]:
            lines.append(f"    source: {reference}")
    lines.extend(["", "Node.js runtime:", json.dumps(manifest["node"], indent=2)])
    lines.extend(["", "Alpine packages (from /lib/apk/db/installed):"])
    for package in manifest["alpine"]["packages"]:
        lines.append(
            f"- {package['name']} {package['version']} | {package.get('license_expression')} "
            f"| {package.get('source_reference')}"
        )
    lines.extend(["", "npm production packages:"])
    for package in manifest["npm"]["packages"]:
        files = ", ".join(package["license_files"]) or "metadata-only (package.json)"
        lines.append(
            f"- {package['name']}@{package['version']} | license={package['license_metadata']!r} "
            f"| {files} | {package['source_references'][0] if package['source_references'] else ''}"
        )
    lines.extend(["", "Go ringstream notices:"])
    lines.append(json.dumps(manifest["go"], indent=2))
    alpine_component = next(
        (
            component
            for component in manifest["required_components"]
            if component["id"] == "alpine-packages"
        ),
        None,
    )
    custom_evidence = (
        alpine_component.get("details", {}).get("custom_license_evidence", {})
        if alpine_component is not None
        else {}
    )
    lines.extend(["", "Alpine custom-license evidence:"])
    if custom_evidence:
        for profile_name in sorted(custom_evidence):
            profile = custom_evidence[profile_name]
            lines.append(
                f"- {profile_name}: {profile['meaning']} | "
                f"valid={str(profile['valid']).lower()} | "
                f"files: {', '.join(profile['license_files']) or 'MISSING'}"
            )
            for reference in profile["source_references"]:
                lines.append(f"    source: {reference}")
    else:
        lines.append("- none")
    lines.extend(["", "Repository third-party notices:"])
    rav1e_notice = manifest.get("repository", {}).get("rav1e_notice")
    if isinstance(rav1e_notice, dict):
        lines.append(
            f"- {rav1e_notice.get('path')} | {rav1e_notice.get('spdx')} "
            f"v{rav1e_notice.get('version')} | {rav1e_notice.get('attribution')} | "
            f"{rav1e_notice.get('source_url')} | "
            f"content_valid={str(rav1e_notice.get('content_valid', False)).lower()}"
        )
    else:
        lines.append("- none")
    lines.extend(
        [
            "",
            "Blocking issues:",
            json.dumps(manifest["blocking_issues"], indent=2),
            "",
        ]
    )
    return "\n".join(lines)


def render_source_offers(manifest: dict[str, Any]) -> str:
    lines = [
        "# License evidence source references",
        "",
        "This file records the source references collected by test/collect-licenses.py.",
        "It is evidence metadata, not a legal opinion or a replacement for separate release approval.",
        "",
        "## Required components",
        "",
    ]
    for component in manifest["required_components"]:
        lines.append(f"### {component['id']}")
        lines.append("")
        lines.append(f"- Status: {component['status']}")
        for reference in component["source_references"]:
            lines.append(f"- Source: {reference}")
        lines.append("")
    lines.extend(["## Alpine packages", ""])
    for package in manifest["alpine"]["packages"]:
        lines.append(
            f"- `{package['name']}` {package['version']} — {package.get('license_expression')} — "
            f"{package.get('source_reference') or 'MISSING SOURCE REFERENCE'}"
        )
    lines.extend(["", "## npm production packages", ""])
    for package in manifest["npm"]["packages"]:
        references = ", ".join(package["source_references"])
        lines.append(
            f"- `{package['name']}`@{package['version']} — {package['license_metadata']!r} — "
            f"{references}"
        )
    lines.extend(["", "## Go helper", ""])
    for reference in manifest["go"]["toolchain"].get("source_references", []):
        lines.append(f"- Go toolchain source: {reference}")
    for module in manifest["go"]["modules"]:
        for reference in module["source_references"]:
            lines.append(
                f"- Go module {module['module']}@{module['version']}: {reference}"
            )
    lines.extend(["", ""])
    return "\n".join(lines)


def write_archive(path: Path, entries: dict[str, bytes]) -> None:
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for name in sorted(entries):
                    data = entries[name]
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mtime = 0
                    info.mode = 0o644
                    info.uid = 0
                    info.gid = 0
                    info.uname = ""
                    info.gname = ""
                    archive.addfile(info, io.BytesIO(data))


def write_outputs(
    output_dir: Path,
    manifest: dict[str, Any],
    collected_bytes: dict[str, bytes],
    apk_db_bytes: bytes | None,
    repository_bytes: dict[str, bytes],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_bytes = (
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")
    manifest_path = output_dir / "license-manifest.json"
    manifest_path.write_bytes(manifest_bytes)
    notice_bytes = render_notice(manifest).encode("utf-8")
    source_bytes = render_source_offers(manifest).encode("utf-8")
    entries: dict[str, bytes] = {
        "license-manifest.json": manifest_bytes,
        "NOTICE.txt": notice_bytes,
        "SOURCE-OFFERS.md": source_bytes,
        "metadata/npm-packages.json": (
            json.dumps(manifest["npm"]["packages"], indent=2, sort_keys=True) + "\n"
        ).encode("utf-8"),
        "metadata/go-modules.json": (
            json.dumps(manifest["go"]["modules"], indent=2, sort_keys=True) + "\n"
        ).encode("utf-8"),
        "metadata/ring-mqtt-package.json": (
            json.dumps(manifest["npm"]["root_package"], indent=2, sort_keys=True) + "\n"
        ).encode("utf-8"),
        "metadata/fork-pins.txt": (
            f"fork_revision={manifest['policy']['fork_revision']}\n"
            f"fork_source_sha256={manifest['policy']['fork_source_sha256']}\n"
        ).encode("utf-8"),
    }
    if apk_db_bytes is not None:
        entries["metadata/apk-db-installed"] = apk_db_bytes
    for relative, data in collected_bytes.items():
        entries["rootfs/" + relative] = data
    for archive_path, data in repository_bytes.items():
        entries[archive_path] = data
    archive_path = output_dir / "licenses-and-notices.tar.gz"
    write_archive(archive_path, entries)
    checksum_lines = []
    for name, path in (
        ("license-manifest.json", manifest_path),
        ("licenses-and-notices.tar.gz", archive_path),
    ):
        digest, _ = sha256_file(path)
        checksum_lines.append(f"{digest}  {name}\n")
    (output_dir / "SHA256SUMS").write_text(
        "".join(sorted(checksum_lines)), encoding="utf-8"
    )


def run(args: argparse.Namespace) -> int:
    if args.platform != PLATFORM:
        raise ValueError(f"only {PLATFORM} is supported, got {args.platform}")
    if not re.fullmatch(r"[0-9a-f]{40}", args.fork_revision):
        raise ValueError("--fork-revision must be 40 lowercase hexadecimal characters")
    if not re.fullmatch(r"[0-9a-f]{64}", args.fork_source_sha256):
        raise ValueError("--fork-source-sha256 must be 64 lowercase hexadecimal characters")
    output_dir = Path(args.output)
    if output_dir.exists() and not output_dir.is_dir():
        raise ValueError(f"output path exists and is not a directory: {output_dir}")

    if args.rootfs:
        root = Path(args.rootfs)
        if not root.is_dir():
            raise ValueError(f"rootfs directory does not exist: {root}")
        input_meta: dict[str, Any] = {"kind": "rootfs", "platform": args.platform}
        collector = EvidenceCollector(root, args, input_meta)
        collector.collect_all()
        manifest = collector.build_manifest()
        write_outputs(
            output_dir,
            manifest,
            collector.collected_bytes,
            collector.apk_db_bytes,
            collector.repository_bytes,
        )
    else:
        oci_path = Path(args.oci_tar)
        with tempfile.TemporaryDirectory(prefix="ring-mqtt-license-rootfs-") as temp:
            temporary_root = Path(temp)
            input_meta = extract_oci_archive(oci_path, args.platform, temporary_root)
            collector = EvidenceCollector(temporary_root, args, input_meta)
            collector.collect_all()
            manifest = collector.build_manifest()
            write_outputs(
                output_dir,
                manifest,
                collector.collected_bytes,
                collector.apk_db_bytes,
                collector.repository_bytes,
            )
    if manifest["distribution_ready"]:
        print(
            "PASS: license/notice evidence verified "
            f"({manifest['summary']['alpine_packages']} Alpine packages, "
            f"{manifest['summary']['npm_packages']} npm packages, "
            f"{manifest['summary']['go_modules']} Go modules, "
            f"{manifest['summary']['collected_files']} collected files)"
        )
        return 0
    print(
        f"FAIL: license/notice distribution blocked with "
        f"{len(manifest['blocking_issues'])} obligation issue(s):",
        file=sys.stderr,
    )
    for issue in manifest["blocking_issues"]:
        print(
            f"  - [{issue['component']}] {issue['code']}: {issue['message']}",
            file=sys.stderr,
        )
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect and verify license/notice evidence from an image rootfs or OCI archive."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--rootfs", help="Extracted image root filesystem directory")
    source.add_argument("--oci-tar", help="OCI image archive produced by BuildKit/buildx")
    parser.add_argument(
        "--output", required=True, help="Evidence output directory"
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Repository root containing LICENSE and LICENSES/Apache-2.0.txt",
    )
    parser.add_argument("--platform", default=PLATFORM, help=f"Target platform (only {PLATFORM})")
    parser.add_argument(
        "--fork-revision",
        default=DEFAULT_FORK_REVISION,
        help="Expected pinned Ring-MQTT fork commit",
    )
    parser.add_argument(
        "--fork-source-sha256",
        default=DEFAULT_FORK_SOURCE_SHA256,
        help="Expected SHA-256 of the raw Git fork source archive",
    )
    parser.add_argument(
        "--alpine-branch",
        default=DEFAULT_ALPINE_BRANCH,
        help="Expected Alpine branch used for source references",
    )
    parser.add_argument(
        "--go-version",
        default=DEFAULT_GO_VERSION,
        help="Pinned Go toolchain version used for source references",
    )
    parser.add_argument(
        "--node-version",
        default=DEFAULT_NODE_VERSION,
        help="Pinned Node.js runtime version used for source references",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError, tarfile.TarError, json.JSONDecodeError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
