"""Record which tracked files of the repository a test run opens, and which test opened each (#442).

`tools/ci_changes.py` says which documentation no check reads and which tests
read the rest. This plugin tests both claims against a run: it installs an
audit hook for Python's `open` event, keeps each opened path that git tracks
with the test that was running (`file::test`, without parameters) or the file
being collected, and when the process ends writes them, one `path<TAB>reader`
per line, to a file of its own in the directory given. `ci.yml` does this
wherever it runs these tests; on a full run:

    python -m pytest py-seqframe/tests/ -p tools.pytest_file_audit --file-audit DIR
    python tools/ci_changes.py audit DIR/*.txt

Each process writes `DIR/<name>.txt`, where the name is the xdist worker's
(`gw0`, ...) or `main`, so the plugin works under `-n`. What it cannot see:
files opened by native code (Arrow, DataFusion and the Rust extension read
data files without Python's `open`), files compiled into the Rust tests
(`include_str!`; test_ci_changes.py checks those) and files opened by a
subprocess, such as a notebook kernel or a script a test runs with
`sys.executable`. Nor does it see a test that only asks whether a file exists
(tools/ci_changes.py runs the link tests when a page is removed, for that
reason). Files a subprocess opens are covered by reading the tests, not by this hook
(docs/CI_CHANGE_AWARE.md). A read that a helper caches counts for the first
test of the process that asked for it.

Only the standard library is used; the hook never raises.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--file-audit",
        metavar="DIR",
        default=None,
        help="write the tracked repository files this process opens, and the test that opened each, to DIR/<worker>.txt",
    )


def tracked_files(root: Path) -> set[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout
    return {p for p in os.fsdecode(out).split("\0") if p}


# What is being collected or run: "" outside both.
reader = ""


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector: pytest.Collector) -> Generator[None, object, object]:
    global reader
    reader = collector.nodeid.partition("::")[0]
    try:
        return (yield)
    finally:
        reader = ""


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None, object, object]:
    global reader
    reader = item.nodeid.partition("[")[0]
    try:
        return (yield)
    finally:
        reader = ""


def pytest_configure(config: pytest.Config) -> None:
    directory = config.getoption("--file-audit")
    if not directory:
        return
    root = Path(config.rootpath).resolve()
    tracked = tracked_files(root)
    prefix = str(root) + os.sep
    opened: set[tuple[str, str]] = set()

    def hook(event: str, args: tuple) -> None:
        if event != "open" or not args:
            return
        try:
            target = args[0]
            if isinstance(target, int):
                return
            path = os.path.realpath(os.fsdecode(target))
            if path.startswith(prefix):
                relative = path[len(prefix) :].replace(os.sep, "/")
                if relative in tracked:
                    opened.add((relative, reader))
        except Exception:  # an audit hook that raises breaks the caller's open
            pass

    sys.addaudithook(hook)
    config.stash[OPENED] = (Path(directory), opened)


OPENED = pytest.StashKey[tuple[Path, set[tuple[str, str]]]]()


def pytest_unconfigure(config: pytest.Config) -> None:
    entry = config.stash.get(OPENED, None)
    if entry is None:
        return
    directory, opened = entry
    directory.mkdir(parents=True, exist_ok=True)
    name = os.environ.get("PYTEST_XDIST_WORKER", "main")
    (directory / f"{name}.txt").write_text("".join(f"{path}\t{by}\n" for path, by in sorted(opened)), encoding="utf-8")
