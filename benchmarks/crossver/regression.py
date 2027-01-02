"""Decide whether a run shows a regression, with limits measured on the runner that made it (#600).

``calibrate`` turns runs of builds that should perform alike into a limit for
each lane, workload and metric; ``check`` holds a later run to those limits,
which it makes from the same runs again. What ``calibrate`` returns is a report
and is never read back, so a verdict rests on nothing but whole runs. Whether
two of them may be compared is for ``compare.compare`` to say.
Both are pure: the same files always give the same answer. A cell without a
limit is advisory and never fails a check, whatever its ratio.

The reason codes are those of #395's pilot where the meaning is the same, and
so is the exit status: 0 when nothing failed, 1 when a check failed, 2 when
there was nothing to check. docs/BENCHMARK_REGRESSION.md has the method.
"""

from __future__ import annotations

import fnmatch
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from pathlib import Path
from statistics import median
from typing import Any

from . import compare, diagnostics
from .record import EQUIVALENT, LANES, VALID, IncompatibleRun, Run
from .stats import ratio as ratio_of
from .subjects import InvalidInput

CALIBRATION_SCHEMA = "seqframe-regression-calibration/4"
VERDICT_SCHEMA = "seqframe-regression-verdict/3"
POLICY = Path(__file__).with_name("regression_policy.json")

# The other metrics of a run are parts of these or start later than they do.
METRICS = ("wall_s", "cpu_s", "peak_rss_bytes")
# Settings of the calibration and not budgets: how many separate runs a limit
# needs, and how far beyond the largest deviation they showed it lies (its
# square, as a ratio). The largest of a few deviations is not a bound on the next.
RULE = {"min_runs": 3, "power": 2}

PASS, ADVISORY, FAIL, INVALID = "pass", "advisory", "fail", "invalid"
# How a ratio of a verdict was made. The noise is known for the first, and the budgets were approved as the second.
PAIRED, OF_MEDIANS = "median of the block ratios", "ratio of the median times"
# In the order in which they decide, and the verdict each one gives.
REASONS = {
    "incompatible_inputs": (INVALID, "the run may not be compared with the calibration runs"),
    "invalid_baseline": (INVALID, "the base has no valid result"),
    "correctness_failure": (FAIL, "the candidate gives a wrong result"),
    "infra_failure": (FAIL, "the candidate could not be measured"),
    "missing_workloads": (FAIL, "the run lacks calibrated workloads"),
    "unvalidated_workload": (FAIL, "the candidate does not answer a calibrated workload as the base does"),
    "missing_metrics": (FAIL, "a calibrated metric lacks the ratio of a block"),
    "performance_regression": (FAIL, "the candidate is beyond the calibrated limit"),
    "budget_exceeded": (FAIL, "the candidate is beyond an approved budget"),
    "noisy_run": (INVALID, "the run is noisier than its calibration, so it cannot tell"),
    "advisory_only": (ADVISORY, "no metric has a calibrated limit, so nothing was enforced"),
    "no_regression": (PASS, "no calibrated metric is beyond its limit"),
}
EXIT = {PASS: 0, ADVISORY: 0, FAIL: 1, INVALID: 1}
UNREADABLE = "unreadable_input"
EXIT_UNREADABLE = 2


# --- Calibration --------------------------------------------------------------


# A lane and a workload.
Place = tuple[str, str]


def _cells(diff: dict[str, Any]) -> dict[Place, dict[str, Any]]:
    return {(lane, row["workload"]): row for lane, rows in diff["lanes"].items() for row in rows}


def _unlike(pairs: Iterable[tuple[Run, Run]], base: str) -> tuple[list[str], dict[tuple[Place, str], str]]:
    """Why the noise of the base in one run says nothing about the other, and by metric why not about that one alone.

    ``compare.compare`` decides, on the base of both: what it gives no ratio
    for, a limit does not hold between either. Nothing is added but the number
    of blocks, which a limit depends on and a ratio does not. A base without a
    valid result is no difference between the runs: it has no ratio within its
    own run either, and that is where it is noticed.
    """
    blocks: list[str] = []
    found: dict[str, set[Place]] = {}
    withheld: dict[tuple[Place, str], str] = {}
    places: set[Place] = set()
    for known, run in pairs:
        blocks += compare.differences(*({"blocks": r["plan"]["blocks"]} for r in (known, run)))
        for where, row in _cells(compare.compare(known, base, run, base)).items():
            places.add(where)
            sides = row["base"], row["candidate"]
            if row["ratios"] is None:
                if row["status"] not in [side["status"] for side in sides]:
                    for why in row["reasons"]:
                        found.setdefault(why, set()).add(where)
                continue
            for metric in METRICS:
                before, after = ((side["metrics"][metric] or {}).get("median") for side in sides)
                # Both were measured, so it is the comparison that refuses the ratio.
                if row["ratios"][metric] is None and ratio_of(after, before) is not None:
                    withheld[where, metric] = "; ".join(row["reasons"])
    reasons = [
        why if which == places else f"{', '.join(map('/'.join, sorted(which)))}: {why}" for why, which in found.items()
    ]
    return [*reasons, *dict.fromkeys(blocks)], withheld


def _require_one_wheel(run: Run, base: str, again: str) -> None:
    if base == again:
        raise InvalidInput("the base needs a second label in the run, which shows the run's own noise")
    if not compare.is_same_build(run.subject(base), run.subject(again)):
        raise InvalidInput(f"{base} and {again} are different wheels, so what they differ by is not noise")


def _ratio_of(row: dict[str, Any] | None, metric: str) -> float | None:
    return row["ratios"][metric] if row and row["ratios"] else None


def _blocks(run: Run, row: dict[str, Any] | None, labels: tuple[str, str], where: Place, metric: str) -> list[float]:
    """The ratio of the second label to the first in each block that has one; none where ``row`` compares them without."""
    if _ratio_of(row, metric) is None:
        return []
    return compare.block_ratios(run.observations(labels[0], *where), run.observations(labels[1], *where), metric)


def limit_of(ratios: Iterable[float]) -> float:
    """The ratio a candidate may reach: the largest deviation in either direction, to the power of ``RULE``."""
    return math.exp(RULE["power"] * max(abs(math.log(r)) for r in ratios))


def _cell(ratios: dict[str, list[list[float]]], runs: int, blocks: int, withheld: str | None) -> dict[str, Any]:
    """The evidence for one metric and the limit that follows from it, or why there is none.

    ``ratios`` has the ratio of every block of every run. A run whose builds
    may not be compared has none. ``withheld`` is why the runs may not be
    compared with each other on this metric.
    """
    why = None
    evidence = [found for values in ratios.values() for found in values]
    if withheld:
        why = f"the calibration runs are not alike: {withheld}"
    elif (have := sum(map(len, evidence))) != (expected := blocks * len(evidence)):
        why = f"only {have} of {expected} calibration blocks have a ratio"
    elif runs < RULE["min_runs"]:
        why = f"{runs} calibration runs, and a limit needs {RULE['min_runs']}"
    elif not ratios["placed"]:
        why = "no build of the same source with another code placement was measured"
    limit = None if why else limit_of(r for found in evidence for r in found)
    return {"limit": limit, "why": why, **ratios}


def calibrate(runs: Sequence[Run], base: str, again: str, placed: Sequence[str]) -> dict[str, Any]:
    """The noise of each cell over runs of one build (``base`` and ``again``) and of its source placed otherwise.

    That ``placed`` are builds of the base's source is the caller's word: a
    wheel does not say what it was built from. A run must be whole, as the
    harness leaves every one: a lost observation would only take limits away.
    """
    if not runs or len({run.sha256 for run in runs}) != len(runs):
        raise InvalidInput("give calibration runs, each one once")
    first = runs[0]
    plan = first["plan"]
    wheels = {label: first.subject(label)["wheel_sha256"] for label in (base, again, *placed)}
    for number, run in enumerate(runs, 1):
        try:
            run.require_whole()
        except IncompatibleRun as error:
            raise InvalidInput(f"calibration run {number}: {error}") from error
        _require_one_wheel(run, base, again)
        if not all(compare.is_same_build(first.subject(label), run.subject(label)) for label in wheels):
            raise InvalidInput("the calibration runs measured different builds")
        if [run["plan"][k] for k in ("lanes", "workloads")] != [plan[k] for k in ("lanes", "workloads")]:
            raise InvalidInput("the calibration runs measured different workloads")
    if clash := {wheels[base]} & {wheels[label] for label in placed}:
        raise InvalidInput(f"the wheel {clash.pop()} is the base's, so it has no placement of its own")
    differing, withheld = _unlike(combinations(runs, 2), base)
    if differing:
        raise InvalidInput(f"the calibration runs are not alike: {'; '.join(differing)}")
    rows = {label: [_cells(compare.compare(run, base, run, label)) for run in runs] for label in (again, *placed)}

    def cell(where: Place, metric: str) -> dict[str, Any]:
        ratios = {
            label: [_blocks(run, row.get(where), (base, label), where, metric) for run, row in zip(runs, found, strict=True)]
            for label, found in rows.items()
        }
        evidence = {"same_build": ratios[again], "placed": [r for label in placed for r in ratios[label]]}
        return _cell(evidence, len(runs), plan["blocks"], withheld.get((where, metric)))

    lanes = [lane for lane in LANES if lane in plan["lanes"]]
    return {
        "schema": CALIBRATION_SCHEMA,
        "rule": dict(RULE),
        "base": compare.identity(first.subject(base)),
        "placed": [{"label": label, "wheel_sha256": wheels[label]} for label in placed],
        "runs": [run.sha256 for run in runs],
        # For a reader. What the runs are held to is in the runs.
        "environment": compare.environment(first),
        "plan": plan,
        "cells": {lane: {w: {m: cell((lane, w), m) for m in METRICS} for w in plan["workloads"]} for lane in lanes},
    }


# --- Policy -------------------------------------------------------------------


def read_policy(path: Path = POLICY) -> dict[str, Any]:
    """The promoted baselines, the scheduled plan and the approved budgets."""
    return json.loads(path.read_text())


def budget_for(budgets: Mapping[str, str], approved: Mapping[str, Any], workload: str) -> tuple[str, float] | None:
    """The one approved budget that the caller says this comparison prices on ``workload``."""
    found = [name for name, pattern in budgets.items() if fnmatch.fnmatch(workload, pattern)]
    if len(found) > 1:
        raise InvalidInput(f"{workload} has several budgets: {', '.join(found)}")
    return (found[0], approved[found[0]]["ratio"]) if found else None


# --- The check ----------------------------------------------------------------


def _status_problem(row: dict[str, Any], again: dict[str, Any], calibrated: bool) -> str | None:
    """The reason code of a comparison without ratios, or ``None`` if that is no failure.

    A wrong or failed result counts everywhere. That the builds answer different
    questions, or none, counts where the calibration shows that they used to.
    """
    for side in (row["base"], again["candidate"]):
        if side["status"] not in (VALID, "unsupported", "unverified"):
            return "invalid_baseline"
    status = row["candidate"]["status"]
    if status == "wrong_result":
        return "correctness_failure"
    if status == "execution_failure" or row["status"] == "environment_mismatch":
        return "infra_failure"
    if row["status"] == compare.INVALID_RECORD:
        return "unvalidated_workload"
    return "unvalidated_workload" if calibrated and row["ratios"] is None else None


def _judge(
    ratio: float | None,
    blocks: list[float],
    against_itself: list[float],
    planned: int,
    cell: dict[str, Any],
    budget: tuple[str, float] | None,
) -> tuple[str, str | None]:
    """The state of one metric of one workload, and why.

    ``blocks`` are the block ratios of the candidate and ``against_itself``
    those of the base, of which a limit needs one for each block the run
    ``planned``. ``ratio`` is the median of ``blocks``, or with a budget that
    of the median times. ``limit`` was measured on the block ratios.
    """
    limit = cell["limit"]
    if limit is None:
        return "advisory", cell["why"]
    sides = ("the candidate", blocks), ("the base against itself", against_itself)
    missing = [f"{who} has a ratio in {len(found)} of {planned} blocks" for who, found in sides if len(found) != planned]
    if missing or ratio is None:
        return "missing_metrics", "; ".join(missing) or "the median times have no ratio"
    noise = median(against_itself)
    if not 1 / limit <= noise <= limit:
        return "noisy_run", f"the base against itself is at {noise:.3f} in this run"
    if budget:
        name, allowed = budget
        if limit > allowed:
            return "noisy_run", f"noise of up to {limit:.3f} cannot resolve the budget {name} of {allowed}"
        return ("budget_exceeded" if ratio > allowed else "ok"), f"budget {name}: {allowed}, against the {OF_MEDIANS}"
    if ratio <= limit:
        return ("improved" if ratio < 1 / limit else "ok"), None
    if min(blocks) <= 1:
        return "noisy_run", f"beyond the limit, but one block is at {min(blocks):.3f}"
    return "performance_regression", f"every block is slower or larger, the least at {min(blocks):.3f}"


def _verdict(problems: list[dict[str, Any]], enforced: int) -> dict[str, Any]:
    code = next((c for c in REASONS if any(p["reason_code"] == c for p in problems)), None)
    code = code or ("no_regression" if enforced else "advisory_only")
    verdict, reason = REASONS[code]
    return {"verdict": verdict, "reason_code": code, "reason": reason, "problems": problems}


def check(
    run: Run,
    base: str,
    again: str,
    candidate: str,
    calibration_runs: Sequence[Run],
    placed: Sequence[str],
    *,
    budgets: Mapping[str, str] | None = None,
    approved: Mapping[str, Any] | None = None,
    observed: diagnostics.Diagnostics | None = None,
) -> dict[str, Any]:
    """Hold ``candidate`` to the limits of ``base``, both measured in ``run``.

    The limits are those that ``calibrate`` gives for the calibration runs,
    which have the base under the same two labels.

    ``budgets`` maps the name of an approved budget to the workloads on which
    this comparison prices it. ``observed`` adds what the plans differ in, which
    decides nothing.
    """
    budgets, approved = budgets or {}, approved or {}
    _require_one_wheel(run, base, again)
    if candidate in (base, again):
        raise InvalidInput("the candidate needs a label of its own")
    if unknown := set(budgets) - set(approved):
        raise InvalidInput(f"no approved budget is called {', '.join(sorted(unknown))}")
    for name, pattern in budgets.items():
        if not fnmatch.filter(run["plan"]["workloads"], pattern):
            raise InvalidInput(f"no workload of the run matches {pattern}, which {name} names")
    if observed is not None and observed["run_sha256"] != run.sha256:
        raise InvalidInput("the diagnostics are of another run")
    if run.sha256 in [known.sha256 for known in calibration_runs]:
        raise InvalidInput("the run is one of the calibration runs, so its own noise would set its limits")
    calibration = calibrate(calibration_runs, base, again, placed)
    subjects = {role: compare.identity(run.subject(label)) for role, label in (("base", base), ("candidate", candidate))}
    verdict: dict[str, Any] = {"schema": VERDICT_SCHEMA}
    frame = {
        **subjects,
        "again": again,
        "run_sha256": run.sha256,
        "calibration": {k: calibration[k] for k in ("runs", "placed")},
        "rule": calibration["rule"],
        "budgets": {name: {"workloads": pattern, **approved[name]} for name, pattern in budgets.items()},
        "plans": None,
    }
    differing, withheld = _unlike(((known, run) for known in calibration_runs), base)
    if not compare.is_same_build(calibration_runs[0].subject(base), run.subject(base)):
        differing.append("the calibration is of another build than the base")
    if differing:
        # Its limits say nothing about this run, so no cell is judged by them.
        problems = [{"reason_code": "incompatible_inputs", "where": None, "detail": why} for why in differing]
        return {**verdict, **_verdict(problems, 0), **frame, "enforced": 0, "cells": []}

    rows = _cells(compare.compare(run, base, run, candidate))
    noise = _cells(compare.compare(run, base, run, again))
    problems, cells = [], []

    def problem(code: str, where: Place, detail: str | None, metric: str | None = None) -> None:
        problems.append({"reason_code": code, "where": "/".join((*where, *([metric] if metric else []))), "detail": detail})

    limits = {(lane, w): c for lane, workloads in calibration["cells"].items() for w, c in workloads.items()}
    enforced = 0
    for where in limits:
        if where not in rows and any(c["limit"] is not None for c in limits[where].values()):
            problem("missing_workloads", where, "the run did not measure it")
    for where, row in rows.items():
        known = limits.get(where) or {m: {"limit": None, "why": "it was not calibrated"} for m in METRICS}
        calibrated = any(c["limit"] is not None for c in known.values())
        if code := _status_problem(row, noise[where], calibrated):
            sides = row["reasons"] if row["reasons"] else noise[where]["reasons"]
            problem(code, where, "; ".join(sides)[:500] or row["status"])
            continue
        if row["ratios"] is None:
            cells.append({"lane": where[0], "workload": where[1], "metric": None, "state": "advisory", "why": row["status"]})
            continue
        for metric in METRICS:
            blocks = _blocks(run, row, (base, candidate), where, metric)
            against_itself = _blocks(run, noise[where], (base, again), where, metric)
            budget = budget_for(budgets, approved, where[1]) if metric == "wall_s" else None
            paired = _ratio_of(row, metric)
            ratio = ratio_of(*(row[side]["metrics"][metric]["median"] for side in ("candidate", "base"))) if budget else paired
            limit = known[metric]["limit"]
            if limit is not None and (where, metric) in withheld:
                # The limit is not for this run, so it is not applied. The other metrics keep theirs.
                state, why, limit = "incompatible_inputs", withheld[where, metric], None
            else:
                state, why = _judge(ratio, blocks, against_itself, run["plan"]["blocks"], known[metric], budget)
                enforced += state != "advisory"
            if state in REASONS:
                problem(state, where, why, metric)
            cells.append(
                {
                    "lane": where[0],
                    "workload": where[1],
                    "metric": metric,
                    "state": state,
                    "why": why,
                    "ratio": ratio,
                    "statistic": OF_MEDIANS if budget else PAIRED,
                    "paired_ratio": paired,
                    "limit": budget[1] if budget and limit is not None else limit,
                    "base_against_itself": _ratio_of(noise[where], metric),
                    "blocks": [min(blocks), max(blocks)] if blocks else None,
                }
            )
    if observed is not None:
        plans = diagnostics.compare_plans(observed, base, observed, candidate)["rows"]
        frame["plans"] = [{k: row[k] for k in ("lane", "workload", "status")} for row in plans]
    return {**verdict, **_verdict(problems, enforced), **frame, "enforced": enforced, "cells": cells}


def unreadable(error: BaseException) -> dict[str, Any]:
    """The verdict when there was nothing to check, written so that no earlier one stands in for it."""
    problem = {"reason_code": UNREADABLE, "where": None, "detail": str(error)}
    return {"schema": VERDICT_SCHEMA, "verdict": INVALID, "reason_code": UNREADABLE, "reason": "an input cannot be used", "problems": [problem]}


def exit_status(verdict: dict[str, Any]) -> int:
    return EXIT_UNREADABLE if verdict["reason_code"] == UNREADABLE else EXIT[verdict["verdict"]]


# --- Markdown -----------------------------------------------------------------

NAMES = {"wall_s": "wall", "cpu_s": "CPU", "peak_rss_bytes": "peak RSS"}


def _number(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _span(values: list[list[float]]) -> str:
    known = [ratio for blocks in values for ratio in blocks]
    return f"{min(known):.3f} to {max(known):.3f}" if known else "n/a"


def render_calibration(calibration: dict[str, Any]) -> str:
    c, plan, base = calibration["environment"], calibration["plan"], calibration["base"]
    pinned = EQUIVALENT in plan["lanes"]
    partitions = f"{plan['pin']['target_partitions']} partitions" if pinned else "each build's own number of partitions"
    lines = [
        f"# Noise of `{base['label']}` over {len(calibration['runs'])} runs",
        "",
        f"- Build: commit `{base['commit'] or 'not recorded'}`, wheel `{base['wheel_sha256'][:16]}`",
        f"- Runner: {c['host.cpu_model']}, CPUs {c['host.usable_cpus']}, {c['host.os']}, {c['host.kernel']}",
        f"- Plan: {c['suite'][0]} v{c['suite'][1]}, {plan['blocks']} blocks of {plan['trials']} trials, {partitions}",
        f"- Builds of the same source with another code placement: {len(calibration['placed'])}",
        "",
        "The spans are those of the ratios to the base in single blocks. A limit follows from the largest deviation in its row,",
        "in either direction. It is measured noise and not a budget.",
        "",
        "| Lane | Workload | Metric | Same build | Other placement | Limit |",
        "|---|---|---|---|---|---|",
    ]
    for lane, workloads in calibration["cells"].items():
        for workload, cells in workloads.items():
            for metric, cell in cells.items():
                limit = _number(cell["limit"]) if cell["limit"] is not None else f"advisory: {cell['why']}"
                spans = f"{_span(cell['same_build'])} | {_span(cell['placed'])}"
                lines.append(f"| {lane} | {workload} | {NAMES[metric]} | {spans} | {limit} |")
    typical = [c["limit"] for w in calibration["cells"].values() for cells in w.values() for c in cells.values() if c["limit"]]
    if typical:
        lines += ["", f"{len(typical)} limits, from {min(typical):.3f} to {max(typical):.3f}, median {median(typical):.3f}."]
    return "\n".join(lines) + "\n"


def render(verdict: dict[str, Any]) -> str:
    lines = [f"# Regression check: {verdict['verdict']} (`{verdict['reason_code']}`)", "", f"{verdict['reason'].capitalize()}.", ""]
    if verdict["problems"]:
        for p in verdict["problems"]:
            where = f" {p['where']}:" if p["where"] else ""
            lines.append(f"- `{p['reason_code']}`{where} {' '.join(str(p['detail']).split())[:400]}")
        lines.append("")
    if verdict["reason_code"] == UNREADABLE:
        return "\n".join(lines)
    for role in ("base", "candidate"):
        s = verdict[role]
        lines.append(f"- {role.title()} `{s['label']}`: commit `{s['commit'] or 'not recorded'}`, wheel `{s['wheel_sha256'][:16]}`")
    lines += [
        f"- Run `{verdict['run_sha256'][:16]}`, limits from the runs {', '.join(f'`{r[:16]}`' for r in verdict['calibration']['runs'])}"
        f" and the placements {', '.join(p['label'] for p in verdict['calibration']['placed']) or 'none'}",
        f"- {verdict['enforced']} metrics enforced. The others are advisory.",
        *(
            f"- Budget {name}: {b['ratio']} on `{b['workloads']}` ({b['source']}), held against the {OF_MEDIANS}"
            for name, b in verdict["budgets"].items()
        ),
        "",
    ]
    if verdict["cells"]:
        lines += [
            f"A ratio is the {PAIRED}, unless its row says otherwise.",
            "",
            "| Lane | Workload | Metric | Ratio | Blocks | Base against itself | Limit | State |",
            "|---|---|---|---|---|---|---|---|",
        ]
    for c in verdict["cells"]:
        if c["metric"] is None:
            lines.append(f"| {c['lane']} | {c['workload']} | n/a | | | | | advisory: {c['why'].replace('_', ' ')} |")
            continue
        blocks = f"{c['blocks'][0]:.3f} to {c['blocks'][1]:.3f}" if c["blocks"] else "n/a"
        state = c["state"].replace("_", " ") + (f": {c['why']}" if c["state"] == "advisory" else "")
        shown = _number(c["ratio"])
        if c["statistic"] != PAIRED:
            shown += f" ({c['statistic']}; {PAIRED}: {_number(c['paired_ratio'])})"
        numbers = f"{shown} | {blocks} | {_number(c['base_against_itself'])} | {_number(c['limit'])}"
        lines.append(f"| {c['lane']} | {c['workload']} | {NAMES[c['metric']]} | {numbers} | {state} |")
    if verdict["plans"] is not None:
        changed = [p for p in verdict["plans"] if p["status"] not in ("same_plan", "unavailable")]
        lines += ["", "## Plans (advisory)", "", "What the plans differ in decided nothing above.", ""]
        lines += [f"- {p['lane']}/{p['workload']}: {p['status'].replace('_', ' ')}" for p in changed] or ["- No plan differs."]
    return "\n".join(lines) + "\n"
