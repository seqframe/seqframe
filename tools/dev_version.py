"""Compute and stamp a PEP 440 dev version for main-branch TestPyPI builds.

TestPyPI rejects uploading a second file under a version/filename it already
holds, and Cargo.toml requires SemVer (which rejects ``.devN``). This helper
updates only ``[project].version`` in ``pyproject.toml`` in the CI workspace,
leaving ``Cargo.toml`` untouched so maturin builds a wheel whose PEP 440
version never collides with a release tag or an earlier run.

    python3 tools/dev_version.py stamp --pyproject pyproject.toml [--timestamp EPOCH] [--repo DIR]

When ``v<base_version>`` already exists as a git tag (for example, ``0.3.0``
after ``v0.3.0`` has been released), the patch number is bumped by one so the
resulting ``0.3.1.dev<epoch>`` sorts above the published release under PEP 440.
When the tag does not exist yet, ``<base_version>.dev<epoch>`` is used directly.
``<epoch>`` is the Unix epoch timestamp in seconds (defaulting to current time).

Only the standard library is used.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
import tomllib
from collections.abc import Collection
from pathlib import Path

FINAL_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
PRERELEASE_VERSION_RE = re.compile(r"^(\d+\.\d+\.\d+(?:a|b|rc)\d+)$")
SECTION_HEADER_RE = re.compile(r"^\[")
PROJECT_HEADER_RE = re.compile(r"^\[project\]\s*$")
VERSION_LINE_RE = re.compile(r'^(version\s*=\s*)"([^"]+)"(\s*(?:#.*)?)$')


def existing_tags(repo: Path) -> set[str]:
    """Return the set of git tag names present in ``repo``."""
    try:
        result = subprocess.run(
            ["git", "tag", "-l"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", None) or str(exc)
        raise SystemExit(f"failed to list git tags in {repo}: {detail.strip()}") from exc
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def compute_dev_version(base_version: str, timestamp: int, tags: Collection[str]) -> str:
    """Compute a PEP 440 dev version from ``base_version``, Unix ``timestamp``, and git tags."""
    if timestamp < 1:
        raise SystemExit(f"timestamp must be >= 1, got {timestamp}")

    final_match = FINAL_VERSION_RE.fullmatch(base_version)
    if final_match is not None:
        if f"v{base_version}" in tags:
            major, minor, patch = (int(part) for part in final_match.groups())
            return f"{major}.{minor}.{patch + 1}.dev{timestamp}"
        return f"{base_version}.dev{timestamp}"

    pre_match = PRERELEASE_VERSION_RE.fullmatch(base_version)
    if pre_match is not None:
        if f"v{base_version}" in tags:
            raise SystemExit(
                f"tag v{base_version} already exists; cannot infer the next version from a tagged pre-release"
            )
        return f"{base_version}.dev{timestamp}"

    raise SystemExit(f"unsupported base version: {base_version!r}")


def rewrite_project_version(text: str, new_version: str) -> str:
    """Replace the single ``version = "..."`` entry inside ``[project]``."""
    lines = text.splitlines(keepends=True)
    in_project = False
    match_indices: list[tuple[int, re.Match[str], str]] = []

    for idx, line in enumerate(lines):
        ending = ""
        if line.endswith("\r\n"):
            body, ending = line[:-2], "\r\n"
        elif line.endswith("\n"):
            body, ending = line[:-1], "\n"
        else:
            body = line

        if PROJECT_HEADER_RE.fullmatch(body):
            in_project = True
            continue
        if in_project and SECTION_HEADER_RE.match(body):
            in_project = False
            continue
        if in_project:
            m = VERSION_LINE_RE.fullmatch(body)
            if m is not None:
                match_indices.append((idx, m, ending))

    if len(match_indices) != 1:
        raise SystemExit(
            f"expected exactly 1 version line in [project], found {len(match_indices)}"
        )

    idx, m, ending = match_indices[0]
    lines[idx] = f'{m.group(1)}"{new_version}"{m.group(3)}{ending}'
    updated = "".join(lines)

    parsed_version = tomllib.loads(updated).get("project", {}).get("version")
    if parsed_version != new_version:
        raise SystemExit(
            f"failed to verify rewritten [project].version: got {parsed_version!r}, expected {new_version!r}"
        )
    return updated


def stamp(
    pyproject: Path,
    timestamp: int | None = None,
    tags: Collection[str] | None = None,
    repo: Path | None = None,
) -> str:
    """Stamp ``pyproject`` with a computed dev version and emit it to ``GITHUB_OUTPUT``."""
    text = pyproject.read_text(encoding="utf-8")
    base_version = tomllib.loads(text)["project"]["version"]
    tag_set = existing_tags(repo if repo is not None else pyproject.parent) if tags is None else tags
    epoch = int(time.time()) if timestamp is None else timestamp
    dev_version = compute_dev_version(base_version, epoch, tag_set)
    updated = rewrite_project_version(text, dev_version)
    pyproject.write_text(updated, encoding="utf-8")

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"version={dev_version}\n")

    print(dev_version)
    return dev_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    stamp_parser = subparsers.add_parser("stamp", help="Stamp [project].version with a PEP 440 dev version")
    stamp_parser.add_argument("--pyproject", type=Path, required=True, help="Path to pyproject.toml")
    stamp_parser.add_argument(
        "--timestamp",
        type=int,
        default=None,
        help="Unix epoch timestamp in seconds (defaults to current time)",
    )
    stamp_parser.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Git repository directory for reading tags (defaults to pyproject's parent directory)",
    )

    args = parser.parse_args(argv)
    if args.command == "stamp":
        stamp(args.pyproject, timestamp=args.timestamp, repo=args.repo)
        return 0
    raise SystemExit(f"unknown command: {args.command}")


if __name__ == "__main__":
    sys.exit(main())
