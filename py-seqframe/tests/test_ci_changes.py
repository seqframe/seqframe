"""The change classifier for change-aware CI, tools/ci_changes.py (#442).

A change is `docs-only` only when every path it touches is documentation that
no check reads, and `docs-checks` when tests read some of it; anything else,
including a path no rule names, an empty change and a diff git cannot
produce, is `full`. ci.yml skips jobs by that decision
(docs/CI_CHANGE_AWARE.md). These tests hold the fail-closed rules, the rename
handling of the diff, and the file audit that checks the rules against what a
test run reads (tools/pytest_file_audit.py).
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = REPO_ROOT / "tools"

spec = importlib.util.spec_from_file_location("ci_changes", TOOLS / "ci_changes.py")
assert spec is not None and spec.loader is not None
changes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(changes)


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("docs/**/*.md", "docs/a.md", True),
        ("docs/**/*.md", "docs/adr/0001.md", True),
        ("docs/**/*.md", "docs/a.png", False),
        ("docs/**/*.md", "src/docs/a.md", False),
        ("docs/**/*.md", "Docs/a.md", False),
        ("src/**", "src/lib.rs", True),
        ("src/**", "src", True),
        ("src/**", "srcx/lib.rs", False),
        ("README.md", "docs/README.md", False),
        (".github/ISSUE_TEMPLATE/*", ".github/ISSUE_TEMPLATE/bug_report.yml", True),
        (".github/ISSUE_TEMPLATE/*", ".github/ISSUE_TEMPLATE/sub/x.yml", False),
    ],
)
def test_patterns_match_by_segment(pattern, path, expected):
    assert changes.matches(pattern, path) is expected


@pytest.mark.parametrize(
    "paths",
    [
        ["docs/CI_CONCURRENCY.md"],
        ["docs/adr/0001-x.md", "docs/USER_MODEL.cn.md", "CHANGELOG.md"],
        ["CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md", "AGENTS.md", "CLAUDE.md"],
        [".github/ISSUE_TEMPLATE/bug_report.yml"],
        ["docs/proposals/v0.6/notes.md"],
        ["skills/README.md", "skills/seqframe/SKILL.md", "skills/seqframe/references/limits.md"],
    ],
)
def test_documentation_no_check_reads_is_docs_only(paths):
    assert changes.decide(paths)[0] == "docs-only"


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "docs/proposals/v0.5/contract/overview.md",
        "docs/proposals/v0.5/contract/new-page.md",
        "docs/proposals/v0.5/review/impact-map.md",
        "docs/proposals/v0.5/review/inventory.md",
        "docs/proposals/v0.5/README.md",
        "docs/reference/api.md",
        "docs/reference/api.toml",
        "docs/reference/limitations.md",
        "docs/api.md",
        "docs/api.cn.md",
        "docs/README.md",
        "docs/archive/pre-v0.5-api.md",
    ],
)
def test_documentation_tests_read_runs_those_tests_even_beside_other_documentation(path):
    assert changes.decide([path])[0] == "docs-checks"
    assert changes.decide(["docs/CI_CONCURRENCY.md", path, "CHANGELOG.md"])[0] == "docs-checks"


@pytest.mark.parametrize(
    "path",
    [
        # Packaged, or compiled into a Rust test.
        "LICENSE",
        "docs/proposals/v0.5/review/trade-offs.md",
        # Code, configuration, lockfiles, CI.
        "src/lib.rs",
        "py-seqframe/seqframe/core.py",
        "py-seqframe/seqframe/seqframe_core.pyi",
        "py-seqframe/tests/test_x.py",
        "Cargo.toml",
        "Cargo.lock",
        "rust-toolchain.toml",
        "pyproject.toml",
        "uv.lock",
        "pyrightconfig.json",
        ".github/workflows/ci.yml",
        ".github/workflows/new.yml",
        "tools/ci_gate.py",
        "tutorials/en/01.ipynb",
        "tutorials/markdown/en/01.md",
        "benchmarks/README.md",
        "examples/country.py",
        "data/sample.csv",
        # Paths no rule names.
        ".gitattributes",
        ".gitignore",
        ".opencode/blog/x.md",
        "docs/diagram.png",
        "Docs/x.md",
        "NEW_TOP_LEVEL.md",
        "skills/evals/check.py",
        "skills/evals/tasks.json",
        ".github/CODEOWNERS",
    ],
)
def test_anything_else_runs_everything_even_beside_documentation(path):
    assert changes.decide([path])[0] == "full"
    assert changes.decide(["docs/CI_CONCURRENCY.md", path, "README.md"])[0] == "full"


def test_a_file_compiled_into_the_rust_tests_runs_everything():
    # The docs-checks job runs no Rust test, and the file audit cannot see
    # what include_str! reads.
    included = {
        os.path.relpath(source.parent / name, REPO_ROOT)
        for source in (REPO_ROOT / "src").rglob("*.rs")
        for name in re.findall(r'include_(?:str|bytes)!\(\s*"([^"]+)"', source.read_text(encoding="utf-8"))
    }
    assert "docs/proposals/v0.5/review/trade-offs.md" in included
    assert {path for path in included if changes.classify_path(path).kind != changes.FULL} == set()


def test_the_docs_tests_exist(capsys):
    assert changes.main(["docs-tests"]) == 0
    assert capsys.readouterr().out.split() == changes.DOCS_TESTS
    for selected in changes.DOCS_TESTS:
        file, _, test = selected.partition("::")
        text = (REPO_ROOT / file).read_text(encoding="utf-8")
        assert not test or re.search(rf"^def {test}\(", text, re.MULTILINE), selected


def test_a_path_no_rule_names_says_so():
    assert changes.classify_path("new/file").reason == changes.UNKNOWN


def test_no_paths_is_full():
    assert changes.decide([])[0] == "full"


# The diff between two commits.


def git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "src").mkdir()
    (repo / "docs").mkdir()
    (repo / "src" / "lib.rs").write_text("fn main() {}\n" * 20)
    (repo / "docs" / "a.md").write_text("# A\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def test_a_documentation_edit_is_docs_only(repo):
    base = git(repo, "rev-parse", "HEAD")
    (repo / "docs" / "a.md").write_text("# A, edited\n")
    head = commit(repo, "docs")
    paths = changes.changed_paths(base, head, str(repo))
    assert paths == ["docs/a.md"]
    assert changes.decide(paths)[0] == "docs-only"


def test_moving_source_into_docs_counts_the_source_path(repo):
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "mv", "src/lib.rs", "docs/lib.md")
    head = commit(repo, "move")
    paths = changes.changed_paths(base, head, str(repo))
    assert sorted(paths) == ["docs/lib.md", "src/lib.rs"]
    assert changes.decide(paths)[0] == "full"


def test_removing_or_renaming_a_page_no_check_reads_runs_the_link_tests(repo, capsys, monkeypatch):
    # README.md is not in the change, so nothing but the removal says that the
    # link it now breaks needs checking.
    (repo / "README.md").write_text("[A](docs/a.md)\n")
    base = commit(repo, "link")
    git(repo, "mv", "docs/a.md", "docs/b.md")
    renamed = commit(repo, "rename")
    git(repo, "rm", "-q", "docs/b.md")
    removed = commit(repo, "remove")
    monkeypatch.chdir(repo)
    for change in ((base, renamed), (renamed, removed)):
        assert changes.main(["diff", *change]) == 0
        out = capsys.readouterr().out
        assert out.splitlines()[-1] == "decision=docs-checks"
        assert changes.REMOVED in out
    assert changes.history(f"{base}..{removed}", str(repo)) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "2 commits: 0 docs-only, 2 docs-checks, 0 full"
    # That decision runs test_links_resolve, with the rest of its file.
    assert "py-seqframe/tests/test_api_reference.py" in changes.DOCS_TESTS


def test_removing_a_path_that_runs_everything_still_does():
    assert changes.decide(["src/lib.rs"], ["src/lib.rs"])[0] == "full"
    assert changes.decide(["docs/a.md", "new/file"], ["docs/a.md", "new/file"])[0] == "full"


def test_a_path_with_unusual_characters_is_read_whole(repo):
    base = git(repo, "rev-parse", "HEAD")
    (repo / "docs" / "a \"b\"\tc.md").write_text("x\n")
    head = commit(repo, "odd name")
    assert changes.changed_paths(base, head, str(repo)) == ['docs/a "b"\tc.md']


@pytest.mark.parametrize("base", ["0" * 40, "", "no-such-revision", "1234567890abcdef1234567890abcdef12345678"])
def test_a_diff_git_cannot_produce_is_none(repo, base):
    assert changes.changed_paths(base, "HEAD", str(repo)) is None


def test_the_diff_command_runs_everything_when_git_cannot_tell(repo, capsys, monkeypatch):
    monkeypatch.chdir(repo)
    assert changes.main(["diff", "0" * 40, "HEAD"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[-1] == "decision=full"
    assert "git cannot list the paths" in out


def test_history_classifies_each_first_parent_commit(repo, capsys):
    (repo / "docs" / "a.md").write_text("# A, edited\n")
    commit(repo, "a docs change")
    (repo / "src" / "lib.rs").write_text("fn main() { }\n")
    commit(repo, "a source change")
    (repo / "README.md").write_text("# R\n")
    commit(repo, "a readme change")
    root = git(repo, "rev-list", "--max-parents=0", "HEAD")
    assert changes.history(f"{root}..HEAD", str(repo)) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("docs-checks") and lines[0].endswith("a readme change")
    assert lines[1].startswith("full") and lines[1].endswith("a source change")
    assert lines[2].startswith("docs-only") and lines[2].endswith("a docs change")
    assert lines[3] == "3 commits: 1 docs-only, 1 docs-checks, 1 full"


# The file audit: what each test of a run reads, against the rules.

TESTS = "py-seqframe/tests"


def test_the_audit_passes_the_reads_the_rules_know_of(tmp_path):
    one, two = tmp_path / "gw0.txt", tmp_path / "gw1.txt"
    one.write_text(
        f"README.md\t{TESTS}/test_release_tools.py::test_x\n"
        f"README.md\t{TESTS}/test_declared_order.py::test_readme_quickstart\n"
        f"src/lib.rs\t{TESTS}/test_other.py\n"
    )
    two.write_text(f"docs/proposals/v0.5/contract/overview.md\t{TESTS}/literal_grid/test_contract.py\n\n")
    assert changes.main(["audit", str(one), str(two)]) == 0


@pytest.mark.parametrize(
    ("read", "message"),
    [
        # Documentation the rules say no check reads, whoever reads it.
        (f"docs/CI_CONCURRENCY.md\t{TESTS}/test_api_reference.py::test_x", "test_api_reference.py::test_x read docs/CI_CONCURRENCY.md"),
        # Documentation tests read, by a test the docs-checks job does not
        # run: another file, another test of a file listed by test, that
        # file's import, and a read outside any test.
        (f"README.md\t{TESTS}/test_new.py::test_x", "test_new.py::test_x read README.md"),
        (f"README.md\t{TESTS}/test_declared_order.py::test_other", "test_declared_order.py::test_other read README.md"),
        (f"README.md\t{TESTS}/test_declared_order.py", "test_declared_order.py read README.md"),
        ("README.md\t", "a check read README.md"),
    ],
    ids=["unread-page", "other-file", "other-test", "import", "no-test"],
)
def test_the_audit_fails_on_a_read_a_documentation_change_would_skip(tmp_path, capsys, read, message):
    report = tmp_path / "gw0.txt"
    report.write_text(f"src/lib.rs\t{TESTS}/test_other.py\n{read}\n")
    assert changes.main(["audit", str(report)]) == 1
    assert message in capsys.readouterr().err


@pytest.mark.parametrize("job", ["docs-checks", "build-and-test"])
def test_each_job_that_runs_the_tests_audits_what_they_read(job):
    # A documentation change can make a test read a new page, by linking to
    # one of its anchors, so docs-checks needs the audit as the full run does.
    text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    body = re.split(r"^  ([\w-]+):$", text, flags=re.MULTILINE)
    steps = body[body.index(job) + 1]
    run = steps.index('-p tools.pytest_file_audit --file-audit "$RUNNER_TEMP/file-audit"\n')
    assert steps.index('tools/ci_changes.py audit "$RUNNER_TEMP"/file-audit/*.txt\n') > run


def test_the_audit_plugin_records_the_tracked_files_and_the_test_that_opened_each(repo, tmp_path):
    (repo / "notes.txt").write_text("untracked\n")
    (repo / "test_reads.py").write_text(
        "import os\n"
        "from pathlib import Path\n"
        "import pytest\n"
        "Path('docs/b.md').read_text()\n"
        "@pytest.mark.parametrize('x', ['a::b', '[c]'])\n"
        "def test_reads(x):\n"
        "    Path('docs/a.md').read_text()\n"
        "    Path('notes.txt').read_text()\n"
        "    os.close(os.open('src/lib.rs', os.O_RDONLY))\n"
    )
    (repo / "docs" / "b.md").write_text("# B\n")
    git(repo, "add", "test_reads.py", "docs/b.md")
    out = tmp_path / "audit"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "pytest_file_audit",
         "--rootdir", str(repo), "--file-audit", str(out), "test_reads.py"],
        cwd=repo,
        # Not as an xdist worker, whatever runs this test.
        env={**{k: v for k, v in os.environ.items() if k != "PYTEST_XDIST_WORKER"}, "PYTHONPATH": str(TOOLS)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    reports = list(out.glob("*.txt"))
    assert [p.name for p in reports] == ["main.txt"]
    opened = reports[0].read_text().splitlines()
    assert {"docs/a.md\ttest_reads.py::test_reads", "src/lib.rs\ttest_reads.py::test_reads"} <= set(opened)
    assert "docs/b.md\ttest_reads.py" in opened
    assert not any(line.startswith("notes.txt") for line in opened)
    assert changes.main(["audit", str(reports[0])]) == 1
