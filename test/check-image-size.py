#!/usr/bin/env python3
"""Measure the loaded AMD64 app image and enforce the documented size budget.

The check deliberately reads the loaded image metadata (`docker image inspect`)
instead of pulling or running containers, so it works in the manual AMD64 CI
workflow and fails early when the runtime payload grows past the budget.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

EXPECTED_OS = "linux"
EXPECTED_ARCH = "amd64"
BUDGET_MIB = 400
BUDGET_BYTES = BUDGET_MIB * 1024 * 1024
INSPECT_FORMAT = "{{.Os}} {{.Architecture}} {{.Size}}"


def parse_inspect_output(output: str) -> tuple[str, str, int]:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    if len(lines) != 1:
        raise ValueError(f"expected one docker image inspect line, got {len(lines)}")
    parts = lines[0].split()
    if len(parts) != 3:
        raise ValueError(f"malformed docker image inspect output: {lines[0]!r}")
    os_name, architecture, size_text = parts
    try:
        size = int(size_text)
    except ValueError as error:
        raise ValueError(f"invalid image size {size_text!r}") from error
    return os_name, architecture, size


def check_measurement(
    os_name: str,
    architecture: str,
    size: int,
    budget: int = BUDGET_BYTES,
) -> str:
    if (os_name, architecture) != (EXPECTED_OS, EXPECTED_ARCH):
        raise ValueError(
            f"expected {EXPECTED_OS}/{EXPECTED_ARCH} image, got {os_name}/{architecture}"
        )
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError(f"invalid image size: {size!r}")
    if isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0:
        raise ValueError(f"invalid size budget: {budget!r}")
    if size > budget:
        raise ValueError(
            f"{EXPECTED_OS}/{EXPECTED_ARCH} image size {size} bytes "
            f"({size / 1024 / 1024:.1f} MiB) exceeds budget {budget} bytes "
            f"({budget / 1024 / 1024:.0f} MiB)"
        )
    return (
        f"PASS {EXPECTED_OS}/{EXPECTED_ARCH} image size {size} bytes "
        f"({size / 1024 / 1024:.1f} MiB) <= budget {budget} bytes "
        f"({budget / 1024 / 1024:.0f} MiB)"
    )


def measure_image(image: str, docker: str = "docker") -> tuple[str, str, int]:
    try:
        completed = subprocess.run(
            [docker, "image", "inspect", "--format", INSPECT_FORMAT, image],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "").strip()
        raise ValueError(
            f"cannot inspect image {image!r}: {detail or error}"
        ) from error
    return parse_inspect_output(completed.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="loaded Docker image reference to measure")
    args = parser.parse_args(argv)
    try:
        os_name, architecture, size = measure_image(args.image)
        print(check_measurement(os_name, architecture, size))
    except ValueError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
