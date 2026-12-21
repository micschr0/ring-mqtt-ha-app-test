#!/usr/bin/env python3
"""Validate the offline Renovate policy and pin-surface coverage.

The official Renovate validator checks schema/configuration syntax. This test
also proves that the repository's actual pin lines (Dockerfile, workflows and
manual E2E fixtures) are matched by the configured managers and that the
documented coupling/review rules and security/no-automerge policy are present.
"""

from __future__ import annotations

import json
import re
import subprocess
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


def candidate_files() -> list[str]:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z"],
            check=True,
            capture_output=True,
        )
        return sorted(
            name.decode("utf-8")
            for name in result.stdout.split(b"\0")
            if name
        )
    except (OSError, subprocess.CalledProcessError) as error:
        fail(f"cannot list tracked files: {error}")
        raise AssertionError  # unreachable


def path_matches(pattern: str, rel: str) -> bool:
    if len(pattern) >= 2 and pattern.startswith("/") and pattern.endswith("/"):
        return re.search(pattern[1:-1], rel) is not None
    from fnmatch import fnmatchcase

    return fnmatchcase(rel, pattern) or Path(rel).match(pattern)


def python_regex(pattern: str) -> re.Pattern[str]:
    translated = re.sub(r"\(\?<([A-Za-z][A-Za-z0-9_]*)>", r"(?P<\1>", pattern)
    return re.compile(translated)


def collect_matches(config: dict) -> list[dict]:
    files = candidate_files()
    matches = []
    for manager in config.get("customManagers", []):
        require(manager.get("customType") == "regex", "custom manager must use regex type")
        patterns = manager.get("managerFilePatterns")
        require(isinstance(patterns, list) and patterns, "custom manager needs managerFilePatterns")
        match_strings = manager.get("matchStrings")
        require(isinstance(match_strings, list) and match_strings, "custom manager needs matchStrings")
        compiled = [python_regex(pattern) for pattern in match_strings]
        for rel in files:
            if not any(path_matches(pattern, rel) for pattern in patterns):
                continue
            text = read(rel)
            for regex in compiled:
                for found in regex.finditer(text):
                    matches.append(
                        {
                            "manager": manager,
                            "file": rel,
                            "match": found.group(0),
                            "groups": found.groupdict(),
                        }
                    )
    return matches


def check_policy(config: dict) -> None:
    require("$schema" in config, "renovate.json lacks $schema")
    extends = config.get("extends", [])
    require("config:recommended" in extends, "extends must include config:recommended")
    require(config.get("pinDigests") is True, "pinDigests must be enabled")
    require(config.get("ignoreScripts") is True, "ignoreScripts must be enabled")
    require(config.get("minimumReleaseAge") == "3 days", "minimumReleaseAge must be 3 days")
    require(
        config.get("minimumReleaseAgeBehaviour") == "timestamp-required",
        "minimumReleaseAgeBehaviour must be timestamp-required",
    )
    require(config.get("automerge") is False, "top-level automerge must be false")
    require(config.get("platformAutomerge") is False, "platformAutomerge must be false")
    require(config.get("osvVulnerabilityAlerts") is True, "osvVulnerabilityAlerts must be enabled")
    require(config.get("separateMajorMinor") is True, "separateMajorMinor must be true")
    require(config.get("separateMinorPatch") is True, "separateMinorPatch must be true")
    require("dependencies" in config.get("labels", []), "top-level labels must include dependencies")
    require(isinstance(config.get("schedule"), list) and config["schedule"], "schedule must be set")

    alerts = config.get("vulnerabilityAlerts")
    require(isinstance(alerts, dict), "vulnerabilityAlerts must be configured")
    require(alerts.get("enabled") is True, "vulnerabilityAlerts must be enabled")
    for label in ("security", "dependencies"):
        require(label in alerts.get("labels", []), f"vulnerabilityAlerts must include {label} label")
    require(alerts.get("automerge") is False, "vulnerabilityAlerts must not automerge")
    require(alerts.get("platformAutomerge") is False, "vulnerabilityAlerts platformAutomerge must be false")
    require(alerts.get("minimumReleaseAge") is None, "vulnerabilityAlerts must bypass cooldown")
    require(alerts.get("prCreation") == "immediate", "vulnerabilityAlerts must create PRs immediately")
    require(alerts.get("prConcurrentLimit", 0) > 0, "vulnerabilityAlerts must have a positive PR limit")

    maintenance = config.get("lockFileMaintenance")
    require(isinstance(maintenance, dict) and maintenance.get("enabled") is True, "lockFileMaintenance must be enabled")
    for label in ("dependencies", "npm-lockfile"):
        require(label in maintenance.get("labels", []), f"lockFileMaintenance must include {label} label")

    rules = config.get("packageRules")
    require(isinstance(rules, list) and rules, "packageRules must be configured")

    def find_rule(predicate, description):
        matches = [rule for rule in rules if predicate(rule)]
        require(bool(matches), f"missing package rule: {description}")
        return matches[-1]

    security = find_rule(
        lambda r: "$exists(vulnerabilityFixVersion)" in r.get("matchJsonata", []),
        "vulnerabilityFixVersion priority rule",
    )
    require("security" in security.get("addLabels", []), "security rule must add security label")
    require(security.get("prPriority", 0) > 0, "security rule must set positive prPriority")
    require(security.get("minimumReleaseAge") is None, "security rule must bypass minimumReleaseAge")
    require(security.get("automerge") is False, "security rule must not automerge")
    require(bool(security.get("schedule")), "security rule must set an immediate schedule")

    patch = find_rule(
        lambda r: "patch" in r.get("matchUpdateTypes", []),
        "patch update grouping rule",
    )
    require(bool(patch.get("groupName")) and bool(patch.get("groupSlug")), "patch rule must define groupName/groupSlug")

    digest = find_rule(
        lambda r: "digest" in r.get("matchUpdateTypes", [])
        and "pinDigest" in r.get("matchUpdateTypes", []),
        "digest update grouping rule",
    )
    require(bool(digest.get("groupName")) and bool(digest.get("groupSlug")), "digest rule must define groupName/groupSlug")

    apk = find_rule(
        lambda r: "apk" in r.get("matchDatasources", []),
        "Alpine apk registry rule",
    )
    require(
        any("branch=v3.25" in url and "arch=x86_64" in url for url in apk.get("registryUrls", [])),
        "apk rule must pin Alpine v3.25 x86_64 indexes",
    )

    deb = find_rule(
        lambda r: "deb" in r.get("matchDatasources", []),
        "Ubuntu deb registry rule",
    )
    urls = deb.get("registryUrls", [])
    require(any("suite=jammy-updates" in url for url in urls), "deb rule must include jammy-updates")
    require(any("suite=jammy-security" in url for url in urls), "deb rule must include jammy-security")
    require(deb.get("minimumReleaseAge") is None, "deb rule must document the no-timestamp cooldown exception")

    npm = find_rule(
        lambda r: "npm" in r.get("matchManagers", []),
        "npm lockfile/fork package rule",
    )
    require(npm.get("automerge") is False, "npm rule must not automerge")
    require(npm.get("minimumReleaseAge") == "3 days", "npm rule must retain the cooldown")
    require("npm" in npm.get("addLabels", []), "npm rule must add npm label")

    fork = find_rule(
        lambda r: "git-refs" in r.get("matchDatasources", []),
        "fork git-refs rule",
    )
    require("micschr0/ring-mqtt" in fork.get("matchDepNames", []), "fork rule must match pinned fork repository")
    require(fork.get("minimumReleaseAge") is None, "fork rule must document the no-timestamp cooldown exception")
    require(bool(fork.get("groupName")) and bool(fork.get("groupSlug")), "fork rule must have its own group")

    for package_name in (
        "eclipse-mosquitto",
        "home-assistant/operating-system",
        "moby/buildkit",
        "sigstore/cosign",
    ):
        grouped = [r for r in rules if package_name in r.get("matchPackageNames", []) and r.get("groupName")]
        require(bool(grouped), f"missing dedicated group rule for {package_name}")

    cosign_rule = find_rule(
        lambda r: "sigstore/cosign" in r.get("matchPackageNames", []),
        "Cosign release verifier group rule",
    )
    require(
        cosign_rule.get("groupName") == "Cosign release verifier"
        and cosign_rule.get("groupSlug") == "cosign-release-verifier",
        "Cosign package rule must keep the Cosign release verifier group",
    )
    require(
        "cosign" in cosign_rule.get("addLabels", []),
        "Cosign package rule must add the cosign label",
    )

    e2e_cosign_managers = [
        manager
        for manager in config.get("customManagers", [])
        if manager.get("packageNameTemplate") == "sigstore/cosign"
        and "/^\\.github\\/workflows\\/verify-supervisor-(app|lab)\\.yml$/"
        in manager.get("managerFilePatterns", [])
    ]
    require(
        len(e2e_cosign_managers) == 1,
        f"expected one Cosign E2E Renovate manager, found {len(e2e_cosign_managers)}",
    )
    e2e_cosign_manager = e2e_cosign_managers[0]
    e2e_patterns = e2e_cosign_manager.get("matchStrings", [])
    require(
        len(e2e_patterns) == 1,
        "Cosign E2E Renovate manager must define exactly one paired-line pattern",
    )
    e2e_pattern = e2e_patterns[0]
    require(
        e2e_pattern
        == "COSIGN_VERSION: (?<currentValue>v[0-9.]+)\n  "
        "COSIGN_SHA256: (?<currentDigest>[0-9a-f]{64})",
        "Cosign E2E Renovate manager must match only the adjacent COSIGN_VERSION/COSIGN_SHA256 env pair",
    )
    require(
        "(?<between>" not in e2e_pattern and "[\\s\\S]" not in e2e_pattern,
        "Cosign E2E Renovate manager must not capture arbitrary multi-line spans",
    )
    e2e_template = e2e_cosign_manager.get("autoReplaceStringTemplate", "")
    require(
        e2e_template
        == "COSIGN_VERSION: {{{newValue}}}\n  COSIGN_SHA256: {{{newDigest}}}",
        "Cosign E2E Renovate manager must replace only the env version and digest pair",
    )
    require(
        "$" not in e2e_template,
        "Cosign E2E replacement template must not contain JavaScript $ replacement metacharacters",
    )
    e2e_captures = set(
        re.findall(r"\(\?<([A-Za-z][A-Za-z0-9_]*)>", e2e_pattern)
    )
    require(
        e2e_captures == {"currentValue", "currentDigest"},
        f"Cosign E2E manager has unexpected captures: {sorted(e2e_captures)}",
    )
    e2e_placeholders = set(re.findall(r"\{\{\{([A-Za-z][A-Za-z0-9_]*)\}\}\}", e2e_template))
    require(
        e2e_placeholders == {"newValue", "newDigest"},
        f"Cosign E2E replacement template uses unexpected placeholders: {sorted(e2e_placeholders)}",
    )
    for manager in config.get("customManagers", []):
        patterns = " ".join(manager.get("matchStrings", []))
        require(
            "(?<between>" not in patterns and "[\\s\\S]" not in patterns,
            f"Renovate manager must not capture arbitrary multi-line spans: {manager.get('description', '')}",
        )
        template = manager.get("autoReplaceStringTemplate", "")
        captures = set(re.findall(r"\(\?<([A-Za-z][A-Za-z0-9_]*)>", patterns))
        placeholders = set(re.findall(r"\{\{\{([A-Za-z][A-Za-z0-9_]*)\}\}\}", template))
        unsafe = (placeholders & captures) - {"depName"}
        require(
            not unsafe,
            f"Renovate replacement template must not copy regex captures through String.replace: {sorted(unsafe)}",
        )
        if "depName" in placeholders:
            require(
                "(?<depName>qemu-system-x86|qemu-utils|ovmf)" in patterns,
                "only the fixed QEMU/OVMF package-name capture may be reused in a replacement template",
            )

    def check_no_true(value, trail="config") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ("automerge", "platformAutomerge", "ignoreTests") and child is True:
                    fail(f"{trail}.{key} must not be true")
                check_no_true(child, f"{trail}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                check_no_true(child, f"{trail}[{index}]")

    check_no_true(config)


def check_surfaces(config: dict, matches: list[dict]) -> None:
    dockerfile = read("ring-mqtt/Dockerfile")
    strategy = read("docs/UPSTREAM-STRATEGY.md")
    release = read("docs/RELEASE.md")
    docs = strategy + "\n" + release

    # Pin parsing mirrors the Dockerfile/release contract.
    revision_match = re.search(r"^\s*revision=([0-9a-f]{40});\s*\\\s*$", dockerfile, re.MULTILINE)
    require(revision_match is not None, "Dockerfile must contain one pinned fork revision")
    revision = revision_match.group(1)
    checksum_matches = re.findall(r"^\s*archive_sha256=([0-9a-f]{64});\s*\\\s*$", dockerfile, re.MULTILINE)
    require(len(checksum_matches) == 1, "Dockerfile must contain one pinned archive SHA-256")
    checksum = checksum_matches[0]

    fork_matches = [
        item
        for item in matches
        if item["manager"].get("datasourceTemplate") == "git-refs"
        and item["manager"].get("packageNameTemplate") == "https://github.com/micschr0/ring-mqtt"
        and item["file"] == "ring-mqtt/Dockerfile"
        and item["groups"].get("currentDigest") == revision
    ]
    require(len(fork_matches) == 1, "fork git-refs manager must match the Dockerfile revision pin")
    require(
        "archive_sha256" in strategy and "SHA-256" in docs and "CI" in strategy,
        "docs must document the coupled fork archive SHA-256 update and CI mismatch failure",
    )

    node = re.search(
        r"^FROM\s+docker\.io/library/node:([^@\s]+)@(sha256:[0-9a-f]{64})(?:\s+AS\s+\S+)?\s*$",
        dockerfile,
        re.MULTILINE | re.IGNORECASE,
    )
    require(node is not None, "Dockerfile node base image pin missing")
    go = re.search(
        r"from=docker\.io/library/golang:([^@,\s]+)@(sha256:[0-9a-f]{64})", dockerfile
    )
    require(go is not None, "Dockerfile Go bind-mount pin missing")
    apk_pins = {
        match.group(1): match.group(2)
        for match in re.finditer(
            r"\b(aom-doc|ffmpeg|ffmpeg-libs|git|rav1e-doc)=([0-9][A-Za-z0-9._-]*)",
            dockerfile,
        )
    }
    require(
        set(apk_pins) == {"aom-doc", "ffmpeg", "ffmpeg-libs", "git", "rav1e-doc"},
        "Dockerfile must pin aom-doc, ffmpeg, ffmpeg-libs, git and rav1e-doc: "
        f"{apk_pins}",
    )

    buildkit = re.search(
        r"buildkit='moby/buildkit:(v[0-9.]+)@(sha256:[0-9a-f]{64})'",
        read(".github/workflows/verify-amd64.yml"),
    )
    require(buildkit is not None, "BuildKit pin in verify-amd64.yml missing")
    require(
        any(
            item["manager"].get("datasourceTemplate") == "docker"
            and item["file"] == ".github/workflows/verify-amd64.yml"
            and item["groups"].get("currentValue") == buildkit.group(1)
            and item["groups"].get("currentDigest") == buildkit.group(2)
            for item in matches
        ),
        "BuildKit regex manager does not match verify-amd64.yml pin",
    )

    release_workflow = read(".github/workflows/release-evidence.yml")
    release_buildkit = re.search(
        r"^\s*BUILDKIT_IMAGE:\s*moby/buildkit:(v[0-9.]+)@(sha256:[0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    require(release_buildkit is not None, "BuildKit pin in release-evidence.yml missing")
    require(
        (release_buildkit.group(1), release_buildkit.group(2))
        == (buildkit.group(1), buildkit.group(2)),
        "release-evidence.yml BuildKit pin differs from verify-amd64.yml",
    )
    require(
        any(
            item["manager"].get("datasourceTemplate") == "docker"
            and item["manager"].get("packageNameTemplate") == "moby/buildkit"
            and item["file"] == ".github/workflows/release-evidence.yml"
            and item["groups"].get("currentValue") == release_buildkit.group(1)
            and item["groups"].get("currentDigest") == release_buildkit.group(2)
            for item in matches
        ),
        "BuildKit regex manager does not match release-evidence.yml pin",
    )
    require(
        '--driver-opt "image=$BUILDKIT_IMAGE"' in release_workflow,
        "release-evidence.yml must pass the pinned BuildKit image to buildx create",
    )

    buildx_version = re.search(
        r"^\s*BUILDX_VERSION:\s*(v[0-9]+\.[0-9]+\.[0-9]+)\s*$",
        release_workflow,
        re.MULTILINE,
    )
    buildx_sha256 = re.search(
        r"^\s*BUILDX_SHA256:\s*([0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    require(buildx_version is not None, "Buildx version pin in release-evidence.yml missing")
    require(buildx_sha256 is not None, "Buildx SHA-256 pin in release-evidence.yml missing")
    buildx_matches = [
        item
        for item in matches
        if item["file"] == ".github/workflows/release-evidence.yml"
        and item["manager"].get("packageNameTemplate") == "docker/buildx"
    ]
    require(len(buildx_matches) == 1, f"Buildx manager matched {len(buildx_matches)} pins, expected 1")
    require(
        buildx_matches[0]["manager"].get("datasourceTemplate") == "github-release-attachments"
        and buildx_matches[0]["groups"].get("currentValue") == buildx_version.group(1)
        and buildx_matches[0]["groups"].get("currentDigest") == buildx_sha256.group(1),
        "Buildx manager does not match the release-evidence.yml version and SHA-256 pair",
    )
    require(
        "https://github.com/docker/buildx/releases/download/${BUILDX_VERSION}/"
        "buildx-${BUILDX_VERSION}.linux-amd64" in release_workflow,
        "release-evidence.yml Buildx download URL must use $BUILDX_VERSION",
    )
    require(
        '"$BUILDX_SHA256"' in release_workflow,
        "release-evidence.yml Buildx checksum check must use $BUILDX_SHA256",
    )

    scanner = re.search(
        r"^\s*SYFT_SCANNER_IMAGE:\s*docker/buildkit-syft-scanner:"
        r"([0-9]+\.[0-9]+\.[0-9]+)@(sha256:[0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    require(scanner is not None, "Syft scanner pin in release-evidence.yml missing")
    require(
        any(
            item["manager"].get("datasourceTemplate") == "docker"
            and item["manager"].get("packageNameTemplate") == "docker/buildkit-syft-scanner"
            and item["file"] == ".github/workflows/release-evidence.yml"
            and item["groups"].get("currentValue") == scanner.group(1)
            and item["groups"].get("currentDigest") == scanner.group(2)
            for item in matches
        ),
        "Syft scanner regex manager does not match the release-evidence.yml pin",
    )
    require(
        'scanner="$SYFT_SCANNER_IMAGE"' in release_workflow
        and '--sbom="generator=$scanner"' in release_workflow,
        "release-evidence.yml must use the pinned Syft scanner environment value",
    )

    cosign_version = re.search(
        r"^\s*COSIGN_VERSION:\s*(v[0-9]+\.[0-9]+\.[0-9]+)\s*$",
        release_workflow,
        re.MULTILINE,
    )
    cosign_sha256 = re.search(
        r"^\s*COSIGN_SHA256:\s*([0-9a-f]{64})\s*$",
        release_workflow,
        re.MULTILINE,
    )
    require(cosign_version is not None, "Cosign version pin in release-evidence.yml missing")
    require(cosign_sha256 is not None, "Cosign SHA-256 pin in release-evidence.yml missing")
    cosign_matches = [
        item
        for item in matches
        if item["file"] == ".github/workflows/release-evidence.yml"
        and item["manager"].get("packageNameTemplate") == "sigstore/cosign"
    ]
    require(len(cosign_matches) == 1, f"Cosign manager matched {len(cosign_matches)} pins, expected 1")
    require(
        cosign_matches[0]["manager"].get("datasourceTemplate") == "github-release-attachments"
        and cosign_matches[0]["groups"].get("currentValue") == cosign_version.group(1)
        and cosign_matches[0]["groups"].get("currentDigest") == cosign_sha256.group(1),
        "Cosign manager does not match the release-evidence.yml version and SHA-256 pair",
    )
    require(
        "cosign-release: ${{ env.COSIGN_VERSION }}" in release_workflow,
        "release-evidence.yml cosign installer must use env.COSIGN_VERSION",
    )
    require(
        '"$COSIGN_SHA256"' in release_workflow,
        "release-evidence.yml cosign binary check must use $COSIGN_SHA256",
    )
    for workflow in (
        ".github/workflows/verify-supervisor-app.yml",
        ".github/workflows/verify-supervisor-lab.yml",
    ):
        text = read(workflow)
        env_pins = re.search(
            r"^env:\n  COSIGN_VERSION:\s*(v[0-9]+\.[0-9]+\.[0-9]+)\s*\n"
            r"  COSIGN_SHA256:\s*([0-9a-f]{64})\s*$",
            text,
            re.MULTILINE,
        )
        require(
            env_pins is not None,
            f"{workflow} must declare workflow-level COSIGN_VERSION and COSIGN_SHA256 env pins",
        )
        require(
            env_pins.group(1) == cosign_version.group(1)
            and env_pins.group(2) == cosign_sha256.group(1),
            f"{workflow} Cosign env pins differ from release-evidence.yml",
        )
        require(
            "cosign-release: ${{ env.COSIGN_VERSION }}" in text,
            f"{workflow} cosign installer must use env.COSIGN_VERSION",
        )
        require(
            '"$COSIGN_SHA256"' in text,
            f"{workflow} cosign binary verification must use $COSIGN_SHA256",
        )
        require(
            '"$(command -v cosign)" | sha256sum --strict -c -' in text,
            f"{workflow} must verify the installed cosign binary hash",
        )
        require(
            "cosign-release: v" not in text,
            f"{workflow} must not hardcode the cosign installer version",
        )
        workflow_cosign_matches = [
            item
            for item in matches
            if item["file"] == workflow
            and item["manager"].get("packageNameTemplate") == "sigstore/cosign"
        ]
        require(
            len(workflow_cosign_matches) == 1,
            f"{workflow} Cosign manager matched {len(workflow_cosign_matches)} pins, expected 1",
        )
        require(
            workflow_cosign_matches[0]["manager"].get("datasourceTemplate")
            == "github-release-attachments"
            and workflow_cosign_matches[0]["groups"].get("currentValue")
            == env_pins.group(1)
            and workflow_cosign_matches[0]["groups"].get("currentDigest")
            == env_pins.group(2),
            f"{workflow} Cosign manager does not match its workflow env version and SHA-256 pin",
        )
        require(
            all(token not in workflow_cosign_matches[0]["match"] for token in ("$", "awk")),
            f"{workflow} Cosign manager match must not span shell content",
        )
    for snippet in (
        '"buildkit": os.environ["BUILDKIT_IMAGE"]',
        '"buildx_release": os.environ["BUILDX_VERSION"]',
        '"buildx_sha256": os.environ["BUILDX_SHA256"]',
        '"sbom_scanner": os.environ["SYFT_SCANNER_IMAGE"]',
        '"cosign_release": os.environ["COSIGN_VERSION"]',
    ):
        require(
            snippet in release_workflow,
            f"release-evidence.yml run metadata must derive pinned values from env: {snippet}",
        )

    expected_counts = {
        ("ring-mqtt/Dockerfile", "https://github.com/micschr0/ring-mqtt", "git-refs"): 1,
        (".github/workflows/verify-amd64.yml", "moby/buildkit", "docker"): 1,
        (".github/workflows/release-evidence.yml", "moby/buildkit", "docker"): 1,
        (".github/workflows/release-evidence.yml", "docker/buildx", "github-release-attachments"): 1,
        (".github/workflows/release-evidence.yml", "docker/buildkit-syft-scanner", "docker"): 1,
        (".github/workflows/release-evidence.yml", "sigstore/cosign", "github-release-attachments"): 1,
        (".github/workflows/verify-supervisor-app.yml", "sigstore/cosign", "github-release-attachments"): 1,
        (".github/workflows/verify-supervisor-lab.yml", "sigstore/cosign", "github-release-attachments"): 1,
        (".github/workflows/verify-supervisor-app.yml", "eclipse-mosquitto", "docker"): 2,
        (".github/workflows/verify-supervisor-app.yml", "home-assistant/operating-system", "github-releases"): 4,
        (".github/workflows/verify-supervisor-lab.yml", "home-assistant/operating-system", "github-releases"): 4,
        (".github/workflows/verify-supervisor-app.yml", "", "deb"): 3,
        (".github/workflows/verify-supervisor-lab.yml", "", "deb"): 3,
    }
    actual_counts: dict[tuple[str, str, str], int] = {}
    for item in matches:
        key = (
            item["file"],
            item["manager"].get("packageNameTemplate") or "",
            item["manager"].get("datasourceTemplate") or "",
        )
        actual_counts[key] = actual_counts.get(key, 0) + 1
    require(
        actual_counts == expected_counts,
        f"Renovate pin match counts differ: {actual_counts} != {expected_counts}",
    )
    require(len(matches) == 24, f"expected 24 Renovate regex matches, got {len(matches)}")

    app_workflow = read(".github/workflows/verify-supervisor-app.yml")
    mosquitto = re.search(
        r"MQTT_IMAGE='eclipse-mosquitto@(sha256:[0-9a-f]{64})'", app_workflow
    )
    require(mosquitto is not None, "Mosquitto digest pin missing from verify-supervisor-app.yml")
    mosquitto_version = re.search(
        r"grep -Fq '([0-9]+\.[0-9]+\.[0-9]+)' \|\|", app_workflow
    )
    require(mosquitto_version is not None, "Mosquitto version assertion missing from verify-supervisor-app.yml")
    require(
        any(
            item["manager"].get("packageNameTemplate") == "eclipse-mosquitto"
            and item["file"] == ".github/workflows/verify-supervisor-app.yml"
            and item["groups"].get("currentDigest") == mosquitto.group(1)
            for item in matches
        ),
        "Mosquitto digest manager does not match the workflow pin",
    )
    require(
        any(
            item["manager"].get("packageNameTemplate") == "eclipse-mosquitto"
            and item["file"] == ".github/workflows/verify-supervisor-app.yml"
            and item["groups"].get("currentValue") == mosquitto_version.group(1)
            for item in matches
        ),
        "Mosquitto version manager does not match the workflow assertion",
    )

    haos_versions = []
    haos_checksums = []
    apt_versions = []
    for workflow in (
        ".github/workflows/verify-supervisor-app.yml",
        ".github/workflows/verify-supervisor-lab.yml",
    ):
        text = read(workflow)
        haos_checksum = re.findall(r"^\s*sha256=([0-9a-f]{64})\s*$", text, re.MULTILINE)
        require(len(haos_checksum) == 1, f"{workflow} must have one HAOS sha256 pin")
        haos_checksums.append(haos_checksum[0])
        image_version = re.search(r"image=haos_ova-([0-9]+\.[0-9]+)\.qcow2\.xz", text)
        release_version = re.search(
            r"release=https://github\.com/home-assistant/operating-system/releases/download/([0-9]+\.[0-9]+)",
            text,
        )
        cert_version = re.search(r"build\.yaml@refs/tags/([0-9]+\.[0-9]+)", text)
        observed_version = re.search(r'\$os\.data\.version == "([0-9]+\.[0-9]+)"', text)
        require(
            all(
                match is not None
                for match in (image_version, release_version, cert_version, observed_version)
            ),
            f"{workflow} must contain all four HAOS version references",
        )
        versions = {
            match.group(1)
            for match in (image_version, release_version, cert_version, observed_version)
        }
        require(len(versions) == 1, f"{workflow} HAOS version references disagree: {sorted(versions)}")
        haos_version = versions.pop()
        haos_versions.append(haos_version)
        haos_matches = [
            item
            for item in matches
            if item["file"] == workflow
            and item["manager"].get("packageNameTemplate") == "home-assistant/operating-system"
            and item["groups"].get("currentValue") == haos_version
        ]
        require(len(haos_matches) == 4, f"{workflow} HAOS managers matched {len(haos_matches)} pins, expected 4")
        apt_pins = dict(re.findall(r"\b(qemu-system-x86|qemu-utils|ovmf)=([0-9A-Za-z:.+~-]+)", text))
        require(
            set(apt_pins) == {"qemu-system-x86", "qemu-utils", "ovmf"},
            f"{workflow} must pin qemu-system-x86, qemu-utils and ovmf: {apt_pins}",
        )
        apt_versions.append(apt_pins)
        apt_matches = [
            item
            for item in matches
            if item["file"] == workflow
            and item["manager"].get("datasourceTemplate") == "deb"
        ]
        require(len(apt_matches) == 3, f"{workflow} deb manager matched {len(apt_matches)} apt pins, expected 3")
        matched_apt = {
            (item["groups"].get("depName"), item["groups"].get("currentValue"))
            for item in apt_matches
        }
        require(
            matched_apt == set(apt_pins.items()),
            f"{workflow} deb managers do not cover the pinned apt versions: {sorted(matched_apt)}",
        )
    require(len(set(haos_versions)) == 1, f"HAOS versions differ between workflows: {haos_versions}")
    require(len(set(haos_checksums)) == 1, "HAOS checksums differ between workflows")
    require(len(set(str(item) for item in apt_versions)) == 1, "QEMU/OVMF pins differ between workflows")
    require(
        "SHA256SUMS" in docs and "sha256" in docs and "manual" in strategy.lower(),
        "docs must document coupled HAOS SHA-256 and manual E2E review",
    )
    require(
        "verify-supervisor-lab.yml" in docs
        and "verify-supervisor-app.yml" in docs
        and "Cosign" in docs
        and "COSIGN_VERSION`/`COSIGN_SHA256" in strategy
        and "24 regex matches" in strategy
        and "24 total" in read("docs/RELEASE-ARTIFACTS.md")
        and "24 regex matches" in read("docs/TEST-REPORT.md"),
        "docs must document E2E Cosign env pin coverage and the 24-match Renovate count",
    )

    actions_uses = []
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("uses:") and "@" in stripped:
                actions_uses.append((path.name, stripped))
    require(actions_uses, "no GitHub Actions references found")
    for name, line in actions_uses:
        require(
            re.match(r"uses:\s+[^\s@]+@[0-9a-f]{40}\s+#\s+v?\S+$", line) is not None,
            f"{name} has unpinned or uncommented GitHub Action reference: {line}",
        )

    require(
        "package-lock.json" in docs and "micschr0/ring-mqtt" in strategy,
        "docs must document the fork lockfile ownership and handoff",
    )


def main() -> int:
    try:
        config = json.loads(read("renovate.json"))
    except (OSError, ValueError) as error:
        fail(f"cannot read renovate.json: {error}")
    check_policy(config)
    matches = collect_matches(config)
    check_surfaces(config, matches)
    print(
        "PASS: renovate.json policy is valid (no automerge, 3-day cooldown, "
        "security priority, patch/digest/BuildKit/Cosign groups; safe E2E Cosign "
        "env-pair replacement) and all Dockerfile, "
        "Git SHA, fork, BuildKit, Buildx, Syft scanner, Cosign (release-evidence and "
        "E2E workflows), Mosquitto, HAOS "
        f"and QEMU/OVMF pins are covered ({len(matches)} regex matches)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
