"""ci.yml's `ci-gate` job and tools/ci_gate.py, which decides it (#442).

The gate is the one check a ruleset would require for ci.yml. It must fail
closed: pass only when every other job this change needs succeeded, and fail
when one failed, was cancelled, was skipped without the change allowing it,
ended with a result the gate does not know, or is missing from the results it
was given. These tests run
the tool on each of those results and read the workflow to check that the
gate needs every job, runs whatever they ended with, is told to expect
exactly those jobs, and passes a skip only for the jobs the `changes` job's
decision skips. They cannot replace a run on GitHub
(docs/CI_CHANGE_AWARE.md says what was observed there and what was not).
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
CI_YML = WORKFLOWS / "ci.yml"
GATE = "ci-gate"

spec = importlib.util.spec_from_file_location("ci_gate", REPO_ROOT / "tools" / "ci_gate.py")
assert spec is not None and spec.loader is not None
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

JOBS = ["build-and-test", "memory-harness"]
# Jobs that need the gate and so run after it, outside what it decides.
AFTER_GATE = {"ci-report"}


def run(monkeypatch, capsys, needs, expect=JOBS, options=(), summary: Path | None = None):
    """The gate's exit status and output for NEEDS (a dict, or raw text)."""
    monkeypatch.setenv("NEEDS", needs if isinstance(needs, str) else json.dumps(needs))
    if summary is None:
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    else:
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    status = gate.main(["--expect", *expect, *options])
    out = capsys.readouterr()
    return status, out.out + out.err


def needs_with(**results: str) -> dict:
    """NEEDS as GitHub writes it: every job succeeded unless given another result."""
    return {job: {"result": results.get(job.replace("-", "_"), "success"), "outputs": {}} for job in JOBS}


def test_every_job_succeeding_passes(monkeypatch, capsys):
    status, out = run(monkeypatch, capsys, needs_with())
    assert status == 0
    assert "2 jobs succeeded, 0 skipped" in out


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", "neutral", "timed_out", ""])
@pytest.mark.parametrize("job", JOBS)
def test_any_other_result_of_any_job_fails(monkeypatch, capsys, job, result):
    status, out = run(monkeypatch, capsys, needs_with(**{job.replace("-", "_"): result}))
    assert status == 1
    assert f"{job}: " in out and "FAIL" in out


def test_a_failed_job_and_the_job_it_skipped_both_fail_the_gate(monkeypatch, capsys):
    # A job GitHub skipped because one it needs failed.
    status, out = run(monkeypatch, capsys, needs_with(build_and_test="failure", memory_harness="skipped"))
    assert status == 1
    assert "build-and-test: failure -- FAIL" in out
    assert "memory-harness: skipped -- FAIL: skipped, and this change does not allow it" in out


def test_a_cancelled_run_fails(monkeypatch, capsys):
    # A run cancelled by a newer push: what finished succeeded, the rest is cancelled.
    status, _ = run(monkeypatch, capsys, needs_with(memory_harness="cancelled"))
    assert status == 1


def test_a_missing_job_fails(monkeypatch, capsys):
    needs = needs_with()
    del needs["memory-harness"]
    status, out = run(monkeypatch, capsys, needs)
    assert status == 1
    assert "memory-harness: (missing) -- FAIL" in out


def test_a_job_with_no_result_fails(monkeypatch, capsys):
    needs = needs_with()
    needs["memory-harness"] = {"outputs": {}}
    status, out = run(monkeypatch, capsys, needs)
    assert status == 1
    assert "memory-harness: None -- FAIL: no result" in out


def test_a_job_it_does_not_expect_fails(monkeypatch, capsys):
    needs = needs_with()
    needs["new-job"] = {"result": "success", "outputs": {}}
    status, out = run(monkeypatch, capsys, needs)
    assert status == 1
    assert "new-job: success -- FAIL: needed by the gate but not expected" in out


@pytest.mark.parametrize("raw", ["", "not json", "null", "[]", '"success"', "{}"])
def test_unreadable_or_empty_results_fail(monkeypatch, capsys, raw):
    status, _ = run(monkeypatch, capsys, raw)
    assert status == 1


# The skips a decision allows, with the arguments ci.yml passes.


def gate_words() -> list[str]:
    """The arguments ci.yml passes to the gate."""
    [line] = [line for line in gate_step(CI_YML) if line.startswith("run:")]
    words = line.split()
    assert words[:3] == ["run:", "python3", "tools/ci_gate.py"]
    return words[3:]


def ci_needs(decision: str | None, changes: str = "success", **results: str) -> dict:
    """NEEDS of a ci.yml run: `decision`, and each other job's result, "skipped" unless given."""
    outputs = {} if decision is None else {"decision": decision}
    jobs = ("docs-checks", "build-and-test", "memory-harness")
    return {
        "changes": {"result": changes, "outputs": outputs},
        **{job: {"result": results.get(job.replace("-", "_"), "skipped"), "outputs": {}} for job in jobs},
    }


def run_ci(monkeypatch, capsys, needs):
    monkeypatch.setenv("NEEDS", json.dumps(needs))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    status = gate.main(gate_words())
    out = capsys.readouterr()
    return status, out.out + out.err


# What each decision runs. Every other job of a passing run is skipped.
RUNS = {
    "full": {"build_and_test": "success", "memory_harness": "success"},
    "docs-checks": {"docs_checks": "success"},
    "docs-only": {},
}


@pytest.mark.parametrize("decision", RUNS)
def test_a_run_of_the_jobs_its_decision_names_passes(monkeypatch, capsys, decision):
    status, out = run_ci(monkeypatch, capsys, ci_needs(decision, **RUNS[decision]))
    assert status == 0, out
    assert f"decision: {decision}" in out


@pytest.mark.parametrize("result", ["skipped", "failure", "cancelled"])
@pytest.mark.parametrize(("decision", "job"), [(d, j) for d, jobs in RUNS.items() for j in jobs])
def test_a_job_the_decision_names_must_succeed(monkeypatch, capsys, decision, job, result):
    assert run_ci(monkeypatch, capsys, ci_needs(decision, **{**RUNS[decision], job: result}))[0] == 1


@pytest.mark.parametrize("result", ["failure", "cancelled"])
def test_a_job_allowed_to_skip_still_fails_when_it_ran_and_failed(monkeypatch, capsys, result):
    assert run_ci(monkeypatch, capsys, ci_needs("docs-only", memory_harness=result))[0] == 1


@pytest.mark.parametrize("decision", [None, "", "docs", "full "])
def test_an_unknown_or_missing_decision_allows_no_skip(monkeypatch, capsys, decision):
    assert run_ci(monkeypatch, capsys, ci_needs(decision))[0] == 1
    assert run_ci(monkeypatch, capsys, ci_needs(decision, **RUNS["full"]))[0] == 1


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped"])
def test_a_decision_job_that_did_not_succeed_allows_no_skip(monkeypatch, capsys, result):
    # Its outputs do not count, even when it set one before it failed.
    status, out = run_ci(monkeypatch, capsys, ci_needs("docs-only", changes=result))
    assert status == 1
    assert "build-and-test: skipped -- FAIL" in out


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--decision-job", "build-and-test", "--may-skip", "a=other"], "does not expect: other"),
        (["--decision-job", "other"], "does not expect: other"),
        (["--may-skip", "a=memory-harness"], "needs --decision-job"),
        (["--decision-job", "build-and-test", "--may-skip", "memory-harness"], "not a DECISION=JOB"),
        (["--decision-job", "build-and-test", "--may-skip", "a=memory-harness", "a=build-and-test"], "not a DECISION=JOB"),
    ],
    ids=["unexpected-job", "unexpected-decision-job", "no-decision-job", "no-decision", "repeated-decision"],
)
def test_a_policy_it_cannot_apply_is_a_usage_error(monkeypatch, capsys, options, message):
    status, out = run(monkeypatch, capsys, needs_with(), options=options)
    assert status == 2
    assert message in out


def test_the_step_summary_tables_every_job(monkeypatch, capsys, tmp_path):
    summary = tmp_path / "summary.md"
    run(monkeypatch, capsys, needs_with(memory_harness="cancelled"), summary=summary)
    text = summary.read_text()
    assert text.startswith("### CI gate: failed")
    for job in JOBS:
        assert f"| `{job}` |" in text
    assert "| `memory-harness` | cancelled | cancelled |" in text


# The workflow.


def jobs(path: Path) -> dict[str, dict[str, str]]:
    """Each job of a workflow and its job-level keys, as their text after the colon.

    The workflows put jobs at indent 2 and job keys at indent 4, which this
    relies on; nested keys and comments are dropped.
    """
    found: dict[str, dict[str, str]] = {}
    job = None
    in_jobs = False
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        depth = len(line) - len(line.lstrip())
        if depth == 0:
            in_jobs = stripped == "jobs:"
        elif in_jobs and depth == 2:
            job = stripped.rstrip(":")
            found[job] = {}
        elif in_jobs and depth == 4 and job is not None:
            key, _, value = stripped.partition(":")
            found[job][key] = value.strip()
    return found


def gate_step(path: Path) -> list[str]:
    """The lines of the gate job's body, comments dropped."""
    lines = path.read_text().splitlines()
    start = lines.index(f"  {GATE}:")
    body = []
    for line in lines[start + 1 :]:
        if line.strip() and not line.startswith("    "):
            break
        if line.strip() and not line.strip().startswith("#"):
            body.append(line.strip())
    return body


def needs_of(keys: dict[str, str]) -> list[str]:
    return [name.strip() for name in keys.get("needs", "").strip("[]").split(",") if name.strip()]


def test_the_gate_needs_every_other_job():
    # Except the jobs that run after it: they need the gate, so their result
    # can never reach it. ci-report (#445) is the only one.
    workflow = jobs(CI_YML)
    assert GATE in workflow
    listed = re.fullmatch(r"\[(.*)\]", workflow[GATE]["needs"])
    assert listed, "the gate's needs is a flow list"
    needs = [name.strip() for name in listed.group(1).split(",")]
    after = {job for job, keys in workflow.items() if GATE in needs_of(keys)}
    assert after == AFTER_GATE
    assert sorted(needs) == sorted(set(workflow) - {GATE} - after)
    assert len(needs) == len(set(needs))


def test_a_job_after_the_gate_needs_nothing_else_and_nothing_needs_it():
    # Needing a job before the gate as well would not change when it runs,
    # but a job that needed it would sit outside the gate.
    workflow = jobs(CI_YML)
    for job in AFTER_GATE:
        assert needs_of(workflow[job]) == [GATE]
        assert not any(job in needs_of(keys) for keys in workflow.values())


def options() -> dict[str, list[str]]:
    """The gate's arguments in ci.yml by option."""
    found: dict[str, list[str]] = {}
    for word in gate_words():
        if word.startswith("--"):
            current = found.setdefault(word, [])
        else:
            current.append(word)
    return found


def test_the_gate_expects_exactly_the_jobs_it_needs():
    assert options()["--expect"] == needs_of(jobs(CI_YML)[GATE])


def test_the_gate_allows_exactly_the_skips_the_jobs_conditions_make():
    # A job with no `if` always runs; one whose `if` names a decision runs on
    # that decision alone. No other condition is allowed: the gate could not
    # tell the skip it makes from one the change allows.
    workflow = jobs(CI_YML)
    runs_on = {}
    for job in options()["--expect"]:
        condition = workflow[job].get("if")
        if condition is None:
            assert job == "changes"
            continue
        match = re.fullmatch(r"needs\.changes\.outputs\.decision == '([a-z-]+)'", condition)
        assert match, f"{job}: {condition}"
        assert needs_of(workflow[job]) == ["changes"]
        runs_on[job] = match[1]
    allowed = gate.policy(options()["--may-skip"])
    assert set(allowed) == set(RUNS)
    for decision, skipped in allowed.items():
        assert sorted(skipped) == sorted(job for job, on in runs_on.items() if on != decision), decision
    assert options()["--decision-job"] == ["changes"]


def test_the_gate_runs_whatever_its_jobs_ended_with():
    # Without always(), a failed or cancelled job would skip the gate, and a
    # skipped required check passes on GitHub.
    assert jobs(CI_YML)[GATE]["if"] == "always()"


def test_the_gate_reads_github_s_results_of_the_jobs_it_needs():
    assert "NEEDS: ${{ toJSON(needs) }}" in gate_step(CI_YML)


def test_the_gate_check_name_is_its_job_id():
    # No matrix (which adds its values to the name) and no display name, so
    # the check a ruleset requires is named `ci-gate` and stays so.
    gate_keys = jobs(CI_YML)[GATE]
    assert "strategy" not in gate_keys and "name" not in gate_keys


def test_no_job_or_step_of_ci_yml_hides_a_failure_from_the_gate():
    # continue-on-error turns a job's failure into success in `needs`, and a
    # step's failure into the job's success, so the gate would not see it.
    text = "\n".join(line.split("#", 1)[0] for line in CI_YML.read_text().splitlines())
    assert "continue-on-error" not in text
