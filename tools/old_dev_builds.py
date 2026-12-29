"""Warn when TestPyPI holds more dev builds than we want to keep (#650).

    python3 tools/old_dev_builds.py INDEX --keep N --warn-above M

Dev builds share the project's storage with tagged releases, which stop when it
is full, and PyPI documents no API that deletes a release. So this only
reports: once INDEX holds more than M dev builds, it prints a GitHub Actions
warning and lists every dev build except the latest N in the job summary, for a
project owner to delete by hand. M is larger than N so that the warning means a
cleanup is due, not that one more build was published.

It runs after a successful upload and is advisory, so an index it cannot read
is a warning too, not a failure. Only the standard library is used.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import urllib.request

PROJECT = "seqframe"
# The versions tools/dev_version.py stamps end in a number that grows with each commit.
DEV_VERSION_RE = re.compile(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?\.dev(\d+)")


def dev_builds(index: str) -> dict[str, int]:
    """The size in bytes of each dev build INDEX holds files for, latest first."""
    request = urllib.request.Request(
        f"{index.rstrip('/')}/pypi/{PROJECT}/json",
        headers={"Accept": "application/json", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        releases = json.load(response)["releases"]
    found = []
    for version, files in releases.items():
        m = DEV_VERSION_RE.fullmatch(version)
        if m is not None and files:
            found.append((int(m.group(1)), version, sum(f["size"] for f in files)))
    return {version: size for _, version, size in sorted(found, reverse=True)}


def report(index: str, keep: int, warn_above: int) -> None:
    try:
        builds = dev_builds(index)
    except (OSError, http.client.HTTPException, ValueError, KeyError) as e:
        print(f"::warning title=Dev builds not counted::could not read {index}: {type(e).__name__}")
        return
    print(f"{index} holds {len(builds)} dev builds, {sum(builds.values()) / 1e6:.0f} MB")
    if len(builds) <= warn_above:
        return

    old = list(builds)[keep:]
    freed = sum(builds[version] for version in old) / 1e6
    page = f"{index.rstrip('/')}/manage/project/{PROJECT}/releases/"
    print(
        f"::warning title=Old dev builds to delete::{index} holds {len(builds)} dev builds. "
        f"Deleting all but the latest {keep} frees {freed:.0f} MB; the job summary lists them."
    )
    lines = [
        "### Old dev builds to delete",
        "",
        f"{index} holds {len(builds)} dev builds. Deleting these {len(old)} keeps the latest {keep} "
        f"and frees {freed:.0f} MB. Delete them on the [releases page]({page}); yanking frees nothing.",
        "",
        *(f"- `{version}`" for version in old),
        "",
    ]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write("\n".join(lines))
    else:
        print("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("index", help="The index's base URL, such as https://test.pypi.org")
    parser.add_argument("--keep", type=int, required=True, help="How many of the latest dev builds to keep")
    parser.add_argument("--warn-above", type=int, required=True, help="Warn once there are more dev builds than this")
    args = parser.parse_args(argv)
    if not 1 <= args.keep <= args.warn_above:
        parser.error("--keep must be at least 1 and at most --warn-above")
    report(args.index, args.keep, args.warn_above)
    return 0


if __name__ == "__main__":
    sys.exit(main())
