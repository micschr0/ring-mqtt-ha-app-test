#!/usr/bin/env python3
"""Validate relative links, Markdown anchors and banned content in versioned docs.

Checks Markdown files tracked by Git (`git ls-files '*.md'`), so ignored local
files such as agent instructions or evidence files are not scanned. Fails on:
- relative links whose target file does not exist;
- relative Markdown links whose #fragment does not match a heading anchor;
- local host paths, historical internal repository names or obsolete doc names.

External http(s), mailto and other scheme links are not fetched.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
INLINE_CODE_RE = re.compile(r"(`+)(.*?)\1")
LINK_RE = re.compile(
    r"!?\[[^\]]*\]\(\s*(?:<([^>]+)>|([^)\s]+))(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
REF_DEF_RE = re.compile(r"^\s*\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")

BANNED_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("local host path", re.compile(r"(?<![\w.-])/(?:home|Users|root)/[A-Za-z0-9._-]+")),
    ("local file URI", re.compile(r"file:///", re.IGNORECASE)),
    ("Windows local path", re.compile(r"\b[A-Za-z]:\\[A-Za-z0-9._-]+")),
    (
        "historical internal repository name",
        re.compile(r"\b(?:agent-sandbox|ring-mqtt-ha-app-greenfield|ring-mqtt-ha-app-source)\b", re.IGNORECASE),
    ),
    (
        "obsolete baseline document",
        re.compile(r"BASELINE-UND-BEDROHUNGSMODELL", re.IGNORECASE),
    ),
    ("obsolete logging note", re.compile(r"GET-LOGS\.md", re.IGNORECASE)),
    ("obsolete upstream changelog path", re.compile(r"ring-mqtt/CHANGELOG\.md", re.IGNORECASE)),
    ("obsolete go2rtc license link", re.compile(r"go2rtc-MIT\.txt", re.IGNORECASE)),
    ("local agent/evidence reference", re.compile(r"(?:\bAGENTS\.md\b|\bCLAUDE\.md\b|\.agent-work/)")),
]


def markdown_files() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--", "*.md"],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"FAIL: cannot list tracked Markdown files with git: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    files = [
        ROOT / name
        for raw in result.stdout.split(b"\0")
        if raw and (name := raw.decode("utf-8"))
    ]
    return sorted(files)


def strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def content_lines(text: str) -> list[tuple[int, str]]:
    """Return (line number, line) outside fenced code blocks."""
    lines: list[tuple[int, str]] = []
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), 1):
        match = FENCE_RE.match(line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker[:3]
                continue
            if marker.startswith(fence):
                fence = None
                continue
        if fence is None:
            lines.append((number, line))
    return lines


def slugify(text: str) -> str:
    # Remove typical inline Markdown formatting for heading text.
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`+([^`]*)`+", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[*~]", "", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"\s+", "-", text)
    return text


def anchors_for(text: str) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in content_lines(text):
        match = HEADING_RE.match(line)
        if not match:
            continue
        base = slugify(match.group(2))
        if not base:
            continue
        count = counts.get(base, 0)
        counts[base] = count + 1
        anchors.add(base if count == 0 else f"{base}-{count}")
    return anchors


def check_links(path: Path, text: str, anchor_cache: dict[Path, set[str]]) -> list[str]:
    errors: list[str] = []
    rel_path = path.relative_to(ROOT)
    for number, raw_line in content_lines(text):
        line = strip_inline_code(raw_line)
        targets = []
        for match in LINK_RE.finditer(line):
            targets.append(match.group(1) or match.group(2))
        if not targets:
            ref = REF_DEF_RE.match(line)
            if ref:
                targets.append(ref.group(1) or ref.group(2))
        for target in targets:
            target = target.strip()
            if not target or target.startswith("//") or SCHEME_RE.match(target):
                continue
            if target.startswith("#"):
                file_part, fragment = "", target[1:]
            else:
                if "#" in target:
                    file_part, fragment = target.split("#", 1)
                else:
                    file_part, fragment = target, ""
                file_part = unquote(file_part)
            target_path = (path.parent / file_part).resolve() if file_part else path.resolve()
            try:
                target_path.relative_to(ROOT.resolve())
            except ValueError:
                errors.append(f"{rel_path}:{number}: link escapes repository: {target}")
                continue
            if not target_path.exists():
                errors.append(f"{rel_path}:{number}: missing link target: {target}")
                continue
            if fragment:
                if target_path.suffix.lower() != ".md":
                    errors.append(f"{rel_path}:{number}: anchor on non-Markdown file: {target}")
                    continue
                if target_path not in anchor_cache:
                    anchor_cache[target_path] = anchors_for(target_path.read_text(encoding="utf-8"))
                allowed = anchor_cache[target_path]
                if fragment not in allowed:
                    errors.append(f"{rel_path}:{number}: missing anchor #{fragment} in {target_path.relative_to(ROOT)}")
    return errors


def check_banned(path: Path, text: str) -> list[str]:
    errors: list[str] = []
    rel_path = path.relative_to(ROOT)
    for number, line in enumerate(text.splitlines(), 1):
        for label, pattern in BANNED_PATTERNS:
            if pattern.search(line):
                errors.append(f"{rel_path}:{number}: banned {label}: {pattern.pattern}")
    return errors


def main() -> int:
    files = markdown_files()
    if not files:
        print("FAIL: no Markdown files found", file=sys.stderr)
        return 1
    errors: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
    link_count = 0
    for path in files:
        text = path.read_text(encoding="utf-8")
        errors.extend(check_banned(path, text))
        errors.extend(check_links(path, text, anchor_cache))
        # Count relative targets for the summary only.
        for _, line in content_lines(text):
            for match in LINK_RE.finditer(strip_inline_code(line)):
                target = (match.group(1) or match.group(2)).strip()
                if target and not target.startswith("//") and not SCHEME_RE.match(target):
                    link_count += 1

    # The stale prototype baseline must not reappear.
    stale = ROOT / "docs" / "BASELINE-UND-BEDROHUNGSMODELL-2026-12-06.md"
    if stale.exists():
        errors.append(f"{stale.relative_to(ROOT)}: obsolete baseline document must remain removed")

    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        print(f"FAIL: {len(errors)} documentation issue(s) in {len(files)} Markdown files", file=sys.stderr)
        return 1
    print(
        f"PASS: {len(files)} Markdown files, {link_count} relative links, "
        f"{len(anchor_cache)} linked Markdown targets and banned-pattern checks clean"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
