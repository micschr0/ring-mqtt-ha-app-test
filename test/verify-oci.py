"""Verify one platform's OCI export before running or retaining it in CI."""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile


SPDX = "https://spdx.dev/Document"
SLSA_02 = "https://slsa.dev/provenance/v0.2"
SLSA_1 = "https://slsa.dev/provenance/v1"
DIGEST_HEX_LENGTH = {
    "adler32": 8,
    "md2": 32,
    "md4": 32,
    "md5": 32,
    "sha1": 40,
    "sha224": 56,
    "sha256": 64,
    "sha384": 96,
    "sha512": 128,
    "sha512-224": 56,
    "sha512-256": 64,
    "sha3-224": 56,
    "sha3-256": 64,
    "sha3-384": 96,
    "sha3-512": 128,
    "blake2b-256": 64,
    "blake2b-384": 96,
    "blake2b-512": 128,
    "blake3": 64,
    "ripemd160": 40,
    "sm3": 64,
}


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def valid_digest(algorithm, value, *, require_known=False):
    if not has_text(algorithm) or not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9]+", value):
        return False
    length = DIGEST_HEX_LENGTH.get(algorithm.lower().replace("_", "-"))
    return not require_known if length is None else len(value) == length


def is_timestamp(value):
    if not isinstance(value, str) or "T" not in value:
        return False
    try:
        return datetime.fromisoformat(value).utcoffset() is not None
    except ValueError:
        return False


def verify_spdx(predicate):
    if (
        predicate.get("SPDXID") != "SPDXRef-DOCUMENT"
        or predicate.get("spdxVersion") not in ("SPDX-2.2", "SPDX-2.3")
        or predicate.get("dataLicense") != "CC0-1.0"
        or not all(has_text(predicate.get(key)) for key in ("name", "documentNamespace"))
    ):
        raise ValueError("Invalid SPDX document header")
    creation = predicate.get("creationInfo")
    creators = creation.get("creators") if isinstance(creation, dict) else None
    if not isinstance(creators, list) or not creators or not all(map(has_text, creators)):
        raise ValueError("Invalid SPDX creationInfo.creators")
    if not is_timestamp(creation.get("created")):
        raise ValueError("Invalid SPDX creationInfo.created")

    for collection, fields in (
        ("packages", ("SPDXID", "name", "downloadLocation")),
        ("files", ("SPDXID", "fileName")),
    ):
        entries = predicate.get(collection, [])
        if not isinstance(entries, list) or not all(
            isinstance(entry, dict) and all(has_text(entry.get(field)) for field in fields)
            for entry in entries
        ):
            raise ValueError(f"Invalid SPDX {collection} inventory")
    for file in predicate.get("files", []):
        checksums = file.get("checksums")
        if not isinstance(checksums, list) or not any(
            isinstance(checksum, dict)
            and valid_digest(
                checksum.get("algorithm"), checksum.get("checksumValue"), require_known=True
            )
            for checksum in checksums
        ):
            raise ValueError("Missing or invalid SPDX file checksum")
    if not (predicate.get("packages") or predicate.get("files")):
        raise ValueError("SPDX inventory contains no packages or files")


def verify_provenance(kind, predicate):
    def obj(parent, field):
        value = parent.get(field)
        if not isinstance(value, dict):
            raise ValueError(f"Invalid BuildKit provenance: {field} must be an object")
        return value

    if kind == SLSA_1:
        build = obj(predicate, "buildDefinition")
        run = obj(predicate, "runDetails")
        build_type = "https://github.com/moby/buildkit/blob/master/docs/attestations/slsa-definitions.md"
        obj(obj(build, "externalParameters"), "request")
        platform = obj(build, "internalParameters").get("builderPlatform")
        materials_field = "resolvedDependencies"
        timestamps = ("startedOn", "finishedOn")
    else:
        build = run = predicate
        build_type = "https://mobyproject.org/buildkit@v1"
        invocation = obj(predicate, "invocation")
        obj(invocation, "parameters")
        platform = obj(invocation, "environment").get("platform")
        materials_field = "materials"
        timestamps = ("buildStartedOn", "buildFinishedOn")

    if build.get("buildType") != build_type or not has_text(platform):
        raise ValueError("Invalid BuildKit provenance build type or platform")
    # BuildKit serializes an empty builder ID when none was configured.
    if not isinstance(obj(run, "builder").get("id"), str):
        raise ValueError("Invalid BuildKit provenance builder ID")
    metadata = obj(run, "metadata")
    if not all(is_timestamp(metadata.get(field)) for field in timestamps):
        raise ValueError("Invalid BuildKit provenance timestamps")

    # Dependency-free builds omit this field; BuildKit may also omit uncaptured digests.
    materials = build.get(materials_field, [])
    if not isinstance(materials, list):
        raise ValueError(f"Invalid BuildKit provenance {materials_field}")
    for material in materials:
        if not isinstance(material, dict) or not has_text(material.get("uri")):
            raise ValueError("Invalid BuildKit provenance material URI")
        if "digest" in material:
            digests = obj(material, "digest")
            if not digests or not all(
                valid_digest(algorithm, value) for algorithm, value in digests.items()
            ):
                raise ValueError("Invalid BuildKit provenance material digest")


def verify(archive, platform, evidence=None):
    def member(name):
        return archive.extractfile(archive.getmember(name))

    def json_blob(descriptor):
        with blob(descriptor) as data:
            return json.load(data)

    def blob(descriptor):
        algorithm, digest = descriptor["digest"].split(":", 1)
        name = f"blobs/{algorithm}/{digest}"
        with member(name) as data:
            actual = hashlib.file_digest(data, "sha256").hexdigest()
        if algorithm != "sha256" or actual != digest:
            raise ValueError(f"Bad OCI blob digest: {descriptor['digest']}")
        return member(name)

    def platform_matches(descriptor):
        info = descriptor.get("platform", {})
        os, arch, *variant = platform.split("/")
        return (info.get("os"), info.get("architecture")) == (os, arch) and (
            not variant or info.get("variant") == variant[0]
        )

    with member("index.json") as data:
        index_bytes = data.read()
    descriptors = json.loads(index_bytes)["manifests"]
    # BuildKit's OCI layout wraps the named index in a top-level index.json.
    while len(descriptors) == 1 and descriptors[0]["mediaType"] == "application/vnd.oci.image.index.v1+json":
        descriptors = json_blob(descriptors[0])["manifests"]

    [image] = [item for item in descriptors if platform_matches(item)]
    manifest = json_blob(image)
    config = json_blob(manifest["config"])
    for descriptor in manifest["layers"]:
        with blob(descriptor) as data, tarfile.open(fileobj=data, mode="r|*") as layer:
            for entry in layer:
                if {"AGENTS.md", "CLAUDE.md", ".agent-work", ".git"}.intersection(entry.name.split("/")):
                    raise ValueError(f"Excluded path found in OCI layer: {entry.name}")

    predicates = set()
    statements = {}
    for item in descriptors:
        annotations = item.get("annotations", {})
        if annotations.get("vnd.docker.reference.type") != "attestation-manifest":
            continue
        if annotations.get("vnd.docker.reference.digest") != image["digest"]:
            continue
        attestation = json_blob(item)
        with blob(attestation["config"]):
            pass
        for descriptor in attestation["layers"]:
            statement = json_blob(descriptor)
            subjects = statement.get("subject")
            if not isinstance(subjects, list) or not subjects:
                raise ValueError(
                    "OCI attestation subject list is empty; the OCI export likely "
                    "omitted an image name"
                )
            if not any(
                isinstance(subject, dict)
                and isinstance(subject.get("digest"), dict)
                and f"sha256:{subject['digest'].get('sha256')}" == image["digest"]
                for subject in subjects
            ):
                raise ValueError("OCI attestation subject does not match the platform image")
            kind = statement["predicateType"]
            if kind in (SPDX, SLSA_02, SLSA_1):
                predicate = statement.get("predicate")
                if not isinstance(predicate, dict) or not predicate:
                    raise ValueError(f"Expected a non-empty OCI attestation predicate for {kind}")
                if kind == SPDX:
                    verify_spdx(predicate)
                else:
                    verify_provenance(kind, predicate)
                if evidence is not None:
                    suffix = "sbom.spdx.json" if kind == SPDX else "provenance.intoto.json"
                    digest = descriptor["digest"].removeprefix("sha256:")
                    statements[f"{digest}.{suffix}"] = predicate if kind == SPDX else statement
            predicates.add(kind)
    if SPDX not in predicates or not predicates.intersection((SLSA_02, SLSA_1)):
        raise ValueError("Expected both SPDX SBOM and SLSA provenance")

    for name, data in statements.items():
        with (evidence / name).open("x") as exported:
            json.dump(data, exported, indent=2)
            exported.write("\n")

    return {
        "platform": platform,
        "layout_index_sha256": hashlib.sha256(index_bytes).hexdigest(),
        "platform_manifest": image["digest"],
        "config": manifest["config"]["digest"],
        "diff_ids": config["rootfs"]["diff_ids"],
        "predicates": sorted(predicates),
    }


if __name__ == "__main__":
    evidence = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    with tarfile.open(sys.argv[1]) as image_archive:
        print(json.dumps(verify(image_archive, sys.argv[2], evidence), indent=2))
