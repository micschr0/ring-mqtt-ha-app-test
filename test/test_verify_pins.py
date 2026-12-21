#!/usr/bin/env python3
"""Offline tests for pin parsing and Renovate E2E Cosign replacement safety."""

from __future__ import annotations

import contextlib
import io
import json
import re
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PINS = runpy.run_path(str(Path(__file__).with_name("verify-pins.py")))

VERSION = "v3.1.6"
SHA256 = "318a99ade4156a0c4113aa983b46c0a0830fa7896a096c63121ee47b610a94c6"
NEW_VERSION = "v3.99.0"
NEW_SHA256 = "f" * 64


def e2e_workflow(
    version: str = VERSION,
    sha256: str = SHA256,
    installer: str = "cosign-release: ${{ env.COSIGN_VERSION }}",
    checksum_arg: str = '"$COSIGN_SHA256"',
    hash_check: str = '            "$(command -v cosign)" | sha256sum --strict -c -\n',
) -> str:
    return (
        "name: Synthetic E2E\n"
        "on: workflow_dispatch\n"
        "permissions: {}\n"
        "\n"
        "env:\n"
        f"  COSIGN_VERSION: {version}\n"
        f"  COSIGN_SHA256: {sha256}\n"
        "\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-22.04\n"
        "    steps:\n"
        "      - name: Install release signature verifier\n"
        "        uses: sigstore/cosign-installer@881c63bd87e38389154debd8331404ce7ca8a3ab # v4.1.4\n"
        "        with:\n"
        f"          {installer}\n"
        "      - name: Verify the OVA\n"
        "        run: |\n"
        "          available=$(df -PB1 . | awk 'NR == 2 { print $4 }')\n"
        "          echo \"$available $1 $2\"\n"
        "          printf '%s  %s\\n' \\\n"
        f"            {checksum_arg} \\\n"
        f"{hash_check}"
    )


def release_workflow(
    version: str = VERSION,
    sha256: str = SHA256,
    installer: str = "cosign-release: ${{ env.COSIGN_VERSION }}",
    checksum_arg: str = '"$COSIGN_SHA256"',
) -> str:
    return (
        "env:\n"
        f"  COSIGN_VERSION: {version}\n"
        f"  COSIGN_SHA256: {sha256}\n"
        "jobs:\n"
        "  sign:\n"
        "    steps:\n"
        "      - uses: sigstore/cosign-installer@881c63bd87e38389154debd8331404ce7ca8a3ab # v4.1.4\n"
        "        with:\n"
        f"          {installer}\n"
        "      - run: |\n"
        "          printf '%s  %s\\n' \\\n"
        f"            {checksum_arg} \\\n"
        '            "$(command -v cosign)" | sha256sum --strict -c -\n'
    )


def translated_regex(pattern: str) -> re.Pattern[str]:
    return re.compile(re.sub(r"\(\?<([A-Za-z][A-Za-z0-9_]*)>", r"(?P<\1>", pattern))


def expand_template(template: str, values: dict[str, str]) -> str:
    for name, value in values.items():
        template = template.replace("{{{" + name + "}}}", value)
    return template


def js_replace(text: str, match: re.Match[str], replacement: str) -> str:
    """Apply JavaScript String.replace replacement metacharacters to a match."""
    groups = [match.group(0)] + [
        match.group(index) or "" for index in range(1, match.re.groups + 1)
    ]
    named = {
        name: match.group(name) or "" for name in match.re.groupindex
    }
    output: list[str] = []
    index = 0
    while index < len(replacement):
        char = replacement[index]
        if char != "$" or index + 1 >= len(replacement):
            output.append(char)
            index += 1
            continue
        following = replacement[index + 1]
        if following == "$":
            output.append("$")
            index += 2
        elif following == "&":
            output.append(groups[0])
            index += 2
        elif following == "`":
            output.append(text[: match.start()])
            index += 2
        elif following == "'":
            output.append(text[match.end() :])
            index += 2
        elif following == "<":
            end = replacement.find(">", index + 2)
            if end == -1:
                output.append("$")
                index += 1
                continue
            name = replacement[index + 2 : end]
            if name in named:
                output.append(named[name])
                index = end + 1
            else:
                output.append("$")
                index += 1
        elif following.isdigit():
            two = replacement[index + 1 : index + 3]
            if (
                len(two) == 2
                and two.isdigit()
                and 0 < int(two) < len(groups)
            ):
                output.append(groups[int(two)])
                index += 3
            elif 0 < int(following) < len(groups):
                output.append(groups[int(following)])
                index += 2
            else:
                output.append("$")
                index += 1
        else:
            output.append("$")
            index += 1
    return text[: match.start()] + "".join(output) + text[match.end() :]


class PinParsingTests(unittest.TestCase):
    def assert_fail(self, function, message: str, *args) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as caught:
                function(*args)
        self.assertEqual(caught.exception.code, 1)
        self.assertIn(message, stderr.getvalue())

    def test_repository_pins_parse_consistently(self):
        pins = PINS["parse_pins"]()
        self.assertEqual(
            pins["e2e_cosign_pins"],
            {
                "verify-supervisor-app.yml": (VERSION, SHA256),
                "verify-supervisor-lab.yml": (VERSION, SHA256),
            },
        )
        self.assertEqual(pins["cosign_version"], VERSION)
        self.assertEqual(pins["cosign_sha256"], SHA256)

    def test_e2e_cosign_parser_accepts_workflow_env(self):
        self.assertEqual(
            PINS["parse_e2e_cosign_pins"]("synthetic.yml", e2e_workflow()),
            (VERSION, SHA256),
        )

    def test_e2e_cosign_parser_rejects_missing_duplicate_or_malformed_pins(self):
        base = e2e_workflow()
        cases = (
            (
                base.replace(f"  COSIGN_VERSION: {VERSION}\n", ""),
                "must pin exactly one COSIGN_VERSION",
            ),
            (
                base.replace(f"  COSIGN_SHA256: {SHA256}\n", ""),
                "must pin exactly one COSIGN_VERSION",
            ),
            (
                base.replace(
                    f"  COSIGN_SHA256: {SHA256}\n",
                    f"  COSIGN_SHA256: {SHA256}\n  COSIGN_VERSION: {VERSION}\n",
                ),
                "must pin exactly one COSIGN_VERSION",
            ),
            (
                e2e_workflow(version="3.1.6"),
                "must pin exactly one COSIGN_VERSION",
            ),
            (
                e2e_workflow(sha256="a" * 63),
                "must pin exactly one COSIGN_VERSION",
            ),
            (
                base.replace("env:\n", "jobs:\n  env:\n", 1),
                "must declare COSIGN_VERSION and COSIGN_SHA256 together in workflow-level env",
            ),
        )
        for text, message in cases:
            with self.subTest(message=message):
                self.assert_fail(
                    PINS["parse_e2e_cosign_pins"], message, "synthetic.yml", text
                )

    def test_e2e_cosign_parser_rejects_missing_or_literal_verification(self):
        cases = (
            (
                e2e_workflow(installer="cosign-release: v3.1.6"),
                "must use env.COSIGN_VERSION",
            ),
            (
                e2e_workflow(checksum_arg=f"{SHA256}"),
                "must use $COSIGN_SHA256",
            ),
            (
                e2e_workflow(hash_check=""),
                "must verify the installed cosign binary hash",
            ),
        )
        for text, message in cases:
            with self.subTest(message=message):
                self.assert_fail(
                    PINS["parse_e2e_cosign_pins"], message, "synthetic.yml", text
                )

    def test_release_cosign_parser_error_paths(self):
        self.assertEqual(
            PINS["parse_release_cosign_pins"](release_workflow()),
            (VERSION, SHA256),
        )
        cases = (
            (
                release_workflow().replace(f"  COSIGN_VERSION: {VERSION}\n", ""),
                "must pin COSIGN_VERSION and COSIGN_SHA256",
            ),
            (
                release_workflow().replace(f"  COSIGN_SHA256: {SHA256}\n", ""),
                "must pin COSIGN_VERSION and COSIGN_SHA256",
            ),
            (
                release_workflow(installer="cosign-release: v3.1.6"),
                "must use env.COSIGN_VERSION",
            ),
            (
                release_workflow(checksum_arg=SHA256),
                "must use $COSIGN_SHA256",
            ),
        )
        for text, message in cases:
            with self.subTest(message=message):
                self.assert_fail(
                    PINS["parse_release_cosign_pins"], message, text
                )

    def test_e2e_cosign_consistency_rejects_mismatch_and_missing_workflow(self):
        app = e2e_workflow()
        self.assertEqual(
            PINS["validate_e2e_cosign_pins"](
                {"verify-supervisor-app.yml": app, "verify-supervisor-lab.yml": app},
                VERSION,
                SHA256,
            ),
            {
                "verify-supervisor-app.yml": (VERSION, SHA256),
                "verify-supervisor-lab.yml": (VERSION, SHA256),
            },
        )
        self.assert_fail(
            PINS["validate_e2e_cosign_pins"],
            "Cosign pin mismatch",
            {
                "verify-supervisor-app.yml": app,
                "verify-supervisor-lab.yml": e2e_workflow(version="v3.1.7"),
            },
            VERSION,
            SHA256,
        )
        self.assert_fail(
            PINS["validate_e2e_cosign_pins"],
            "Cosign pin mismatch",
            {
                "verify-supervisor-app.yml": app,
                "verify-supervisor-lab.yml": e2e_workflow(sha256="b" * 64),
            },
            VERSION,
            SHA256,
        )
        self.assert_fail(
            PINS["validate_e2e_cosign_pins"],
            "requires both manual E2E workflows",
            {"verify-supervisor-app.yml": app},
            VERSION,
            SHA256,
        )
        self.assert_fail(
            PINS["validate_e2e_cosign_pins"],
            "must pin exactly one COSIGN_VERSION",
            {
                "verify-supervisor-app.yml": app,
                "verify-supervisor-lab.yml": app.replace(
                    f"  COSIGN_VERSION: {VERSION}\n", ""
                ),
            },
            VERSION,
            SHA256,
        )


class RenovateReplacementSafetyTests(unittest.TestCase):
    @staticmethod
    def config() -> dict:
        return json.loads((ROOT / "renovate.json").read_text(encoding="utf-8"))

    @staticmethod
    def e2e_cosign_manager(config: dict) -> dict:
        managers = [
            manager
            for manager in config["customManagers"]
            if manager.get("packageNameTemplate") == "sigstore/cosign"
            and "/^\\.github\\/workflows\\/verify-supervisor-(app|lab)\\.yml$/"
            in manager.get("managerFilePatterns", [])
        ]
        if len(managers) != 1:
            raise AssertionError(f"expected one E2E Cosign manager, found {len(managers)}")
        return managers[0]

    def test_no_dangerous_multiline_capture_or_capture_copy(self):
        for manager in self.config()["customManagers"]:
            pattern = "\n".join(manager.get("matchStrings", []))
            template = manager.get("autoReplaceStringTemplate", "")
            self.assertNotIn("(?<between>", pattern, manager.get("description"))
            self.assertNotIn("[\\s\\S]", pattern, manager.get("description"))
            captures = set(re.findall(r"\(\?<([A-Za-z][A-Za-z0-9_]*)>", pattern))
            placeholders = set(
                re.findall(r"\{\{\{([A-Za-z][A-Za-z0-9_]*)\}\}\}", template)
            )
            self.assertLessEqual(
                (placeholders & captures) - {"depName"},
                set(),
                manager.get("description"),
            )

    def test_current_e2e_cosign_template_changes_only_env_pins(self):
        manager = self.e2e_cosign_manager(self.config())
        [pattern] = manager["matchStrings"]
        regex = translated_regex(pattern)
        for workflow in (
            ".github/workflows/verify-supervisor-app.yml",
            ".github/workflows/verify-supervisor-lab.yml",
        ):
            with self.subTest(workflow=workflow):
                text = (ROOT / workflow).read_text(encoding="utf-8")
                matches = list(regex.finditer(text))
                self.assertEqual(len(matches), 1)
                match = matches[0]
                self.assertNotIn("$", match.group(0))
                replacement = expand_template(
                    manager["autoReplaceStringTemplate"],
                    {"newValue": NEW_VERSION, "newDigest": NEW_SHA256},
                )
                updated = js_replace(text, match, replacement)
                expected = (
                    text[: match.start()]
                    + f"COSIGN_VERSION: {NEW_VERSION}\n"
                    + f"  COSIGN_SHA256: {NEW_SHA256}"
                    + text[match.end() :]
                )
                self.assertEqual(updated, expected)
                self.assertNotIn(f"COSIGN_VERSION: {VERSION}", updated)
                self.assertNotIn(SHA256, updated)
                self.assertIn("awk 'NR == 2 { print $4 }'", updated)
                self.assertIn('"$COSIGN_SHA256"', updated)
                self.assertIn("cosign-release: ${{ env.COSIGN_VERSION }}", updated)
                for token in (
                    "$1",
                    "$2",
                    "$4",
                    "$GITHUB_SHA",
                    "$RUNNER_TEMP",
                    "${CANDIDATE_SHA}",
                ):
                    self.assertEqual(updated.count(token), text.count(token), token)

    def test_previous_big_between_template_would_corrupt_dollar_sequences(self):
        old_pattern = (
            r"cosign-release: (?<currentValue>v[0-9]+\.[0-9]+\.[0-9]+)"
            r"(?<between>[\s\S]*?)(?<prefix>printf '[^']*' )"
            r"(?<currentDigest>[0-9a-f]{64})"
        )
        old_template = (
            "cosign-release: {{{newValue}}}{{{between}}}"
            "{{{prefix}}}{{{newDigest}}}"
        )
        fixture = (
            "steps:\n"
            "  - uses: sigstore/cosign-installer@881c63bd87e38389154debd8331404ce7ca8a3ab # v4.1.4\n"
            "    with:\n"
            "      cosign-release: v3.1.6\n"
            "  - run: |\n"
            "      echo \"$1 $2\"\n"
            "      available=$(df -PB1 . | awk 'NR == 2 { print $4 }')\n"
            f"      printf '%s  %s\\n' {SHA256} \\\n"
            '        "$(command -v cosign)" | sha256sum --strict -c -\n'
        )
        regex = translated_regex(old_pattern)
        match = regex.search(fixture)
        self.assertIsNotNone(match)
        replacement = expand_template(
            old_template,
            {
                "newValue": NEW_VERSION,
                "newDigest": NEW_SHA256,
                "between": match.group("between"),
                "prefix": match.group("prefix"),
            },
        )
        clean = fixture[: match.start()] + replacement + fixture[match.end() :]
        corrupted = js_replace(fixture, match, replacement)
        self.assertNotEqual(corrupted, clean)
        self.assertIn(f"print {SHA256}", corrupted)
        self.assertNotIn(f"print {SHA256}", clean)
        self.assertGreater(len(corrupted), len(clean))
        self.assertIn("print $4", fixture)


if __name__ == "__main__":
    unittest.main()
