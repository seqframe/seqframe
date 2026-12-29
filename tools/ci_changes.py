"""Decide from a change's paths how much of CI it needs, failing closed (#442).

`ci.yml`'s `changes` job runs `diff` and hands the decision to the other
jobs. Each path is sorted by the first rule of `RULES` it matches, and the
whole change is one of:

- `docs-only`: every path is documentation that no check reads. No other job
  runs.
- `docs-checks`: every path is documentation, and tests read some of it or
  the change removes some of it, which can break a link the tests check. Only
  the `docs-checks` job runs, with the tests `DOCS_TESTS` names.
- `full`: anything else, including a path no rule names, an empty change and
  a diff git cannot produce. Unknown is always `full`.

The owner approved the skip on 2026-12-28; docs/CI_CHANGE_AWARE.md has the
design and the evidence behind the rules.

    python tools/ci_changes.py classify PATH [PATH ...]
    python tools/ci_changes.py diff BASE HEAD
    python tools/ci_changes.py history REV_RANGE
    python tools/ci_changes.py docs-tests
    python tools/ci_changes.py audit REPORT [REPORT ...]

`diff` lists the paths between two commits with renames split into a
deletion and an addition, so that moving a source file into `docs/` still
counts the source path, and renaming a page counts as removing the old name.
Its last line is `decision=...`. `classify` takes each path as edited, not
removed. `history` classifies
each first-parent commit of a range against its first parent: on `main`,
where every pull request is squash-merged, that is one line per pull request.
`docs-tests` prints `DOCS_TESTS` as pytest arguments. `audit` reads which test
opened which file in a full run (`tools/pytest_file_audit.py`) and fails if
the rules would have skipped one of those reads: a test that opened
documentation the rules say no check reads, or one missing from `DOCS_TESTS`
that opened documentation the rules say tests read.

Only the standard library is used.
"""

from __future__ import annotations

import fnmatch
import subprocess
import sys
from collections.abc import Collection
from pathlib import Path
from typing import NamedTuple

DOCS = "docs"
CHECKED = "checked"
FULL = "full"

# The tests that read the `CHECKED` documentation: a file, or one test of a
# file whose other tests read none. The `docs-checks` job runs exactly these.
DOCS_TESTS = [
    "py-seqframe/tests/literal_grid/test_contract.py",
    "py-seqframe/tests/test_api_reference.py",
    "py-seqframe/tests/test_declared_order.py::test_readme_quickstart",
    "py-seqframe/tests/test_declared_order.py::test_readme_quickstart_at_scale",
    "py-seqframe/tests/test_release_tools.py",
    "py-seqframe/tests/test_stub_parity.py",
]

# Each rule: a pattern, the class of a path it matches, and why. The first
# matching rule wins, so a documentation file that a check reads is listed
# before the documentation rule it would otherwise match. `*` matches within
# one path segment, `**` any number of segments, and matching is
# case-sensitive, as git's paths are.
RULES: list[tuple[str, str, str]] = [
    # Compiled into a Rust test, which the `docs-checks` job does not run.
    ("docs/proposals/v0.5/review/trade-offs.md", FULL, "src/rule_inventory.rs includes it"),
    # Documentation that tests read, all of them in `DOCS_TESTS`.
    ("README.md", CHECKED, "test_release_tools.py, test_declared_order.py and test_api_reference.py read it"),
    (
        "docs/proposals/v0.5/**",
        CHECKED,
        "test_contract.py reads the contract and the impact map; test_api_reference.py the inventory and the anchors",
    ),
    ("docs/reference/**", CHECKED, "generated and checked by tools/api_reference.py and test_api_reference.py"),
    ("docs/api.md", CHECKED, "test_api_reference.py checks its links"),
    ("docs/api.cn.md", CHECKED, "test_api_reference.py checks its links"),
    ("docs/README.md", CHECKED, "test_api_reference.py checks its links"),
    ("docs/archive/**", CHECKED, "test_api_reference.py checks the archives stay byte for byte frozen"),
    # Packaging metadata, whatever it looks like.
    ("LICENSE", FULL, "packaged as the distribution's license file"),
    # Documentation that no check reads.
    ("docs/**/*.md", DOCS, "documentation page"),
    ("CHANGELOG.md", DOCS, "documentation page"),
    ("CONTRIBUTING.md", DOCS, "documentation page"),
    ("CODE_OF_CONDUCT.md", DOCS, "documentation page"),
    ("SECURITY.md", DOCS, "documentation page"),
    ("skills/**/*.md", DOCS, "the SeqFrame skill; tools/check_skill.py is run by hand"),
    ("AGENTS.md", DOCS, "agent instructions"),
    ("CLAUDE.md", DOCS, "agent instructions"),
    (".github/ISSUE_TEMPLATE/*", DOCS, "issue forms, read by GitHub's issue page only"),
    # Everything else runs everything; these are named only to say why.
    ("src/**", FULL, "Rust source"),
    ("py-seqframe/**", FULL, "Python package, stubs and tests"),
    ("Cargo.toml", FULL, "build and packaging"),
    ("pyproject.toml", FULL, "build, packaging and test configuration"),
    ("pyrightconfig.json", FULL, "type-check configuration"),
    ("Cargo.lock", FULL, "lockfile"),
    ("rust-toolchain.toml", FULL, "the compiler every build uses"),
    ("uv.lock", FULL, "lockfile"),
    (".github/workflows/**", FULL, "CI workflow"),
    ("tools/**", FULL, "CI and release tools"),
    ("tutorials/**", FULL, "notebooks CI executes, and their checked Markdown"),
    ("benchmarks/**", FULL, "benchmark scripts the suite loads"),
    ("examples/**", FULL, "examples the suite runs"),
    ("data/**", FULL, "data the suite reads"),
]

UNKNOWN = "no rule names this path"
REMOVED = "removed; test_api_reference.py checks that links to it resolve"
ZERO_SHA = "0" * 40


class Classified(NamedTuple):
    path: str
    kind: str
    reason: str


def matches(pattern: str, path: str) -> bool:
    """Whether a slash-separated path matches a pattern of segments."""

    def match(pat: list[str], parts: list[str]) -> bool:
        if not pat:
            return not parts
        if pat[0] == "**":
            return any(match(pat[1:], parts[i:]) for i in range(len(parts) + 1))
        return bool(parts) and fnmatch.fnmatchcase(parts[0], pat[0]) and match(pat[1:], parts[1:])

    return match(pattern.split("/"), path.split("/"))


def classify_path(path: str, removed: bool = False) -> Classified:
    """The path's class by the first rule it matches.

    Removing a page no check reads can still break a link in a page one does:
    the link test only asks whether the target exists, which opens nothing,
    so the file audit cannot see that it depends on the page.
    """
    for pattern, kind, reason in RULES:
        if matches(pattern, path):
            return Classified(path, CHECKED, REMOVED) if removed and kind == DOCS else Classified(path, kind, reason)
    return Classified(path, FULL, UNKNOWN)


def decide(paths: list[str], removed: Collection[str] = ()) -> tuple[str, list[Classified]]:
    """The change's decision and each path's class; `removed` are the `paths` it deletes. No paths is `full`."""
    classified = [classify_path(path, path in removed) for path in paths]
    kinds = {p.kind for p in classified}
    if kinds == {DOCS}:
        return "docs-only", classified
    if kinds and kinds <= {DOCS, CHECKED}:
        return "docs-checks", classified
    return FULL, classified


def changed_paths(base: str, head: str, cwd: str | None = None, only: str = "") -> list[str] | None:
    """The paths changed between two commits, renames split; None if git cannot tell.

    `only` keeps the paths with those `git diff --diff-filter` statuses.
    """
    if not base or not head or base == ZERO_SHA or head == ZERO_SHA:
        return None
    try:
        out = subprocess.run(
            ["git", "diff", "-z", "--no-renames", "--name-only", *([f"--diff-filter={only}"] if only else []), base, head, "--"],
            cwd=cwd,
            capture_output=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]


def decide_diff(base: str, head: str, cwd: str | None = None) -> tuple[str, list[Classified]] | None:
    """The decision for the change between two commits; None if git cannot tell."""
    paths, removed = changed_paths(base, head, cwd), changed_paths(base, head, cwd, only="D")
    return None if paths is None or removed is None else decide(paths, removed)


def report(decision: str, classified: list[Classified], why: str | None = None) -> None:
    for p in classified:
        print(f"{p.kind:7}  {p.path}  ({p.reason})")
    if why:
        print(f"full: {why}")
    print(f"decision={decision}")


def history(rev_range: str, cwd: str | None = None) -> int:
    log = subprocess.run(
        ["git", "log", "--first-parent", "--format=%H%x09%s", rev_range],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    counts = {"docs-only": 0, "docs-checks": 0, FULL: 0}
    for line in log.splitlines():
        sha, _, subject = line.partition("\t")
        decided = decide_diff(f"{sha}^", sha, cwd)
        decision = decided[0] if decided is not None else FULL
        counts[decision] += 1
        print(f"{decision:11}  {sha[:12]}  {subject}")
    total = sum(counts.values())
    print(f"{total} commits: {counts['docs-only']} docs-only, {counts['docs-checks']} docs-checks, {counts[FULL]} full")
    return 0


def audit(reports: list[str]) -> int:
    """Check each `path<TAB>reader` line; the reader is a test file, or `file::test` while a test ran."""
    lines = {line for report in reports for line in Path(report).read_text(encoding="utf-8").splitlines() if line.strip()}
    reads = sorted({(path, reader) for path, _, reader in (line.partition("\t") for line in lines)})
    problems = []
    for path, reader in reads:
        kind = classify_path(path).kind
        if kind == DOCS:
            problems.append(f"{reader or 'a check'} read {path}, which the rules say no check reads")
        elif kind == CHECKED and reader not in DOCS_TESTS and reader.partition("::")[0] not in DOCS_TESTS:
            problems.append(f"{reader or 'a check'} read {path}, but DOCS_TESTS does not name it")
    print(f"{len({path for path, _ in reads})} tracked files opened, {len(problems)} reads the rules would skip")
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"classify", "diff", "history", "docs-tests", "audit"}:
        print(__doc__, file=sys.stderr)
        return 2
    command, args = argv[0], argv[1:]
    if command == "classify":
        decision, classified = decide(args)
        report(decision, classified, None if args else "no paths given")
        return 0
    if command == "diff" and len(args) == 2:
        decided = decide_diff(*args)
        if decided is None:
            report(FULL, [], f"git cannot list the paths between {args[0]} and {args[1]}")
            return 0
        decision, classified = decided
        report(decision, classified, None if classified else "the diff lists no paths")
        return 0
    if command == "history" and len(args) == 1:
        return history(args[0])
    if command == "docs-tests" and not args:
        print(" ".join(DOCS_TESTS))
        return 0
    if command == "audit" and args:
        return audit(args)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
