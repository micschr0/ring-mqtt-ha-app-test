"""Verify one platform's OCI export before running or retaining it in CI."""

import hashlib
import json
import sys
import tarfile


def verify(archive, platform):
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
                if {"AGENTS.md", ".agent-work", ".git"}.intersection(entry.name.split("/")):
                    raise ValueError(f"Excluded path found in OCI layer: {entry.name}")

    predicates = set()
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
            if not any(f"sha256:{subject['digest'].get('sha256')}" == image["digest"]
                       for subject in statement["subject"]):
                raise ValueError("OCI attestation subject does not match the platform image")
            predicates.add(statement["predicateType"])
    if "https://spdx.dev/Document" not in predicates or not any(
        kind.startswith("https://slsa.dev/provenance/") for kind in predicates
    ):
        raise ValueError("Expected both SPDX SBOM and SLSA provenance")

    return {
        "platform": platform,
        "layout_index_sha256": hashlib.sha256(index_bytes).hexdigest(),
        "platform_manifest": image["digest"],
        "config": manifest["config"]["digest"],
        "diff_ids": config["rootfs"]["diff_ids"],
        "predicates": sorted(predicates),
    }


if __name__ == "__main__":
    with tarfile.open(sys.argv[1]) as image_archive:
        print(json.dumps(verify(image_archive, sys.argv[2]), indent=2))
