"""Unit tests for tools/dev_version.py, tools/old_dev_builds.py and .github/workflows/testpypi.yml."""

from __future__ import annotations

import http.client
import importlib.util
import io
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest
from packaging.version import Version

from .test_ci_concurrency import Actions, Run, concurrency_keys, pr, push, top_level_block

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "testpypi.yml"
WORKFLOW_TEXT = WORKFLOW_PATH.read_text(encoding="utf-8")


def _load_tool(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "tools" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dev_version = _load_tool("dev_version")
pending_uploads = _load_tool("pending_uploads")
old_dev_builds = _load_tool("old_dev_builds")


def _uncommented(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def _top_level(text: str, key: str) -> str:
    match = re.search(rf"^{key}:\n((?:[ #].*\n|\n)*)", text, re.MULTILINE)
    assert match, key
    return _uncommented(match.group(1))


def _jobs(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in re.finditer(
        r"^  ([\w-]+):\n((?:    .*\n|\s*\n|  #.*\n)*)",
        _top_level(text, "jobs") + "\n",
        re.MULTILINE,
    ):
        found[match.group(1)] = match.group(2)
    return found


def _key(job: str, name: str) -> str | None:
    match = re.search(rf"^    {name}: (.+)$", job, re.MULTILINE)
    return match.group(1).strip() if match else None


JOBS = _jobs(WORKFLOW_TEXT)


# --------------------------------------------------------------------------
# tools/dev_version.py
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("base", "expected"),
    [
        ("0.3.0", "0.3.1.dev1798523834"),
        ("0.3.9", "0.3.10.dev1798523834"),
        ("0.4.0a1", "0.4.0a2.dev1798523834"),
        ("0.4.0b9", "0.4.0b10.dev1798523834"),
        ("0.4.0rc1", "0.4.0rc2.dev1798523834"),
    ],
)
def test_compute_dev_version_is_a_dev_version_of_the_next_one(base, expected):
    assert dev_version.compute_dev_version(base, 1798523834) == expected
    assert Version(expected) > Version(base)


@pytest.mark.parametrize("timestamp", [0, -1, -100])
def test_compute_dev_version_rejects_non_positive_timestamp(timestamp):
    with pytest.raises(SystemExit, match="timestamp"):
        dev_version.compute_dev_version("0.3.0", timestamp)


@pytest.mark.parametrize("base", ["0.3", "0.3.0.dev1", "0.3.0-dev.1", "0.3.0+local", "invalid"])
def test_compute_dev_version_rejects_unsupported_formats(base):
    with pytest.raises(SystemExit, match="unsupported base version"):
        dev_version.compute_dev_version(base, 1)


def test_rewrite_project_version_updates_only_project_section():
    sample = (
        '[build-system]\n'
        'requires = ["maturin"]\n'
        '\n'
        '[project]\n'
        'name = "seqframe"\n'
        '# Keep this comment\n'
        'version = "0.3.0"  # release version\n'
        '\n'
        '[tool.other]\n'
        'version = "9.9.9"\n'
    )
    updated = dev_version.rewrite_project_version(sample, "0.3.1.dev12")
    assert updated == (
        '[build-system]\n'
        'requires = ["maturin"]\n'
        '\n'
        '[project]\n'
        'name = "seqframe"\n'
        '# Keep this comment\n'
        'version = "0.3.1.dev12"  # release version\n'
        '\n'
        '[tool.other]\n'
        'version = "9.9.9"\n'
    )
    parsed = tomllib.loads(updated)
    assert parsed["project"]["version"] == "0.3.1.dev12"
    assert parsed["tool"]["other"]["version"] == "9.9.9"


def test_rewrite_project_version_requires_single_entry():
    missing = '[project]\nname = "seqframe"\n'
    with pytest.raises(SystemExit, match="found 0"):
        dev_version.rewrite_project_version(missing, "0.3.1.dev1")

    duplicate = '[project]\nversion = "0.3.0"\nversion = "0.3.1"\n'
    with pytest.raises(SystemExit, match="found 2"):
        dev_version.rewrite_project_version(duplicate, "0.3.1.dev1")


def _write_pyproject(directory: Path, version: str) -> Path:
    pyproject = directory / "pyproject.toml"
    pyproject.write_text(f'[project]\nname = "seqframe"\nversion = "{version}"\n', encoding="utf-8")
    return pyproject


def _assert_accepted_by_pending_uploads(version: str) -> None:
    names = [
        f"seqframe-{version}-cp313-abi3-manylinux_2_28_x86_64.whl",
        f"seqframe-{version}-cp313-abi3-manylinux_2_28_aarch64.whl",
    ]
    assert pending_uploads.release_version(names) == version


def test_stamp_rewrites_pyproject_and_emits_output(tmp_path, monkeypatch):
    pyproject = _write_pyproject(tmp_path, "0.3.0")
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    stamped = dev_version.stamp(pyproject, timestamp=1798523834)
    assert stamped == "0.3.1.dev1798523834"
    assert tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"] == "0.3.1.dev1798523834"
    assert output.read_text(encoding="utf-8") == "version=0.3.1.dev1798523834\n"
    _assert_accepted_by_pending_uploads(stamped)


def test_stamp_accepts_the_real_pyproject(tmp_path, monkeypatch):
    """Whatever version the repository is at, its manifest can be stamped."""
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"), encoding="utf-8")
    base = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)

    stamped = dev_version.stamp(pyproject, timestamp=1798523834)
    assert Version(stamped) > Version(base)
    assert Version(stamped).dev == 1798523834
    assert tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"] == stamped
    _assert_accepted_by_pending_uploads(stamped)


class _MainBranch:
    """A git repository standing in for main, stamped the way the sdist job does."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.git("init", "--quiet")

    def git(self, *args: str, date: int = 0) -> str:
        env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
            "GIT_AUTHOR_DATE": f"@{date} +0000",
            "GIT_COMMITTER_DATE": f"@{date} +0000",
        }
        return subprocess.run(
            ["git", *args], cwd=self.path, env=env, capture_output=True, text=True, check=True
        ).stdout.strip()

    def tag(self, name: str, sha: str, date: int) -> None:
        """An annotated tag, as every release tag is, that carries ``date`` whenever it arrives."""
        self.git("tag", "--annotate", "-m", name, name, sha, date=date)

    def push(self, version: str, date: int) -> str:
        _write_pyproject(self.path, version)
        self.git("add", "pyproject.toml")
        self.git("commit", "--quiet", "--allow-empty", "-m", "change", date=date)
        return self.git("rev-parse", "HEAD")

    def run_sdist(self, sha: str) -> Version:
        """What the sdist job stamps for ``sha``, on a first attempt or a re-run."""
        self.git("checkout", "--quiet", "--force", "--detach", sha)
        return Version(dev_version.stamp(self.path / "pyproject.toml"))


@pytest.fixture
def main_branch(tmp_path, monkeypatch) -> _MainBranch:
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return _MainBranch(tmp_path)


def test_rerun_of_an_older_push_does_not_outrank_a_newer_one(main_branch):
    a = main_branch.push("0.3.0", 1798523834)
    b = main_branch.push("0.3.0", 1798524154)

    first_a, published_b, rerun_a = (main_branch.run_sdist(sha) for sha in (a, b, a))
    assert first_a == Version("0.3.1.dev1798523834")
    assert published_b == Version("0.3.1.dev1798524154")
    assert rerun_a == first_a < published_b


@pytest.mark.parametrize("tagged", range(3), ids=["parent", "retried", "newer"])
@pytest.mark.parametrize("created", [1798521000, 1798525500], ids=["created-before", "created-after"])
def test_release_tag_that_arrives_after_the_builds_changes_no_version(main_branch, tagged, created):
    """A tag can be created before the builds and pushed after them, and be on any commit."""
    pushes = [main_branch.push("0.3.0", date) for date in (1798520000, 1798523834, 1798524154)]
    published = [main_branch.run_sdist(sha) for sha in pushes]

    main_branch.tag("v0.3.0", pushes[tagged], created)
    assert [main_branch.run_sdist(sha) for sha in pushes] == published


def test_versions_follow_the_commits_across_version_bumps(main_branch):
    bases = ("0.3.0", "0.3.0", "0.4.0a1", "0.4.0a2", "0.4.0rc1", "0.4.0", "0.4.1", "0.5.0")
    pushes = [main_branch.push(base, 1798523834 + n) for n, base in enumerate(bases)]
    stamped = [main_branch.run_sdist(sha) for sha in pushes]
    assert stamped == sorted(set(stamped))
    assert all(version > Version(base) for version, base in zip(stamped, bases, strict=True))


def test_commits_with_equal_or_earlier_times_get_increasing_versions(main_branch):
    dates = (1798523834, 1798523834, 1798523834, 1798523800, 1798524154)
    pushes = [main_branch.push("0.3.0", date) for date in dates]
    stamped = [main_branch.run_sdist(sha) for sha in pushes]
    assert [version.dev for version in stamped] == [1798523834, 1798523835, 1798523836, 1798523837, 1798524154]
    assert main_branch.run_sdist(pushes[1]) == stamped[1]


# --------------------------------------------------------------------------
# tools/old_dev_builds.py
# --------------------------------------------------------------------------


@pytest.fixture
def index(monkeypatch, tmp_path):
    """Serves ``releases`` as TestPyPI's project JSON; returns it and the job summary's path."""
    releases: dict[str, list[dict[str, int]]] = {}
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(
        old_dev_builds.urllib.request,
        "urlopen",
        lambda request, timeout: io.BytesIO(json.dumps({"releases": releases}).encode()),
    )
    return releases, summary


def _run_old_dev_builds(keep: int, warn_above: int) -> int:
    return old_dev_builds.main(["https://test.pypi.org", "--keep", str(keep), "--warn-above", str(warn_above)])


def test_old_dev_builds_lists_all_but_the_latest(index, capsys):
    releases, summary = index
    wheels = [{"size": 29_000_000}, {"size": 31_000_000}]
    # The latest build is the one of the latest commit: here not the highest string,
    # and one build's base version sorts below an older one's.
    for version in ("0.3.1.dev999", "0.4.0a1.dev2000", "0.3.1.dev3000", "0.3.1.dev1000"):
        releases[version] = wheels
    releases["0.3.0"] = wheels  # a tagged release is never listed
    releases["0.3.1.dev500"] = []  # nor a build whose files are gone

    assert _run_old_dev_builds(keep=2, warn_above=3) == 0
    out = capsys.readouterr().out
    assert "holds 4 dev builds, 240 MB" in out
    assert "::warning title=Old dev builds to delete::" in out
    text = summary.read_text(encoding="utf-8")
    assert re.findall(r"^- `(.+)`$", text, re.MULTILINE) == ["0.3.1.dev1000", "0.3.1.dev999"]
    assert "frees 120 MB" in text
    assert "https://test.pypi.org/manage/project/seqframe/releases/" in text


def test_old_dev_builds_is_quiet_up_to_the_threshold(index, capsys):
    releases, summary = index
    releases.update({f"0.3.1.dev{n}": [{"size": 1}] for n in range(1, 4)})
    assert _run_old_dev_builds(keep=2, warn_above=3) == 0
    assert "::warning" not in capsys.readouterr().out
    assert not summary.exists()


def _unreachable(request, timeout):
    raise old_dev_builds.urllib.error.URLError("down")


def _cut_off(request, timeout):
    """A 200 response whose connection closes before the promised body is complete."""

    class Socket:
        def makefile(self, mode):
            return io.BytesIO(b'HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n{"releases":')

    response = http.client.HTTPResponse(Socket())  # type: ignore[arg-type]
    response.begin()
    return response


@pytest.mark.parametrize("urlopen", [_unreachable, _cut_off])
def test_old_dev_builds_does_not_fail_when_the_index_cannot_be_read(monkeypatch, capsys, urlopen):
    monkeypatch.setattr(old_dev_builds.urllib.request, "urlopen", urlopen)
    assert _run_old_dev_builds(keep=2, warn_above=3) == 0
    assert "::warning title=Dev builds not counted::" in capsys.readouterr().out


@pytest.mark.parametrize(("keep", "warn_above"), [(0, 5), (6, 5)])
def test_old_dev_builds_rejects_a_threshold_below_keep(keep, warn_above):
    with pytest.raises(SystemExit):
        _run_old_dev_builds(keep, warn_above)


def test_old_dev_builds_recognizes_stamped_versions():
    for base in ("0.3.0", "0.4.0a1", "0.4.0rc2"):
        stamped = dev_version.compute_dev_version(base, 1798523834)
        assert old_dev_builds.DEV_VERSION_RE.fullmatch(stamped), stamped


# --------------------------------------------------------------------------
# .github/workflows/testpypi.yml
# --------------------------------------------------------------------------


def test_workflow_name_and_triggers():
    assert re.search(r"^name: TestPyPI$", WORKFLOW_TEXT, re.MULTILINE)
    on_block = _top_level(WORKFLOW_TEXT, "on")
    assert re.findall(r"^  (\w+):", on_block, re.MULTILINE) == ["push", "pull_request", "workflow_dispatch"]
    assert "    branches: [main]\n" in on_block
    assert "tags:" not in on_block
    assert "      - .github/workflows/testpypi.yml\n" in on_block
    assert "      - tools/dev_version.py\n" in on_block


def test_workflow_jobs_timeouts_and_guards():
    assert list(JOBS) == ["sdist", "wheels", "publish-testpypi"]
    uncommented = _uncommented(WORKFLOW_TEXT)
    assert "continue-on-error" not in uncommented
    assert "actions/cache" not in uncommented
    for name, job in JOBS.items():
        minutes = _key(job, "timeout-minutes")
        assert minutes is not None and minutes.isdigit(), f"{name} missing timeout-minutes"
    assert "run: python3 tools/dev_version.py stamp --pyproject pyproject.toml\n" in JOBS["sdist"]
    assert "--run-number" not in _uncommented(JOBS["sdist"])
    # The version comes from the commit's history, which a shallow clone lacks.
    assert "          fetch-depth: 0\n" in JOBS["sdist"]
    # A re-run of the publish job alone reuses the wheels and the version of the first attempt.
    assert "dev_version.py" not in JOBS["wheels"] + JOBS["publish-testpypi"]


def test_wheels_builds_only_linux_abi3_with_pinned_toolchain():
    wheels = JOBS["wheels"]
    listed = re.findall(r"^          - \{ (.+) \}$", wheels, re.MULTILINE)
    assert listed == [
        'os: ubuntu-24.04, target: x86_64, manylinux: "2_28"',
        'os: ubuntu-24.04-arm, target: aarch64, manylinux: "2_28"',
    ]
    assert "macos" not in _uncommented(wheels).lower()
    assert "build/rust-toolchain.toml" in wheels
    assert "rust-toolchain: ${{ steps.toolchain.outputs.channel }}" in wheels
    assert "args: --release --out dist --features pyo3/abi3-py313 -i python3.13\n" in wheels
    assert "seqframe-${{ needs.sdist.outputs.version }}-cp313-abi3-manylinux_2_28_*.whl) ;;" in wheels


def test_wheels_isolates_sparse_checkout_from_build_directory():
    wheels = JOBS["wheels"]
    assert "          path: repo\n" in wheels
    assert "          sparse-checkout-cone-mode: false\n" in wheels
    assert "repo/tools/quickstart_smoke.py --requirement repo/README.md" in wheels
    assert "$GITHUB_WORKSPACE/repo/tools/quickstart_smoke.py" in wheels
    assert "$GITHUB_WORKSPACE/repo/README.md" in wheels
    assert '"${requirement} @ file://${wheel}"' in wheels


def test_publish_testpypi_targets_only_main_and_testpypi_wheels():
    publish = JOBS["publish-testpypi"]
    assert _key(publish, "if") == "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    assert _key(publish, "needs") == "[sdist, wheels]"
    assert "name: testpypi\n" in publish
    assert "repository-url: https://test.pypi.org/legacy/\n" in publish
    assert "https://pypi.org" not in _uncommented(WORKFLOW_TEXT)
    assert "pattern: wheels-*" in publish
    assert "name: sdist" not in publish
    assert "python3 tools/pending_uploads.py prune https://test.pypi.org dist upload" in publish
    verify = publish.index("python3 tools/pending_uploads.py verify https://test.pypi.org dist")
    # The advisory count comes last, so it runs only once the upload is verified.
    assert publish.index("python3 tools/old_dev_builds.py https://test.pypi.org") > verify
    assert re.search(r'^          KEEP: "10"$', publish, re.MULTILINE)


@pytest.fixture
def actions() -> Actions:
    """GitHub's concurrency rule, applied to this workflow's block."""
    assert [depth for depth, _ in concurrency_keys(WORKFLOW_PATH)] == [0]
    return Actions(top_level_block(WORKFLOW_PATH, "concurrency"))


def test_a_burst_of_pushes_to_main_collapses_into_the_latest(actions):
    for label in ("main @ 1", "main @ 2", "main @ 3"):
        actions.queue(push(label))
    assert [run.label for run in actions.running.values()] == ["main @ 1"]
    actions.finish_all()
    assert actions.cancelled == ["main @ 2"]
    assert actions.finished == ["main @ 1", "main @ 3"]


def test_a_new_push_to_a_pull_request_cancels_only_its_own_run(actions):
    for run in (push("main @ 1"), pr(7, "PR 7 @ a"), pr(8, "PR 8 @ a"), pr(7, "PR 7 @ b")):
        actions.queue(run)
    actions.finish_all()
    assert actions.cancelled == ["PR 7 @ a"]
    assert sorted(actions.finished) == ["PR 7 @ b", "PR 8 @ a", "main @ 1"]


def test_resuming_an_old_publish_does_not_displace_the_latest_push(actions):
    old = push("main @ 1")
    actions.queue(old)
    actions.finish("main @ 1")
    actions.queue(push("main @ 2"))
    actions.queue(push("main @ 3"))
    actions.queue(old.rerun())
    actions.finish_all()
    assert actions.cancelled == []
    assert sorted(actions.finished) == ["main @ 1", "main @ 1 re-run", "main @ 2", "main @ 3"]


def test_re_running_an_old_pull_request_commit_does_not_cancel_the_head(actions):
    old = pr(7, "PR 7 @ a")
    for run in (old, pr(7, "PR 7 @ b"), old.rerun()):
        actions.queue(run)
    actions.finish_all()
    assert actions.cancelled == ["PR 7 @ a"]
    assert sorted(actions.finished) == ["PR 7 @ a re-run", "PR 7 @ b"]


def test_manual_runs_neither_wait_nor_displace_anything(actions):
    for run in (push("main @ 1"), push("main @ 2"), Run("manual 1", "workflow_dispatch"), Run("manual 2", "workflow_dispatch")):
        actions.queue(run)
    assert sorted(run.label for run in actions.running.values()) == ["main @ 1", "manual 1", "manual 2"]
    actions.finish_all()
    assert actions.cancelled == []
