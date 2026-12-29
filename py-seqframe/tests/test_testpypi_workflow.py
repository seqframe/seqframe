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


def test_compute_dev_version_bumps_patch_when_release_tag_exists():
    assert dev_version.compute_dev_version("0.3.0", 1798523834, {"v0.2.1", "v0.3.0"}) == "0.3.1.dev1798523834"


def test_compute_dev_version_uses_base_when_release_tag_is_absent():
    assert dev_version.compute_dev_version("0.4.0", 1798523834, {"v0.3.0"}) == "0.4.0.dev1798523834"


def test_compute_dev_version_supports_untagged_prerelease():
    assert dev_version.compute_dev_version("0.4.0a1", 1798523834, {"v0.3.0"}) == "0.4.0a1.dev1798523834"
    assert dev_version.compute_dev_version("0.4.0b2", 1798523835, set()) == "0.4.0b2.dev1798523835"
    assert dev_version.compute_dev_version("0.4.0rc1", 1798523836, set()) == "0.4.0rc1.dev1798523836"


def test_compute_dev_version_rejects_tagged_prerelease():
    with pytest.raises(SystemExit, match="v0.4.0a1 already exists"):
        dev_version.compute_dev_version("0.4.0a1", 1798523834, {"v0.4.0a1"})


@pytest.mark.parametrize("timestamp", [0, -1, -100])
def test_compute_dev_version_rejects_non_positive_timestamp(timestamp):
    with pytest.raises(SystemExit, match="timestamp"):
        dev_version.compute_dev_version("0.3.0", timestamp, set())


@pytest.mark.parametrize("base", ["0.3", "0.3.0.dev1", "0.3.0-dev.1", "0.3.0+local", "invalid"])
def test_compute_dev_version_rejects_unsupported_formats(base):
    with pytest.raises(SystemExit, match="unsupported base version"):
        dev_version.compute_dev_version(base, 1, set())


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

    stamped = dev_version.stamp(pyproject, timestamp=1798523834, tags={"v0.3.0"})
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

    stamped = dev_version.stamp(pyproject, timestamp=1798523834, tags=set())
    assert stamped == f"{base}.dev1798523834"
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
        """An annotated tag, as every release tag is; it records when it was created."""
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
    release = main_branch.push("0.3.0", 1798520000)
    main_branch.tag("v0.3.0", release, 1798521000)
    a = main_branch.push("0.3.0", 1798523834)
    b = main_branch.push("0.3.0", 1798524154)

    first_a, published_b, rerun_a = (main_branch.run_sdist(sha) for sha in (a, b, a))
    assert first_a == Version("0.3.1.dev1798523834")
    assert published_b == Version("0.3.1.dev1798524154")
    assert rerun_a == first_a < published_b


@pytest.mark.parametrize("tagged", range(4), ids=["parent", "retried", "newer", "tip"])
def test_release_tagged_after_a_push_does_not_change_its_version(main_branch, tagged):
    """The tag may be on any commit, as v0.3.0 was put on one with two newer pushes after it."""
    pushes = [main_branch.push("0.3.0", date) for date in (1798520000, 1798523834, 1798524154, 1798525000)]
    published = [main_branch.run_sdist(sha) for sha in pushes]
    assert published == sorted(set(published))

    main_branch.tag("v0.3.0", pushes[tagged], 1798525500)
    after_release = main_branch.push("0.3.0", 1798526000)

    assert [main_branch.run_sdist(sha) for sha in pushes] == published
    assert published[-1] < Version("0.3.0")
    assert main_branch.run_sdist(after_release) == Version("0.3.1.dev1798526000") > Version("0.3.0")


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
        stamped = dev_version.compute_dev_version(base, 1798523834, set())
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


def test_concurrency_cancels_only_pull_requests():
    conc = _top_level(WORKFLOW_TEXT, "concurrency")
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in conc
    assert "github.event.pull_request.number" in conc
    assert "github.run_id" in conc
    assert "github.ref" in conc
