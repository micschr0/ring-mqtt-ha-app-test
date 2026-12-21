"""Exercise the OCI verifier with small, self-contained BuildKit-shaped bundles."""

import hashlib
import io
import json
from pathlib import Path
import runpy
import tarfile
import tempfile
import unittest


verify = runpy.run_path(str(Path(__file__).with_name("verify-oci.py")))["verify"]
SPDX = "https://spdx.dev/Document"
SLSA_02 = "https://slsa.dev/provenance/v0.2"
SLSA_1 = "https://slsa.dev/provenance/v1"
OCI = "application/vnd.oci.image."
START = "2026-12-04T18:20:00.123456789Z"
END = "2026-12-04T18:21:00Z"
MISSING = object()


def spdx():
    return {
        "SPDXID": "SPDXRef-DOCUMENT",
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "name": "/run/src/core/sbom",
        "documentNamespace": "https://anchore.com/syft/dir/run/src/core/sbom-test",
        "creationInfo": {"created": START, "creators": ["Tool: syft-test"]},
        "packages": [
            {
                "SPDXID": "SPDXRef-apk-busybox",
                "name": "busybox",
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
            },
        ],
    }


def provenance_v1():
    return {
        "buildDefinition": {
            "buildType": "https://github.com/moby/buildkit/blob/master/docs/attestations/slsa-definitions.md",
            "externalParameters": {
                "configSource": {"path": "Dockerfile"},
                "request": {"frontend": "dockerfile.v0"},
            },
            "internalParameters": {"builderPlatform": "linux/amd64"},
            "resolvedDependencies": [
                {"uri": "pkg:docker/alpine@3.24", "digest": {"sha256": "a" * 64}},
            ],
        },
        "runDetails": {"builder": {"id": ""}, "metadata": {"startedOn": START, "finishedOn": END}},
    }


def provenance_v02():
    return {
        "buildType": "https://mobyproject.org/buildkit@v1",
        "builder": {"id": ""},
        "invocation": {
            "configSource": {"entryPoint": "Dockerfile"},
            "parameters": {"frontend": "dockerfile.v0"},
            "environment": {"platform": "linux/amd64"},
        },
        "metadata": {"buildStartedOn": START, "buildFinishedOn": END},
        "materials": provenance_v1()["buildDefinition"]["resolvedDependencies"],
    }


def bundle(predicates, platform, wrong_subject=False, layer_entries=None, subject_state="match"):
    def add(archive, path, data):
        entry = tarfile.TarInfo(path)
        entry.size = len(data)
        archive.addfile(entry, io.BytesIO(data))

    image = io.BytesIO()
    with tarfile.open(fileobj=image, mode="w") as archive:
        def blob(data, media_type):
            encoded = data if isinstance(data, bytes) else json.dumps(data).encode()
            digest = hashlib.sha256(encoded).hexdigest()
            add(archive, f"blobs/sha256/{digest}", encoded)
            return {"digest": f"sha256:{digest}", "size": len(encoded), "mediaType": media_type}

        config = blob({"rootfs": {"diff_ids": []}}, OCI + "config.v1+json")
        layers = []
        if layer_entries:
            layer_buffer = io.BytesIO()
            with tarfile.open(fileobj=layer_buffer, mode="w") as layer:
                for name, data in layer_entries.items():
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    entry.mode = 0o644
                    layer.addfile(entry, io.BytesIO(data))
            layers.append(blob(layer_buffer.getvalue(), OCI + "layer.v1.tar"))
        manifest = blob({"config": config, "layers": layers}, OCI + "manifest.v1+json")
        os, arch, *variant = platform.split("/")
        manifest["platform"] = {"os": os, "architecture": arch}
        if variant:
            manifest["platform"]["variant"] = variant[0]
        layers = []
        for kind, predicate in predicates.items():
            subject = "b" * 64 if wrong_subject else manifest["digest"][7:]
            statement = {
                "_type": "https://in-toto.io/Statement/v1",
                "predicateType": kind,
                "subject": [{"digest": {"sha256": subject}}],
            }
            if subject_state == "empty":
                statement["subject"] = []
            elif subject_state == "missing":
                del statement["subject"]
            if predicate is not MISSING:
                statement["predicate"] = predicate
            layers.append(blob(statement, "application/vnd.in-toto+json"))
        attestation = blob({"config": config, "layers": layers}, OCI + "manifest.v1+json")
        attestation["annotations"] = {
            "vnd.docker.reference.type": "attestation-manifest",
            "vnd.docker.reference.digest": manifest["digest"],
        }
        index = blob({"manifests": [manifest, attestation]}, OCI + "index.v1+json")
        add(archive, "index.json", json.dumps({"manifests": [index]}).encode())
    image.seek(0)
    return image


class VerifyOCI(unittest.TestCase):
    def check_bundle(self, predicates, platform="linux/amd64", **kwargs):
        with tarfile.open(fileobj=bundle(predicates, platform, **kwargs)) as archive:
            return verify(archive, platform)

    def test_accepts_both_buildkit_provenance_versions(self):
        for platform, kind, predicate in (
            ("linux/amd64", SLSA_1, provenance_v1()),
            ("linux/arm/v6", SLSA_02, provenance_v02()),
        ):
            with self.subTest(kind=kind):
                result = self.check_bundle({SPDX: spdx(), kind: predicate}, platform)
                self.assertEqual(result["platform"], platform)
                self.assertEqual(set(result["predicates"]), {SPDX, kind})

    def test_exports_only_verified_sbom_and_provenance(self):
        predicates = {SPDX: spdx(), SLSA_1: provenance_v1()}
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            with tarfile.open(fileobj=bundle(predicates, "linux/amd64", wrong_subject=True)) as archive:
                with self.assertRaisesRegex(ValueError, "subject does not match"):
                    verify(archive, "linux/amd64", output)
            self.assertEqual(list(output.iterdir()), [])
            with tarfile.open(fileobj=bundle(predicates, "linux/amd64")) as archive:
                result = verify(archive, "linux/amd64", output)
            [sbom] = output.glob("*.sbom.spdx.json")
            [provenance] = output.glob("*.provenance.intoto.json")
            self.assertEqual(json.loads(sbom.read_text()), predicates[SPDX])
            statement = json.loads(provenance.read_text())
            self.assertEqual(statement["predicate"], predicates[SLSA_1])
            self.assertEqual(statement["subject"][0]["digest"], {"sha256": result["platform_manifest"][7:]})

    def test_accepts_file_inventory_and_no_resolved_dependencies(self):
        document = spdx()
        document["spdxVersion"] = "SPDX-2.2"
        del document["packages"]
        document["files"] = [{
            "SPDXID": "SPDXRef-file-hello",
            "fileName": "/hello",
            "checksums": [{"algorithm": "SHA256", "checksumValue": "a" * 64}],
        }]
        provenance = provenance_v1()
        del provenance["buildDefinition"]["resolvedDependencies"]
        result = self.check_bundle({SPDX: document, SLSA_1: provenance})
        self.assertEqual(set(result["predicates"]), {SPDX, SLSA_1})

    def test_requires_a_usable_checksum_for_each_spdx_file(self):
        for checksums in (
            MISSING,
            [],
            [{"algorithm": "SHA256", "checksumValue": "a"}],
            [{"algorithm": "SHA256", "checksumValue": "z" * 64}],
            [{"algorithm": "unknown", "checksumValue": "a" * 64}],
        ):
            with self.subTest(checksums=checksums):
                document = spdx()
                file = {"SPDXID": "SPDXRef-unchecked", "fileName": "/unchecked"}
                if checksums is not MISSING:
                    file["checksums"] = checksums
                document["files"] = [file]
                with self.assertRaisesRegex(ValueError, "SPDX file checksum"):
                    self.check_bundle({SPDX: document, SLSA_1: provenance_v1()})

    def test_accepts_material_with_no_captured_digest(self):
        provenance = provenance_v02()
        provenance["materials"] = [{"uri": "pkg:docker/alpine@3.24"}]
        result = self.check_bundle({SPDX: spdx(), SLSA_02: provenance})
        self.assertIn(SLSA_02, result["predicates"])

    def test_rejects_missing_empty_or_wrong_type_predicates(self):
        for kind in (SPDX, SLSA_1, SLSA_02):
            for invalid in (MISSING, None, {}, [], "metadata"):
                with self.subTest(kind=kind, invalid=invalid):
                    predicates = {SPDX: spdx(), SLSA_1: provenance_v1()}
                    if kind == SLSA_02:
                        predicates = {SPDX: spdx(), SLSA_02: provenance_v02()}
                    predicates[kind] = invalid
                    with self.assertRaisesRegex(ValueError, "predicate"):
                        self.check_bundle(predicates)

    def test_rejects_unusable_spdx_document(self):
        for changes in (
            {"spdxVersion": "garbage"},
            {"creationInfo": {}},
            {"packages": []},
            {"packages": [{}]},
            {"packages": ["busybox"]},
            {"packages": [], "files": [{"fileName": "/hello"}]},
        ):
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, "SPDX"):
                    self.check_bundle({SPDX: {**spdx(), **changes}, SLSA_1: provenance_v1()})

    def test_rejects_unusable_provenance(self):
        for kind, broken in (
            (SLSA_1, {**provenance_v1(), "buildDefinition": {}}),
            (SLSA_1, {**provenance_v1(), "runDetails": {"builder": {"id": ""}}}),
            (SLSA_02, {**provenance_v02(), "invocation": {}}),
            (SLSA_02, {**provenance_v02(), "builder": {"id": 123}}),
            (SLSA_02, {**provenance_v02(), "metadata": {"buildStartedOn": START, "buildFinishedOn": "today"}}),
            (SLSA_02, {**provenance_v02(), "materials": [{"uri": "pkg:docker/alpine", "digest": {}}]}),
        ):
            with self.subTest(kind=kind, broken=broken):
                with self.assertRaisesRegex(ValueError, "provenance"):
                    self.check_bundle({SPDX: spdx(), kind: broken})

    def test_rejects_wrong_lengths_of_known_provenance_digests(self):
        for algorithm, value in (("sha1", "a" * 39), ("sha256", "a"), ("sha512", "a" * 129)):
            for kind, predicate in ((SLSA_02, provenance_v02()), (SLSA_1, provenance_v1())):
                with self.subTest(algorithm=algorithm, kind=kind):
                    materials = (predicate["materials"] if kind == SLSA_02
                                 else predicate["buildDefinition"]["resolvedDependencies"])
                    materials[0]["digest"] = {algorithm: value}
                    with self.assertRaisesRegex(ValueError, "provenance material digest"):
                        self.check_bundle({SPDX: spdx(), kind: predicate})

    def test_rejects_unknown_slsa_version_as_required_provenance(self):
        with self.assertRaisesRegex(ValueError, "Expected both"):
            self.check_bundle({SPDX: spdx(), "https://slsa.dev/provenance/v99": provenance_v1()})

    def test_still_checks_the_attestation_subject(self):
        with self.assertRaisesRegex(ValueError, "subject does not match"):
            self.check_bundle({SPDX: spdx(), SLSA_1: provenance_v1()}, wrong_subject=True)

    def test_rejects_empty_or_missing_attestation_subject_list(self):
        for subject_state in ("empty", "missing"):
            with self.subTest(subject_state=subject_state):
                with tarfile.open(
                    fileobj=bundle(
                        {SPDX: spdx(), SLSA_1: provenance_v1()},
                        "linux/amd64",
                        subject_state=subject_state,
                    )
                ) as archive:
                    with self.assertRaisesRegex(ValueError, "subject list is empty"):
                        verify(archive, "linux/amd64")

    def test_rejects_excluded_agent_paths_in_oci_layers(self):
        predicates = {SPDX: spdx(), SLSA_1: provenance_v1()}
        for name in (
            "AGENTS.md",
            "nested/CLAUDE.md",
            ".agent-work/state.json",
            ".git",
            ".git/config",
        ):
            with self.subTest(name=name):
                with tarfile.open(
                    fileobj=bundle(
                        predicates, "linux/amd64", layer_entries={name: b"synthetic\n"}
                    )
                ) as archive:
                    with self.assertRaisesRegex(
                        ValueError, "Excluded path found in OCI layer"
                    ):
                        verify(archive, "linux/amd64")
        with tarfile.open(
            fileobj=bundle(
                predicates, "linux/amd64", layer_entries={"opt/app.txt": b"synthetic\n"}
            )
        ) as archive:
            result = verify(archive, "linux/amd64")
        self.assertEqual(set(result["predicates"]), {SPDX, SLSA_1})


if __name__ == "__main__":
    unittest.main()
