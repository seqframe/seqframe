"""Decide one pass/fail for a CI run from the results of its jobs (#442).

`ci.yml`'s `ci-gate` job needs every other job of the workflow, runs whatever
they ended with (`if: always()`), and calls this with their results:

    NEEDS='${{ toJSON(needs) }}' python3 tools/ci_gate.py --expect JOB [JOB ...]

It passes only when every expected job is in NEEDS and succeeded. It fails
when a job failed, was cancelled, was skipped, ended with a result this
script does not know, or is missing from NEEDS, and when NEEDS holds a job
that is not expected (the gate's list and its `needs` disagree). An
unreadable or empty NEEDS fails too. So the one check a ruleset could require
fails closed: a job that did not run never counts as passing, which a
skipped required check would on GitHub.

A change-aware workflow skips jobs on purpose. `--decision-job JOB` names the
job whose `decision` output says which kind of change this is, and each
`--may-skip DECISION=JOB[,JOB...]` the jobs that decision skips:

    --decision-job changes --may-skip docs-only=build-and-test,memory-harness

A skip then passes only for a job the run's own decision names. When the
decision job did not succeed, or its decision is missing or has no
`--may-skip`, no skip passes. A job that may be skipped still fails when it
ran and failed.

The results are printed, and written as a table to GITHUB_STEP_SUMMARY when
that is set. Only the standard library is used, so the runner's own Python
runs it without a setup step.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

PASS = "success"
SKIPPED = "skipped"


def verdicts(needs: object, expect: list[str], may_skip: list[str]) -> list[tuple[str, str, str | None]]:
    """(job, result, why it fails or None) for each expected job, then each unexpected one."""
    if not isinstance(needs, dict):
        raise ValueError(f"NEEDS is not a JSON object of jobs: {needs!r}")
    rows: list[tuple[str, str, str | None]] = []
    for job in expect:
        entry = needs.get(job)
        result = entry.get("result") if isinstance(entry, dict) else None
        if entry is None:
            rows.append((job, "(missing)", "not in the gate's needs, so its result is unknown"))
        elif not isinstance(result, str) or not result:
            rows.append((job, repr(result), "no result"))
        elif result == PASS:
            rows.append((job, result, None))
        elif result == SKIPPED and job in may_skip:
            rows.append((job, result, None))
        elif result == SKIPPED:
            rows.append((job, result, "skipped, and this change does not allow it"))
        else:
            rows.append((job, result, result))
    for job in sorted(set(needs) - set(expect)):
        entry = needs[job]
        result = entry.get("result") if isinstance(entry, dict) else None
        rows.append((job, str(result), "needed by the gate but not expected: the gate's lists disagree"))
    return rows


def summary(rows: list[tuple[str, str, str | None]], passed: bool) -> str:
    lines = [
        f"### CI gate: {'passed' if passed else 'failed'}",
        "",
        "| Job | Result | Gate |",
        "| --- | --- | --- |",
    ]
    lines += [f"| `{job}` | {result} | {'ok' if why is None else why} |" for job, result, why in rows]
    return "\n".join(lines) + "\n"


def policy(entries: list[str]) -> dict[str, list[str]]:
    """`DECISION=JOB,JOB` arguments as the jobs each decision may skip."""
    found: dict[str, list[str]] = {}
    for entry in entries:
        decision, _, jobs = entry.partition("=")
        if not decision or not jobs or decision in found:
            raise ValueError(f"not a DECISION=JOB[,JOB...] of its own: {entry!r}")
        found[decision] = jobs.split(",")
    return found


def decision_of(needs: object, job: str | None) -> str | None:
    """The decision of a decision job that succeeded, else None."""
    entry = needs.get(job) if isinstance(needs, dict) and job else None
    if not isinstance(entry, dict) or entry.get("result") != PASS or not isinstance(entry.get("outputs"), dict):
        return None
    return entry["outputs"].get("decision")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Decide one pass/fail for a CI run from its jobs' results.")
    parser.add_argument("--expect", nargs="+", required=True, metavar="JOB")
    parser.add_argument("--decision-job", metavar="JOB")
    parser.add_argument("--may-skip", nargs="+", default=[], metavar="DECISION=JOB[,JOB...]")
    args = parser.parse_args(argv)
    try:
        skips = policy(args.may_skip)
    except ValueError as error:
        print(f"ci-gate: --may-skip is {error}", file=sys.stderr)
        return 2
    named = {job for jobs in skips.values() for job in jobs} | ({args.decision_job} if args.decision_job else set())
    stray = sorted(named - set(args.expect))
    if stray:
        print(f"ci-gate: --may-skip or --decision-job names jobs it does not expect: {', '.join(stray)}", file=sys.stderr)
        return 2
    if skips and not args.decision_job:
        print("ci-gate: --may-skip needs --decision-job", file=sys.stderr)
        return 2
    raw = os.environ.get("NEEDS", "")
    try:
        needs = json.loads(raw)
        decision = decision_of(needs, args.decision_job)
        may_skip = skips.get(decision, []) if isinstance(decision, str) else []
        rows = verdicts(needs, args.expect, may_skip)
    except ValueError as error:
        print(f"ci-gate: cannot read the jobs' results: {error}", file=sys.stderr)
        return 1
    passed = all(why is None for _, _, why in rows)
    if args.decision_job:
        print(f"decision: {decision}")
    for job, result, why in rows:
        print(f"{job}: {result}" + ("" if why is None else f" -- FAIL: {why}"))
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as out:
            out.write(summary(rows, passed))
    if not passed:
        print("ci-gate: failed; every job this change needs must succeed")
        return 1
    skipped = sum(result == SKIPPED for _, result, _ in rows)
    print(f"ci-gate: {len(rows) - skipped} jobs succeeded, {skipped} skipped as the change allows")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
