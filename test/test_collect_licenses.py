#!/usr/bin/env python3
"""Synthetic fixtures for test/collect-licenses.py.

No network, Docker, Ring account or real image is required. The positive
fixture contains only synthetic license texts, package metadata and pins.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

MODULE = runpy.run_path(str(Path(__file__).with_name("collect-licenses.py")))
collect_main = MODULE["main"]

TEST_REVISION = "a" * 40
TEST_ARCHIVE_SHA256 = "b" * 64
TEST_PLATFORM = "linux/amd64"

APK_DB = """P:alpine-baselayout
V:3.8.0-r0
A:x86_64
L:GPL-2.0-only
o:alpine-baselayout
U:https://gitlab.alpinelinux.org/alpine/aports/-/tree/master/main/alpine-baselayout
c:1111111111111111111111111111111111111111

P:alpine-release
V:3.25.0-r0
A:x86_64
L:MIT
o:alpine-base
U:https://alpinelinux.org

P:apk-tools
V:3.0.11-r0
A:x86_64
L:GPL-2.0-only
o:apk-tools
U:https://gitlab.alpinelinux.org/alpine/apk-tools

P:musl
V:1.2.6-r7
A:x86_64
L:MIT
o:musl
U:https://musl.libc.org/

P:busybox
V:1.38.0-r9
A:x86_64
L:GPL-2.0-only
o:busybox
U:https://busybox.net/

P:libcrypto3
V:3.5.10-r0
A:x86_64
L:Apache-2.0
o:openssl
U:https://www.openssl.org/

P:libssl3
V:3.5.10-r0
A:x86_64
L:Apache-2.0
o:openssl
U:https://www.openssl.org/

P:ffmpeg
V:9.1-r0
A:x86_64
L:GPL-2.0-or-later AND LGPL-2.1-or-later
o:ffmpeg
U:https://ffmpeg.org/

P:ffmpeg-libs
V:9.1-r0
A:x86_64
L:GPL-2.0-or-later AND LGPL-2.1-or-later
o:ffmpeg
U:https://ffmpeg.org/

P:aom-doc
V:3.15.3-r0
A:noarch
L:BSD-2-Clause AND custom
o:aom
U:https://aomedia.org/

P:aom-libs
V:3.15.3-r0
A:x86_64
L:BSD-2-Clause AND custom
o:aom
U:https://aomedia.org/

P:rav1e-doc
V:0.8.1-r0
A:noarch
L:BSD-2-Clause custom
o:rav1e
U:https://github.com/xiph/rav1e

P:rav1e-libs
V:0.8.1-r0
A:x86_64
L:BSD-2-Clause custom
o:rav1e
U:https://github.com/xiph/rav1e
"""

FORK_LICENSE = """MIT License

Copyright (c) 2022 tsightler

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

REPO_LICENSE = FORK_LICENSE.replace(
    "Copyright (c) 2022 tsightler\n",
    "Copyright (c) 2022 tsightler\nCopyright (c) 2026 micschr0 contributors\n",
)

REPO_APACHE_LICENSE = """                                 Apache License
                           Version 2.0, January 2004
                        http://www.apache.org/licenses/

Synthetic repository Apache-2.0 notice for license evidence tests.
"""

RAV1E_LICENSE = """BSD 2-Clause License

Copyright (c) 2017-2023, the rav1e contributors
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.

* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""

AOM_DOC_LICENSE = """Copyright (c) 2016, Alliance for Open Media. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES.
"""

AOM_DOC_PATENTS = """Alliance for Open Media Patent License 1.0

1. License Terms.

1.1. Patent License. Synthetic AOM patent license notice for collector tests.
"""

RAV1E_DOC_PATENTS = """Alliance for Open Media Patent License 1.0

1. License Terms.

1.1. Patent License. Synthetic rav1e patent license notice for collector tests.
"""

GO_MODULES = {
    "github.com/google/uuid": "v1.6.0",
    "github.com/gorilla/websocket": "v1.5.3",
    "github.com/pion/interceptor": "v0.1.47",
    "github.com/pion/rtcp": "v1.2.17",
    "github.com/pion/rtp": "v1.10.5",
    "github.com/pion/webrtc/v4": "v4.2.19",
    "golang.org/x/sys": "v0.47.0",
}


def write_file(root: Path, relative: str, content: str | bytes, mode: int = 0o644) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.encode("utf-8")
    path.write_bytes(content)
    path.chmod(mode)
    return path


def write_json(root: Path, relative: str, value: object) -> Path:
    return write_file(root, relative, json.dumps(value, indent=2) + "\n")


def build_repo(root: Path) -> None:
    write_file(root, "LICENSE", REPO_LICENSE)
    write_file(root, "LICENSES/Apache-2.0.txt", REPO_APACHE_LICENSE)
    write_file(root, "LICENSES/rav1e-BSD-2-Clause.txt", RAV1E_LICENSE)


def build_rootfs(root: Path) -> None:
    write_file(root, "etc/alpine-release", "3.25.0\n")
    write_file(root, "lib/apk/db/installed", APK_DB)
    write_file(root, "usr/local/LICENSE", "Node.js synthetic license notice\n")
    write_file(root, "usr/local/lib/node_modules/npm/LICENSE", "npm synthetic license\n")
    write_file(root, "usr/share/doc/ffmpeg/copyright", "FFmpeg synthetic notice\n")
    write_file(root, "usr/share/doc/aom/LICENSE", AOM_DOC_LICENSE)
    write_file(root, "usr/share/doc/aom/PATENTS", AOM_DOC_PATENTS)
    write_file(root, "usr/share/doc/rav1e/PATENTS", RAV1E_DOC_PATENTS)
    write_file(
        root,
        "usr/share/licenses/ringstream/toolchain/LICENSE",
        "Go synthetic license notice\n",
    )
    write_file(
        root,
        "usr/share/licenses/ringstream/toolchain/PATENTS",
        "Go synthetic patent grant\n",
    )
    for module, version in GO_MODULES.items():
        write_file(
            root,
            f"usr/share/licenses/ringstream/{module}@{version}/LICENSE",
            f"{module} synthetic license text\n",
        )
    write_file(root, "opt/ring-mqtt/LICENSE", FORK_LICENSE)
    write_json(
        root,
        "opt/ring-mqtt/package.json",
        {
            "name": "ring-mqtt",
            "version": "6.0.0",
            "license": "MIT",
            "dependencies": {"demo-dep": "^1.0.0", "@scope/demo": "^2.0.0"},
        },
    )
    write_file(root, "opt/ring-mqtt/fork-revision", TEST_REVISION + "\n")
    write_file(root, "opt/ring-mqtt/fork-source-sha256", TEST_ARCHIVE_SHA256 + "\n")
    write_file(
        root,
        "opt/ring-mqtt/ringstream/ringstream",
        b"#!/bin/sh\nexit 0\n",
        mode=0o755,
    )
    write_json(
        root,
        "opt/ring-mqtt/node_modules/demo-dep/package.json",
        {"name": "demo-dep", "version": "1.0.0", "license": "MIT"},
    )
    write_file(
        root,
        "opt/ring-mqtt/node_modules/demo-dep/LICENSE",
        "demo-dep synthetic MIT license\n",
    )
    write_json(
        root,
        "opt/ring-mqtt/node_modules/demo-dep/node_modules/nested-dep/package.json",
        {"name": "nested-dep", "version": "3.0.0", "license": "ISC"},
    )
    write_file(
        root,
        "opt/ring-mqtt/node_modules/demo-dep/node_modules/nested-dep/LICENSE",
        "nested-dep synthetic ISC license\n",
    )
    write_json(
        root,
        "opt/ring-mqtt/node_modules/@scope/demo/package.json",
        {"name": "@scope/demo", "version": "2.0.0"},
    )
    write_file(
        root,
        "opt/ring-mqtt/node_modules/@scope/demo/LICENCE",
        "scoped synthetic license text\n",
    )
    write_json(
        root,
        "opt/ring-mqtt/node_modules/meta-only/package.json",
        {"name": "meta-only", "version": "4.0.0", "license": "BSD-3-Clause"},
    )


def add_oci_blob(
    archive: tarfile.TarFile, data: bytes, media_type: str
) -> dict[str, object]:
    digest = hashlib.sha256(data).hexdigest()
    info = tarfile.TarInfo(f"blobs/sha256/{digest}")
    info.size = len(data)
    info.mode = 0o644
    info.mtime = 0
    archive.addfile(info, io.BytesIO(data))
    return {
        "mediaType": media_type,
        "digest": f"sha256:{digest}",
        "size": len(data),
    }


def build_oci_archive(root: Path, output: Path, extra_member: str | None = None) -> str:
    uncompressed = io.BytesIO()
    with tarfile.open(fileobj=uncompressed, mode="w") as layer:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            data = path.read_bytes()
            info = tarfile.TarInfo(relative)
            info.size = len(data)
            info.mode = path.stat().st_mode & 0o777
            info.mtime = 0
            info.uid = 0
            info.gid = 0
            layer.addfile(info, io.BytesIO(data))
        if extra_member is not None:
            data = b"unexpected\n"
            info = tarfile.TarInfo(extra_member)
            info.size = len(data)
            layer.addfile(info, io.BytesIO(data))
    layer_raw = uncompressed.getvalue()
    layer_gzip = gzip.compress(layer_raw, mtime=0)

    config = {
        "architecture": "amd64",
        "os": "linux",
        "rootfs": {
            "type": "layers",
            "diff_ids": ["sha256:" + hashlib.sha256(layer_raw).hexdigest()],
        },
        "config": {
            "Labels": {
                "io.hass.type": "app",
                "io.hass.arch": "amd64",
                "io.hass.version": "2026.12.8",
            }
        },
    }
    config_bytes = json.dumps(config, sort_keys=True).encode()
    manifest_data_list: list[dict[str, object]] = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(output, mode="w") as archive:
        config_desc = add_oci_blob(
            archive, config_bytes, "application/vnd.oci.image.config.v1+json"
        )
        layer_desc = add_oci_blob(
            archive, layer_gzip, "application/vnd.oci.image.layer.v1.tar+gzip"
        )
        manifest = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": config_desc,
            "layers": [layer_desc],
        }
        manifest_bytes = json.dumps(manifest, sort_keys=True).encode()
        manifest_desc = add_oci_blob(
            archive, manifest_bytes, "application/vnd.oci.image.manifest.v1+json"
        )
        manifest_desc["platform"] = {"os": "linux", "architecture": "amd64"}
        manifest_data_list.append(manifest_desc)
        # An attestation descriptor must be ignored by the platform selector.
        attestation = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json", "config": config_desc, "layers": []}
        attestation_desc = add_oci_blob(
            archive,
            json.dumps(attestation, sort_keys=True).encode(),
            "application/vnd.oci.image.manifest.v1+json",
        )
        attestation_desc["platform"] = {"os": "unknown", "architecture": "unknown"}
        attestation_desc["annotations"] = {
            "vnd.docker.reference.type": "attestation-manifest",
            "vnd.docker.reference.digest": manifest_desc["digest"],
        }
        manifest_data_list.append(attestation_desc)
        index = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.index.v1+json",
            "manifests": manifest_data_list,
        }
        index_bytes = json.dumps(index, sort_keys=True).encode()
        info = tarfile.TarInfo("index.json")
        info.size = len(index_bytes)
        info.mode = 0o644
        info.mtime = 0
        archive.addfile(info, io.BytesIO(index_bytes))
    return hashlib.sha256(index_bytes).hexdigest()


def remove_apk_package(root: Path, name: str) -> None:
    path = root / "lib/apk/db/installed"
    paragraphs = path.read_text(encoding="utf-8").strip().split("\n\n")
    kept = [
        paragraph
        for paragraph in paragraphs
        if f"P:{name}\n" not in paragraph + "\n"
    ]
    path.write_text("\n\n".join(kept) + "\n", encoding="utf-8")


def run_collect(
    root: Path,
    output: Path,
    args: list[str] | None = None,
    repo_root: Path | None = None,
) -> tuple[int, str, str]:
    repo_root = repo_root or (root.parent / "repo")
    if args is None:
        options = [
            "--rootfs",
            str(root),
            "--repo-root",
            str(repo_root),
            "--output",
            str(output),
            "--fork-revision",
            TEST_REVISION,
            "--fork-source-sha256",
            TEST_ARCHIVE_SHA256,
        ]
    else:
        options = list(args)
        if "--repo-root" not in options:
            options += ["--repo-root", str(repo_root)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = collect_main(options)
    return code, stdout.getvalue(), stderr.getvalue()


class CollectLicensesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "rootfs"
        self.repo = self.base / "repo"
        build_rootfs(self.root)
        build_repo(self.repo)

    def fresh_case(self, name: str) -> tuple[Path, Path]:
        root = self.base / f"{name}-rootfs"
        shutil.copytree(self.root, root)
        return root, self.base / f"{name}-out"

    def load_manifest(self, output: Path) -> dict:
        return json.loads((output / "license-manifest.json").read_text(encoding="utf-8"))

    def assert_checksums(self, output: Path) -> None:
        sums = (output / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(sums), 2)
        seen = set()
        for line in sums:
            digest, name = line.split("  ", 1)
            self.assertEqual(digest, hashlib.sha256((output / name).read_bytes()).hexdigest())
            seen.add(name)
        self.assertEqual(seen, {"license-manifest.json", "licenses-and-notices.tar.gz"})

    def test_positive_rootfs_generates_manifest_archive_and_checksums(self) -> None:
        output = self.base / "positive-out"
        code, stdout, stderr = run_collect(self.root, output)
        self.assertEqual(code, 0, stderr)
        self.assertIn("PASS: license/notice evidence verified", stdout)
        self.assertEqual(stderr, "")
        manifest = self.load_manifest(output)
        self.assertEqual(manifest["status"], "pass")
        self.assertTrue(manifest["distribution_ready"])
        self.assertEqual(manifest["input"], {"kind": "rootfs", "platform": TEST_PLATFORM})
        self.assertEqual(manifest["blocking_issues"], [])
        components = {item["id"]: item for item in manifest["required_components"]}
        self.assertEqual(
            list(components),
            [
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
            ],
        )
        self.assertTrue(all(item["status"] == "verified" for item in components.values()))
        self.assertTrue(all(item["required"] for item in components.values()))
        repository = components["repository-notices"]
        self.assertEqual(
            repository["details"]["license_files"],
            [
                "/LICENSE",
                "/LICENSES/Apache-2.0.txt",
                "/LICENSES/rav1e-BSD-2-Clause.txt",
            ],
        )
        self.assertEqual(
            repository["details"]["archive_files"],
            [
                "repository/LICENSE",
                "repository/LICENSES/Apache-2.0.txt",
                "repository/LICENSES/rav1e-BSD-2-Clause.txt",
            ],
        )
        self.assertEqual(
            repository["details"]["required_upstream_copyright"],
            "Copyright (c) 2022 tsightler",
        )
        self.assertEqual(
            repository["details"]["required_own_copyright"],
            "Copyright (c) 2026 micschr0 contributors",
        )
        rav1e_notice = repository["details"]["rav1e_notice"]
        self.assertTrue(rav1e_notice["content_valid"])
        self.assertEqual(rav1e_notice["version"], "0.8.1")
        self.assertEqual(
            rav1e_notice["spdx"],
            "BSD-2-Clause",
        )
        self.assertEqual(
            rav1e_notice["attribution"],
            "Copyright (c) 2017-2023, the rav1e contributors",
        )
        self.assertEqual(
            rav1e_notice["source_url"],
            "https://raw.githubusercontent.com/xiph/rav1e/v0.8.1/LICENSE",
        )
        self.assertEqual(
            rav1e_notice["sha256"],
            "2dd0a109751e939dec3f80ddcfbc1ba91553f18c574399e85c159632182a2c0a",
        )
        self.assertEqual(manifest["repository"], repository["details"])
        self.assertEqual(manifest["summary"]["alpine_packages"], 13)
        self.assertEqual(manifest["alpine"]["release"], "3.25.0")
        alpine_packages = {
            package["name"]: package for package in manifest["alpine"]["packages"]
        }
        for name, expression, profile, required_files in (
            (
                "aom-libs",
                "BSD-2-Clause AND custom",
                "aom",
                [
                    "/usr/share/doc/aom/LICENSE",
                    "/usr/share/doc/aom/PATENTS",
                ],
            ),
            (
                "aom-doc",
                "BSD-2-Clause AND custom",
                "aom",
                [
                    "/usr/share/doc/aom/LICENSE",
                    "/usr/share/doc/aom/PATENTS",
                ],
            ),
            (
                "rav1e-libs",
                "BSD-2-Clause custom",
                "rav1e",
                [
                    "/usr/share/doc/rav1e/PATENTS",
                    "/LICENSES/rav1e-BSD-2-Clause.txt",
                ],
            ),
            (
                "rav1e-doc",
                "BSD-2-Clause custom",
                "rav1e",
                [
                    "/usr/share/doc/rav1e/PATENTS",
                    "/LICENSES/rav1e-BSD-2-Clause.txt",
                ],
            ),
        ):
            package = alpine_packages[name]
            self.assertTrue(package["license_valid"], name)
            self.assertEqual(package["license_expression"], expression, name)
            self.assertEqual(package["license_files"], required_files, name)
            self.assertEqual(
                package["custom_license_evidence"]["profile"], profile, name
            )
            self.assertTrue(package["custom_license_evidence"]["valid"], name)
        alpine_component = components["alpine-packages"]
        self.assertEqual(
            set(alpine_component["details"]["custom_license_evidence"]),
            {"aom", "rav1e"},
        )
        for profile in alpine_component["details"]["custom_license_evidence"].values():
            self.assertTrue(profile["valid"])
            self.assertTrue(profile["license_files"])
            self.assertTrue(profile["source_references"])
        self.assertTrue(
            {
                "/usr/share/doc/aom/LICENSE",
                "/usr/share/doc/aom/PATENTS",
                "/usr/share/doc/rav1e/PATENTS",
                "/LICENSES/rav1e-BSD-2-Clause.txt",
            }
            <= set(alpine_component["license_files"])
        )
        self.assertEqual(manifest["npm"]["package_count"], 4)
        self.assertEqual(manifest["go"]["module_count"], 7)
        npm_names = {package["name"] for package in manifest["npm"]["packages"]}
        self.assertEqual(npm_names, {"demo-dep", "@scope/demo", "nested-dep", "meta-only"})
        meta_only = next(
            package for package in manifest["npm"]["packages"] if package["name"] == "meta-only"
        )
        self.assertEqual(meta_only["license_kind"], "package-json-metadata")
        self.assertEqual(meta_only["license_files"], [])
        scoped = next(
            package for package in manifest["npm"]["packages"] if package["name"] == "@scope/demo"
        )
        self.assertEqual(scoped["license_kind"], "license-text")
        self.assertIn("/opt/ring-mqtt/node_modules/@scope/demo/LICENCE", scoped["license_files"])
        ffmpeg = components["ffmpeg"]
        self.assertEqual(
            {package["name"] for package in ffmpeg["details"]["packages"]},
            {"ffmpeg", "ffmpeg-libs"},
        )
        busybox = components["busybox"]
        self.assertEqual(busybox["details"]["packages"][0]["license"], "GPL-2.0-only")
        self.assertTrue(
            any(
                "gitlab.alpinelinux.org/alpine/aports" in reference
                for reference in busybox["source_references"]
            )
        )
        fork = components["ring-mqtt-fork"]
        self.assertEqual(
            fork["details"]["fork_revision"],
            TEST_REVISION,
        )
        self.assertEqual(
            fork["source_references"][0],
            f"https://github.com/micschr0/ring-mqtt/tree/{TEST_REVISION}",
        )
        collected_paths = {
            item["rootfs_path"] for item in manifest["collected_files"]
        }
        for expected in (
            "/opt/ring-mqtt/LICENSE",
            "/opt/ring-mqtt/package.json",
            "/opt/ring-mqtt/node_modules/demo-dep/LICENSE",
            "/opt/ring-mqtt/node_modules/@scope/demo/LICENCE",
            "/opt/ring-mqtt/node_modules/demo-dep/node_modules/nested-dep/LICENSE",
            "/usr/share/licenses/ringstream/toolchain/LICENSE",
            "/usr/share/licenses/ringstream/toolchain/PATENTS",
            "/usr/share/licenses/ringstream/github.com/gorilla/websocket@v1.5.3/LICENSE",
            "/usr/share/doc/ffmpeg/copyright",
            "/usr/share/doc/aom/LICENSE",
            "/usr/share/doc/aom/PATENTS",
            "/usr/share/doc/rav1e/PATENTS",
            "/usr/local/LICENSE",
        ):
            self.assertIn(expected, collected_paths)
        self.assertFalse(any("meta-only" in path for path in collected_paths))
        manifest_text = (output / "license-manifest.json").read_text(encoding="utf-8")
        self.assertNotIn(str(self.root), manifest_text)
        self.assertNotIn(str(self.repo), manifest_text)
        self.assertNotIn(str(self.base), manifest_text)
        self.assert_checksums(output)
        archive_path = output / "licenses-and-notices.tar.gz"
        with tarfile.open(archive_path, mode="r:gz") as archive:
            names = set(archive.getnames())
            self.assertTrue(
                {
                    "license-manifest.json",
                    "NOTICE.txt",
                    "SOURCE-OFFERS.md",
                    "metadata/apk-db-installed",
                    "metadata/npm-packages.json",
                    "metadata/go-modules.json",
                    "metadata/ring-mqtt-package.json",
                    "metadata/fork-pins.txt",
                    "rootfs/opt/ring-mqtt/LICENSE",
                    "rootfs/usr/share/licenses/ringstream/toolchain/LICENSE",
                    "rootfs/usr/share/doc/aom/LICENSE",
                    "rootfs/usr/share/doc/aom/PATENTS",
                    "rootfs/usr/share/doc/rav1e/PATENTS",
                    "rootfs/usr/local/LICENSE",
                    "repository/LICENSE",
                    "repository/LICENSES/Apache-2.0.txt",
                    "repository/LICENSES/rav1e-BSD-2-Clause.txt",
                }.issubset(names)
            )
            archived_manifest = archive.extractfile("license-manifest.json").read()
            self.assertEqual(
                archived_manifest, (output / "license-manifest.json").read_bytes()
            )
            self.assertEqual(
                archive.extractfile("repository/LICENSE").read(),
                (self.repo / "LICENSE").read_bytes(),
            )
            self.assertEqual(
                archive.extractfile("repository/LICENSES/Apache-2.0.txt").read(),
                (self.repo / "LICENSES/Apache-2.0.txt").read_bytes(),
            )
            self.assertEqual(
                archive.extractfile("repository/LICENSES/rav1e-BSD-2-Clause.txt").read(),
                (self.repo / "LICENSES/rav1e-BSD-2-Clause.txt").read_bytes(),
            )
            self.assertEqual(
                archive.extractfile("rootfs/usr/share/doc/aom/LICENSE").read(),
                AOM_DOC_LICENSE.encode("utf-8"),
            )
            self.assertEqual(
                archive.extractfile("rootfs/usr/share/doc/aom/PATENTS").read(),
                AOM_DOC_PATENTS.encode("utf-8"),
            )
            self.assertEqual(
                archive.extractfile("rootfs/usr/share/doc/rav1e/PATENTS").read(),
                RAV1E_DOC_PATENTS.encode("utf-8"),
            )
            notice = archive.extractfile("NOTICE.txt").read().decode("utf-8")
            self.assertIn("busybox 1.38.0-r9", notice)
            self.assertIn("demo-dep@1.0.0", notice)
            self.assertIn("Alpine custom-license evidence:", notice)
            self.assertIn(
                "LICENSES/rav1e-BSD-2-Clause.txt", notice
            )
            self.assertIn(
                "Copyright (c) 2017-2023, the rav1e contributors", notice
            )
            self.assertIn(
                "https://raw.githubusercontent.com/xiph/rav1e/v0.8.1/LICENSE",
                notice,
            )
            offers = archive.extractfile("SOURCE-OFFERS.md").read().decode("utf-8")
            self.assertIn("https://ffmpeg.org/", offers)
            self.assertIn("https://proxy.golang.org/github.com/gorilla/websocket/@v/v1.5.3.zip", offers)

    def test_positive_oci_archive_strips_attestation_and_reads_labels(self) -> None:
        output = self.base / "oci-out"
        oci = self.base / "image.oci.tar"
        index_sha = build_oci_archive(self.root, oci)
        args = [
            "--oci-tar",
            str(oci),
            "--platform",
            TEST_PLATFORM,
            "--output",
            str(output),
            "--fork-revision",
            TEST_REVISION,
            "--fork-source-sha256",
            TEST_ARCHIVE_SHA256,
        ]
        code, stdout, stderr = run_collect(self.root, output, args)
        self.assertEqual(code, 0, stderr)
        self.assertIn("PASS", stdout)
        manifest = self.load_manifest(output)
        self.assertEqual(manifest["status"], "pass")
        self.assertEqual(manifest["input"]["kind"], "oci-tar")
        self.assertEqual(manifest["input"]["oci_layout_index_sha256"], index_sha)
        self.assertEqual(manifest["input"]["labels"]["io.hass.arch"], "amd64")
        self.assertEqual(manifest["input"]["labels"]["io.hass.version"], "2026.12.8")
        self.assertEqual(manifest["summary"]["npm_packages"], 4)
        self.assertEqual(manifest["summary"]["go_modules"], 7)
        self.assert_checksums(output)

    def test_rejects_oci_path_traversal(self) -> None:
        output = self.base / "traversal-out"
        oci = self.base / "traversal.oci.tar"
        build_oci_archive(self.root, oci, extra_member="../escape.txt")
        args = [
            "--oci-tar",
            str(oci),
            "--output",
            str(output),
            "--fork-revision",
            TEST_REVISION,
            "--fork-source-sha256",
            TEST_ARCHIVE_SHA256,
        ]
        code, _stdout, stderr = run_collect(self.root, output, args)
        self.assertEqual(code, 1)
        self.assertIn("escapes root", stderr)
        self.assertFalse((self.base / "escape.txt").exists())

    def test_rejects_missing_required_components_and_licenses(self) -> None:
        cases = {
            "missing-alpine-db": lambda root: (root / "lib/apk/db/installed").unlink(),
            "missing-busybox": lambda root: remove_apk_package(root, "busybox"),
            "missing-ffmpeg-libs": lambda root: remove_apk_package(root, "ffmpeg-libs"),
            "missing-openssl": lambda root: remove_apk_package(root, "libssl3"),
            "missing-node-license": lambda root: (root / "usr/local/LICENSE").unlink(),
            "missing-fork-license": lambda root: (root / "opt/ring-mqtt/LICENSE").unlink(),
            "wrong-fork-revision": lambda root: (root / "opt/ring-mqtt/fork-revision").write_text(
                "c" * 40 + "\n", encoding="utf-8"
            ),
            "wrong-fork-archive-sha": lambda root: (
                root / "opt/ring-mqtt/fork-source-sha256"
            ).write_text("d" * 64 + "\n", encoding="utf-8"),
            "missing-ringstream-binary": lambda root: (
                root / "opt/ring-mqtt/ringstream/ringstream"
            ).unlink(),
            "missing-go-patents": lambda root: (
                root / "usr/share/licenses/ringstream/toolchain/PATENTS"
            ).unlink(),
            "missing-go-module": lambda root: shutil.rmtree(
                root
                / "usr/share/licenses/ringstream/github.com/gorilla/websocket@v1.5.3"
            ),
            "missing-aom-license": lambda root: (
                root / "usr/share/doc/aom/LICENSE"
            ).unlink(),
            "missing-aom-patents": lambda root: (
                root / "usr/share/doc/aom/PATENTS"
            ).unlink(),
            "missing-rav1e-patents": lambda root: (
                root / "usr/share/doc/rav1e/PATENTS"
            ).unlink(),
        }

        def missing_npm_license(root: Path) -> None:
            (root / "opt/ring-mqtt/node_modules/demo-dep/LICENSE").unlink()
            package_path = root / "opt/ring-mqtt/node_modules/demo-dep/package.json"
            package = json.loads(package_path.read_text(encoding="utf-8"))
            package.pop("license", None)
            package_path.write_text(json.dumps(package), encoding="utf-8")

        def missing_direct_dependency(root: Path) -> None:
            shutil.rmtree(root / "opt/ring-mqtt/node_modules/demo-dep")

        def missing_alpine_license(root: Path) -> None:
            db = root / "lib/apk/db/installed"
            paragraphs = db.read_text(encoding="utf-8").strip().split("\n\n")
            result = []
            for paragraph in paragraphs:
                if paragraph.startswith("P:ffmpeg-libs\n"):
                    paragraph = "\n".join(
                        line for line in paragraph.splitlines() if not line.startswith("L:")
                    )
                result.append(paragraph)
            db.write_text("\n\n".join(result) + "\n", encoding="utf-8")

        cases["missing-npm-license"] = missing_npm_license
        cases["missing-direct-dependency"] = missing_direct_dependency
        cases["missing-alpine-license"] = missing_alpine_license

        for name, mutate in cases.items():
            with self.subTest(case=name):
                root, output = self.fresh_case(name)
                mutate(root)
                code, stdout, stderr = run_collect(root, output)
                self.assertEqual(code, 1, f"{name} unexpectedly passed: {stdout}")
                self.assertIn("FAIL: license/notice distribution blocked", stderr)
                manifest_path = output / "license-manifest.json"
                self.assertTrue(manifest_path.exists(), name)
                manifest = self.load_manifest(output)
                self.assertFalse(manifest["distribution_ready"], name)
                self.assertEqual(manifest["status"], "blocked", name)
                self.assertGreater(len(manifest["blocking_issues"]), 0, name)
                self.assertTrue((output / "licenses-and-notices.tar.gz").exists(), name)
                self.assert_checksums(output)

    def test_requires_and_verifies_repository_license_notices(self) -> None:
        def remove_upstream(repo: Path) -> None:
            (repo / "LICENSE").write_text(
                REPO_LICENSE.replace("Copyright (c) 2022 tsightler\n", ""),
                encoding="utf-8",
            )

        def remove_own(repo: Path) -> None:
            (repo / "LICENSE").write_text(
                REPO_LICENSE.replace(
                    "Copyright (c) 2026 micschr0 contributors\n", ""
                ),
                encoding="utf-8",
            )

        def change_mit(repo: Path) -> None:
            (repo / "LICENSE").write_text(
                REPO_LICENSE.replace("MIT License", "Proprietary License"),
                encoding="utf-8",
            )

        cases = (
            (
                "missing-repository-license",
                "missing_repository_license",
                lambda repo: (repo / "LICENSE").unlink(),
            ),
            (
                "missing-repository-apache-license",
                "missing_repository_apache_license",
                lambda repo: (repo / "LICENSES/Apache-2.0.txt").unlink(),
            ),
            (
                "missing-repository-upstream-copyright",
                "missing_repository_upstream_copyright",
                remove_upstream,
            ),
            (
                "missing-repository-own-copyright",
                "missing_repository_own_copyright",
                remove_own,
            ),
            (
                "changed-repository-mit-text",
                "invalid_repository_license",
                change_mit,
            ),
            (
                "empty-repository-apache-license",
                "invalid_repository_apache_license",
                lambda repo: (repo / "LICENSES/Apache-2.0.txt").write_text(
                    "", encoding="utf-8"
                ),
            ),
            (
                "changed-repository-apache-text",
                "invalid_repository_apache_license",
                lambda repo: (repo / "LICENSES/Apache-2.0.txt").write_text(
                    "MIT License\n", encoding="utf-8"
                ),
            ),
            (
                "missing-rav1e-repository-notice",
                "missing_custom_license_file",
                lambda repo: (
                    repo / "LICENSES/rav1e-BSD-2-Clause.txt"
                ).unlink(),
            ),
            (
                "changed-rav1e-repository-notice",
                "mismatched_custom_license_file",
                lambda repo: (
                    repo / "LICENSES/rav1e-BSD-2-Clause.txt"
                ).write_text(
                    RAV1E_LICENSE.replace(
                        "Copyright (c) 2017-2023, the rav1e contributors",
                        "Copyright (c) 2017-2023, other contributors",
                    ),
                    encoding="utf-8",
                ),
            ),
        )
        for name, expected_code, mutate in cases:
            with self.subTest(case=name):
                repo = self.base / f"{name}-repo"
                shutil.copytree(self.repo, repo)
                mutate(repo)
                output = self.base / f"{name}-out"
                code, stdout, stderr = run_collect(
                    self.root, output, repo_root=repo
                )
                self.assertEqual(code, 1, f"{name} unexpectedly passed: {stdout}")
                self.assertIn("FAIL: license/notice distribution blocked", stderr)
                manifest = self.load_manifest(output)
                self.assertFalse(manifest["distribution_ready"], name)
                self.assertEqual(manifest["status"], "blocked", name)
                self.assertTrue(
                    any(
                        issue["component"] == "repository-notices"
                        and issue["code"] == expected_code
                        for issue in manifest["blocking_issues"]
                    ),
                    f"{name}: expected repository-notices/{expected_code} in "
                    f"{manifest['blocking_issues']}",
                )
                self.assertTrue((output / "licenses-and-notices.tar.gz").exists(), name)
                self.assert_checksums(output)

        output = self.base / "missing-repo-root-out"
        code, _stdout, stderr = run_collect(
            self.root, output, repo_root=self.base / "no-such-repo"
        )
        self.assertEqual(code, 1)
        self.assertIn("FAIL: license/notice distribution blocked", stderr)
        manifest = self.load_manifest(output)
        self.assertFalse(manifest["distribution_ready"])
        codes = {issue["code"] for issue in manifest["blocking_issues"]}
        self.assertTrue(
            {"missing_repository_license", "missing_repository_apache_license"}
            <= codes,
            f"missing repository root did not report both missing files: {codes}",
        )

    def test_missing_license_issues_identify_component(self) -> None:
        expected_codes = {
            "missing-busybox": ("busybox", "missing_required_package"),
            "missing-ffmpeg-libs": ("ffmpeg", "missing_required_package"),
            "missing-openssl": ("openssl", "missing_required_package"),
            "missing-node-license": ("node-runtime", "missing_license_text"),
            "missing-fork-license": ("ring-mqtt-fork", "missing_license_text"),
            "missing-go-patents": ("ringstream-go", "missing_go_toolchain_license"),
            "missing-ringstream-binary": ("ringstream-go", "missing_ringstream_binary"),
        }
        for name, (component, code) in expected_codes.items():
            with self.subTest(case=name):
                root, output = self.fresh_case(f"codes-{name}")
                if name == "missing-busybox":
                    remove_apk_package(root, "busybox")
                elif name == "missing-ffmpeg-libs":
                    remove_apk_package(root, "ffmpeg-libs")
                elif name == "missing-openssl":
                    remove_apk_package(root, "libssl3")
                elif name == "missing-node-license":
                    (root / "usr/local/LICENSE").unlink()
                elif name == "missing-fork-license":
                    (root / "opt/ring-mqtt/LICENSE").unlink()
                elif name == "missing-go-patents":
                    (root / "usr/share/licenses/ringstream/toolchain/PATENTS").unlink()
                elif name == "missing-ringstream-binary":
                    (root / "opt/ring-mqtt/ringstream/ringstream").unlink()
                code_result, _stdout, _stderr = run_collect(root, output)
                self.assertEqual(code_result, 1)
                manifest = self.load_manifest(output)
                issues = manifest["blocking_issues"]
                self.assertTrue(
                    any(
                        issue["component"] == component and issue["code"] == code
                        for issue in issues
                    ),
                    f"{name}: expected {component}/{code} in {issues}",
                )

    def test_rejects_unrecognized_npm_license_and_empty_license_text(self) -> None:
        root, output = self.fresh_case("bad-npm-meta")
        package_path = root / "opt/ring-mqtt/node_modules/meta-only/package.json"
        package = json.loads(package_path.read_text(encoding="utf-8"))
        package["license"] = "UNLICENSED"
        package_path.write_text(json.dumps(package), encoding="utf-8")
        code, _stdout, stderr = run_collect(root, output)
        self.assertEqual(code, 1)
        self.assertIn("unrecognized_license_metadata", stderr)

        root2, output2 = self.fresh_case("empty-fork-license")
        (root2 / "opt/ring-mqtt/LICENSE").write_text("", encoding="utf-8")
        code2, _stdout2, stderr2 = run_collect(root2, output2)
        self.assertEqual(code2, 1)
        self.assertIn("invalid_license_text", stderr2)

    def test_custom_alpine_licenses_require_matching_evidence(self) -> None:
        def replace_file(root: Path, relative: str, text: str) -> None:
            (root / relative).write_text(text, encoding="utf-8")

        cases = (
            (
                "missing-aom-license",
                "alpine-packages",
                "missing_custom_license_file",
                lambda root: (root / "usr/share/doc/aom/LICENSE").unlink(),
                {"aom-libs", "aom-doc"},
            ),
            (
                "mismatched-aom-license",
                "alpine-packages",
                "mismatched_custom_license_file",
                lambda root: replace_file(
                    root, "usr/share/doc/aom/LICENSE", "MIT License\n"
                ),
                {"aom-libs", "aom-doc"},
            ),
            (
                "missing-aom-patents",
                "alpine-packages",
                "missing_custom_license_file",
                lambda root: (root / "usr/share/doc/aom/PATENTS").unlink(),
                {"aom-libs", "aom-doc"},
            ),
            (
                "mismatched-aom-patents",
                "alpine-packages",
                "mismatched_custom_license_file",
                lambda root: replace_file(
                    root, "usr/share/doc/aom/PATENTS", AOM_DOC_LICENSE
                ),
                {"aom-libs", "aom-doc"},
            ),
            (
                "missing-rav1e-patents",
                "alpine-packages",
                "missing_custom_license_file",
                lambda root: (root / "usr/share/doc/rav1e/PATENTS").unlink(),
                {"rav1e-libs", "rav1e-doc"},
            ),
            (
                "mismatched-rav1e-patents",
                "alpine-packages",
                "mismatched_custom_license_file",
                lambda root: replace_file(
                    root, "usr/share/doc/rav1e/PATENTS", "not a patent license\n"
                ),
                {"rav1e-libs", "rav1e-doc"},
            ),
        )
        for name, component, code, mutate, affected in cases:
            with self.subTest(case=name):
                root, output = self.fresh_case(name)
                mutate(root)
                exit_code, stdout, stderr = run_collect(root, output)
                self.assertEqual(exit_code, 1, f"{name} unexpectedly passed: {stdout}")
                self.assertIn("FAIL: license/notice distribution blocked", stderr)
                manifest = self.load_manifest(output)
                self.assertFalse(manifest["distribution_ready"], name)
                self.assertEqual(manifest["status"], "blocked", name)
                self.assertTrue(
                    any(
                        issue["component"] == component
                        and issue["code"] == code
                        for issue in manifest["blocking_issues"]
                    ),
                    f"{name}: expected {component}/{code} in {manifest['blocking_issues']}",
                )
                self.assertTrue(
                    any(
                        issue["component"] == "alpine-packages"
                        and issue["code"] == "unverified_custom_license_evidence"
                        for issue in manifest["blocking_issues"]
                    ),
                    f"{name}: expected unverified_custom_license_evidence in "
                    f"{manifest['blocking_issues']}",
                )
                packages = {
                    package["name"]: package
                    for package in manifest["alpine"]["packages"]
                }
                for package_name in affected:
                    self.assertFalse(packages[package_name]["license_valid"], package_name)
                    self.assertFalse(
                        packages[package_name]["custom_license_evidence"]["valid"],
                        package_name,
                    )

    def test_rejects_unknown_custom_alpine_license_metadata(self) -> None:
        def append_package(root: Path, name: str, expression: str) -> None:
            db = root / "lib/apk/db/installed"
            db.write_text(
                db.read_text(encoding="utf-8")
                + f"\nP:{name}\nV:1.0.0-r0\nA:x86_64\nL:{expression}\n"
                + f"o:{name}\nU:https://example.org/{name}\n",
                encoding="utf-8",
            )

        def change_aom_expression(root: Path, expression: str) -> None:
            db = root / "lib/apk/db/installed"
            paragraphs = db.read_text(encoding="utf-8").strip().split("\n\n")
            updated = []
            for paragraph in paragraphs:
                if paragraph.startswith("P:aom-libs\n"):
                    paragraph = "\n".join(
                        f"L:{expression}" if line.startswith("L:") else line
                        for line in paragraph.splitlines()
                    )
                updated.append(paragraph)
            db.write_text("\n\n".join(updated) + "\n", encoding="utf-8")

        cases = (
            (
                "unknown-package-custom",
                lambda root: append_package(root, "mystery-custom", "custom"),
                "mystery-custom",
            ),
            (
                "unknown-package-custom-expression",
                lambda root: append_package(
                    root, "mystery-libs", "BSD-2-Clause AND custom"
                ),
                "mystery-libs",
            ),
            (
                "known-package-wrong-expression",
                lambda root: change_aom_expression(root, "BSD-2-Clause custom"),
                "aom-libs",
            ),
        )
        for name, mutate, package_name in cases:
            with self.subTest(case=name):
                root, output = self.fresh_case(name)
                mutate(root)
                code, stdout, stderr = run_collect(root, output)
                self.assertEqual(code, 1, f"{name} unexpectedly passed: {stdout}")
                self.assertIn("FAIL: license/notice distribution blocked", stderr)
                manifest = self.load_manifest(output)
                self.assertFalse(manifest["distribution_ready"], name)
                issues = manifest["blocking_issues"]
                matching = [
                    issue
                    for issue in issues
                    if issue["component"] == "alpine-packages"
                    and issue["code"] == "missing_alpine_license_metadata"
                    and package_name in issue["message"]
                ]
                self.assertTrue(
                    matching,
                    f"{name}: expected missing_alpine_license_metadata for "
                    f"{package_name} in {issues}",
                )
                packages = {
                    package["name"]: package
                    for package in manifest["alpine"]["packages"]
                }
                self.assertFalse(packages[package_name]["license_valid"], name)

    def test_rejects_unsupported_platform_and_bad_pin_arguments(self) -> None:
        output = self.base / "bad-platform-out"
        args = [
            "--rootfs",
            str(self.root),
            "--output",
            str(output),
            "--platform",
            "linux/arm64",
            "--fork-revision",
            TEST_REVISION,
            "--fork-source-sha256",
            TEST_ARCHIVE_SHA256,
        ]
        code, _stdout, stderr = run_collect(self.root, output, args)
        self.assertEqual(code, 1)
        self.assertIn("only linux/amd64 is supported", stderr)
        code2, _stdout2, stderr2 = run_collect(
            self.root,
            self.base / "bad-pin-out",
            [
                "--rootfs",
                str(self.root),
                "--output",
                str(self.base / "bad-pin-out"),
                "--fork-revision",
                "not-a-sha",
                "--fork-source-sha256",
                TEST_ARCHIVE_SHA256,
            ],
        )
        self.assertEqual(code2, 1)
        self.assertIn("--fork-revision", stderr2)


if __name__ == "__main__":
    unittest.main()
