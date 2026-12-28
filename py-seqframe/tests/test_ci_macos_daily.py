"""The daily macOS run tests every commit it finds untested, and no commit twice without need (#639).

macos.yml's `new-commits` job decides whether a run tests anything. These
tests evaluate its `if` and run its script as GitHub would, with a stand-in
for `gh` that serves a run history and applies the script's own `--jq` filter
to it. They cannot replace a scheduled run on GitHub.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from .test_ci_concurrency import Expression
from .test_ci_rust_cache import workflow_steps
from .test_ci_timeouts import MACOS

MACOS_YML = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "macos.yml"
[CHECK] = [step for step in workflow_steps(MACOS_YML)["new-commits"] if step.get("id") == "check"]

SHA = "a" * 40

# Serves $RUNS for the one request the script makes, filtered by jq as `gh api --jq` does.
FAKE_GH = """#!/bin/sh
[ -n "$RUNS" ] || { echo "HTTP 502" >&2; exit 1; }
[ "$1" = api ] && [ "$2" = "$EXPECTED_URL" ] && [ "$3" = --jq ] || { echo "unexpected call: $*" >&2; exit 2; }
printf '%s' "$RUNS" | jq -r "$4"
"""


def run(run_id: int, status: str = "completed", conclusion: str | None = "success") -> dict:
    """A run of macos.yml on SHA, as the API lists it."""
    return {"id": run_id, "status": status, "conclusion": conclusion}


def check(tmp_path: Path, history: list[dict] | None, run_id: int) -> tuple[int, str | None]:
    """The script's exit code and its `run` output in run `run_id`; no history is a failing API."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    output = tmp_path / "output"
    output.write_text("")
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "RUNS": "" if history is None else json.dumps({"workflow_runs": history}),
        "EXPECTED_URL": f"repos/owner/repo/actions/workflows/macos.yml/runs?head_sha={SHA}&per_page=100",
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_SHA": SHA,
        "GITHUB_RUN_ID": str(run_id),
        "GITHUB_OUTPUT": str(output),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
    }
    result = subprocess.run(["bash", "-e", "-c", CHECK["run"]], cwd=tmp_path, env=env, capture_output=True, text=True)
    outputs = dict(re.findall(r"^(\w+)=(.*)$", output.read_text(), re.MULTILINE))
    return result.returncode, outputs.get("run")


def suite_runs(tmp_path: Path, history: list[dict], run_id: int, event: str = "schedule", attempt: int = 1) -> bool:
    """Whether the suite jobs run in this attempt: unless the check ran and said `false`."""
    context = {"github": {"event_name": event, "run_attempt": str(attempt)}}
    if not Expression(MACOS["new-commits"]["if"], context).evaluate():
        return True
    code, output = check(tmp_path, history, run_id)
    assert code == 0
    return output != "false"


needs_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq, which GitHub's runners have")


@needs_jq
@pytest.mark.parametrize(
    ("earlier", "tested"),
    [
        ([], True),
        ([run(1)], False),
        ([run(1, conclusion="failure")], False),
        ([run(1, conclusion="cancelled")], True),
        ([run(1, status="queued", conclusion=None)], True),
        ([run(1, status="in_progress", conclusion=None)], True),
        ([run(1, conclusion="cancelled"), run(2, conclusion="failure")], False),
    ],
    ids=["none", "passed", "failed", "cancelled", "queued", "in-progress", "cancelled-then-failed"],
)
def test_a_daily_run_tests_a_commit_no_run_has_finished_on(tmp_path, earlier, tested):
    # The run itself is in the history it reads.
    this = run(9, status="in_progress", conclusion=None)
    assert suite_runs(tmp_path, [this, *earlier], run_id=9) is tested


@needs_jq
def test_a_cancelled_overlapping_run_does_not_leave_the_commit_untested(tmp_path):
    # A manual run is in progress when the daily run starts, then is
    # cancelled. Had the daily run skipped the suite, its own success would
    # count from the next day on.
    manual = run(1, status="in_progress", conclusion=None)
    assert suite_runs(tmp_path, [manual], run_id=2)
    # Tested now, so the next day has nothing to do.
    assert not suite_runs(tmp_path, [run(1, conclusion="cancelled"), run(2)], run_id=3)


@needs_jq
def test_re_running_a_failed_daily_run_tests_the_commit_again(tmp_path):
    # The next day's run skipped the suite because of the failure, and
    # passed; the re-run must not take that for a test of the commit.
    failed = run(1, conclusion="failure")
    assert not suite_runs(tmp_path, [failed], run_id=2)
    history = [run(1, status="in_progress", conclusion=None), run(2)]
    assert suite_runs(tmp_path, history, run_id=1, attempt=2)


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_a_tag_or_manual_run_tests_a_commit_already_tested(tmp_path, event):
    assert suite_runs(tmp_path, [run(1)], run_id=2, event=event)


def test_a_failed_lookup_gives_no_answer(tmp_path):
    # The suite jobs run unless the answer is `false` (test_ci_timeouts.py).
    code, output = check(tmp_path, None, run_id=1)
    assert code != 0
    assert output is None
