"""Decide whether a run shows a regression, with limits measured on the runner that made it (#600).

``calibrate`` turns runs of builds that should perform alike into a limit for
each lane, workload and metric; ``check`` holds a later run to those limits.
Both are pure: the same files always give the same answer. A cell without a
limit is advisory and never fails a check, whatever its ratio.

The reason codes are those of #395's pilot where the meaning is the same, and
so is the exit status: 0 when nothing failed, 1 when a check failed, 2 when
there was nothing to check. docs/BENCHMARK_REGRESSION.md has the method.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from statistics import median
from typing import Any

from . import compare, diagnostics
from .record import EQUIVALENT, LANES, VALID, Run, wheel_contents
from .stats import is_positive_number, ratio as ratio_of
from .subjects import InvalidInput

CALIBRATION_SCHEMA = "seqframe-regression-calibration/3"
VERDICT_SCHEMA = "seqframe-regression-verdict/2"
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
    "incompatible_inputs": (INVALID, "the run was not made as the calibration was"),
    "invalid_baseline": (INVALID, "the base has no valid result"),
    "correctness_failure": (FAIL, "the candidate gives a wrong result"),
    "infra_failure": (FAIL, "the candidate could not be measured"),
    "missing_workloads": (FAIL, "the run lacks calibrated workloads"),
    "unvalidated_workload": (FAIL, "the candidate does not answer a calibrated workload as the base does"),
    "missing_metrics": (FAIL, "a calibrated metric has no ratio"),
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


def _unlike(known: dict[str, Any], blocks: int, run: Run, base: str) -> tuple[list[str], dict[str, list[str]]]:
    """Why the noise measured under ``known`` says nothing about a run, and by metric why not about that one alone.

    What has to be alike is for ``compare.mismatches`` to say, as for any ratio
    between two runs. Nothing is added here but the number of blocks, which a
    limit depends on and a ratio does not.
    """
    found = compare.mismatches(known, compare.conditions(run, base))
    return [*found.all(), *compare.differences({"blocks": blocks}, {"blocks": run["plan"]["blocks"]})], found.withheld


def _require_one_wheel(run: Run, base: str, again: str) -> None:
    if base == again:
        raise InvalidInput("the base needs a second label in the run, which shows the run's own noise")
    if not compare.is_same_build(run.subject(base), run.subject(again)):
        raise InvalidInput(f"{base} and {again} are different wheels, so what they differ by is not noise")


def _cells(diff: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {(lane, row["workload"]): row for lane, rows in diff["lanes"].items() for row in rows}


def _ratio_of(row: dict[str, Any] | None, metric: str) -> float | None:
    return row["ratios"][metric] if row and row["ratios"] else None


def _blocks(run: Run, labels: tuple[str, str], where: tuple[str, str], metric: str) -> list[float]:
    """The ratio of the second label to the first in each block."""
    return compare.block_ratios(run.observations(labels[0], *where), run.observations(labels[1], *where), metric)


def limit_of(ratios: Iterable[float]) -> float:
    """The ratio a candidate may reach: the largest deviation in either direction, to the power of ``RULE``."""
    return math.exp(RULE["power"] * max(abs(math.log(r)) for r in ratios))


def _cell(ratios: dict[str, list[list[float]]], runs: int, blocks: int, withheld: list[str] | None) -> dict[str, Any]:
    """The evidence for one metric and the limit that follows from it, or why there is none.

    ``ratios`` has the ratio of every block of every run. A run whose builds
    may not be compared has none. The count of those that are there is in the
    reason, so that evidence lost later does not agree with its cell.
    ``withheld`` is why the runs may not be compared on this metric.
    """
    why = None
    evidence = [found for values in ratios.values() for found in values]
    if withheld:
        why = f"the calibration runs are not alike: {'; '.join(withheld)}"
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
    wheel does not say what it was built from.
    """
    if not runs or len({run.sha256 for run in runs}) != len(runs):
        raise InvalidInput("give calibration runs, each one once")
    first = runs[0]
    plan, known = first["plan"], compare.conditions(first, base)
    wheels = {label: first.subject(label)["wheel_sha256"] for label in (base, again, *placed)}
    withheld: dict[str, list[str]] = {}
    for run in runs:
        _require_one_wheel(run, base, again)
        differing, not_these = _unlike(known, plan["blocks"], run, base)
        if differing:
            raise InvalidInput(f"the calibration runs are not alike: {'; '.join(differing)}")
        withheld = {**not_these, **withheld}
        if not all(compare.is_same_build(first.subject(label), run.subject(label)) for label in wheels):
            raise InvalidInput("the calibration runs measured different builds")
        if [run["plan"][k] for k in ("lanes", "workloads")] != [plan[k] for k in ("lanes", "workloads")]:
            raise InvalidInput("the calibration runs measured different workloads")
    if clash := {wheels[base]} & {wheels[label] for label in placed}:
        raise InvalidInput(f"the wheel {clash.pop()} is the base's, so it has no placement of its own")
    rows = {label: [_cells(compare.compare(run, base, run, label)) for run in runs] for label in (again, *placed)}

    def cell(where: tuple[str, str], metric: str) -> dict[str, Any]:
        ratios = {
            label: [
                _blocks(run, (base, label), where, metric) if _ratio_of(row.get(where), metric) is not None else []
                for run, row in zip(runs, found, strict=True)
            ]
            for label, found in rows.items()
        }
        evidence = {"same_build": ratios[again], "placed": [r for label in placed for r in ratios[label]]}
        return _cell(evidence, len(runs), plan["blocks"], withheld.get(metric))

    lanes = [lane for lane in LANES if lane in plan["lanes"]]
    return {
        "schema": CALIBRATION_SCHEMA,
        "rule": dict(RULE),
        "base": {**compare.identity(first.subject(base)), **wheel_contents(first.subject(base))},
        "placed": [{"label": label, "wheel_sha256": wheels[label]} for label in placed],
        "runs": [run.sha256 for run in runs],
        "blocks": plan["blocks"],
        # Also says which lanes and workloads were calibrated, apart from the cells, so that a lost one is noticed.
        "conditions": known,
        # The metrics on which the runs may not be compared with each other, and why.
        "withheld": withheld,
        "cells": {lane: {w: {m: cell((lane, w), m) for m in METRICS} for w in plan["workloads"]} for lane in lanes},
    }


def read_calibration(path: Path) -> tuple[dict[str, Any], str]:
    """A calibration and its digest. It must have every cell it declares, and the limits its own ratios give."""
    try:
        data = path.read_bytes()
        calibration = json.loads(data)
        if calibration["schema"] != CALIBRATION_SCHEMA or calibration["rule"] != RULE:
            raise InvalidInput(f"{path} is not a calibration by this version's rule; calibrate again")
        runs, placed = len(calibration["runs"]), len(calibration["placed"])
        wheel_contents(calibration["base"])  # Which has to be there.
        if not isinstance(calibration["base"]["wheel_sha256"], str) or not calibration["cells"] or runs < 1:
            raise ValueError("base, cells or runs")
        if len(set(calibration["runs"])) != runs:
            raise ValueError("runs")
        blocks, known, withheld = (calibration[name] for name in ("blocks", "conditions", "withheld"))
        if type(blocks) is not int or blocks < 1:
            raise ValueError("blocks")
        if not compare.are_conditions(known) or known["run"] != calibration["runs"][0]:
            raise ValueError("conditions")
        if not all(metric in METRICS and why and all(isinstance(w, str) for w in why) for metric, why in withheld.items()):
            raise ValueError("withheld")
        declared = {(lane, workload) for lane in known["lanes"] for workload in known["workloads"]}
        found = {(lane, workload) for lane, workloads in calibration["cells"].items() for workload in workloads}
        if differing := sorted(declared ^ found):
            raise InvalidInput(f"{path} does not hold the cells it declares: {', '.join(map('/'.join, differing))}")
        for lane, workloads in calibration["cells"].items():
            for workload, cells in workloads.items():
                if lane not in LANES or set(cells) != set(METRICS):
                    raise ValueError(f"{lane}/{workload}")
                for metric, cell in cells.items():
                    ratios = {kind: cell[kind] for kind in ("same_build", "placed")}
                    whole = [len(values) for values in ratios.values()] == [runs, runs * placed]
                    evidence = [block_ratios for values in ratios.values() for block_ratios in values]
                    whole = whole and all(len(block_ratios) <= blocks for block_ratios in evidence)
                    if not whole or not all(is_positive_number(r) for block_ratios in evidence for r in block_ratios):
                        raise ValueError(f"{lane}/{workload}")
                    if cell != _cell(ratios, runs, blocks, withheld.get(metric)):
                        raise InvalidInput(f"{path}: the limits of {lane}/{workload} are not what its ratios give")
                    if cell["limit"] is not None and not (known["measured"] and known["interpreter"]):
                        raise InvalidInput(f"{path} has limits, but not the interpreter they were measured with")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise InvalidInput(f"{path} is not a readable calibration: {error!r}") from error
    return calibration, hashlib.sha256(data).hexdigest()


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
    ratio: float | None, noise: float | None, blocks: list[float], cell: dict[str, Any], budget: tuple[str, float] | None
) -> tuple[str, str | None]:
    """The state of one metric of one workload, and why.

    With a budget ``ratio`` is that of the median times. ``noise`` is always
    the median of the block ratios, which is what ``limit`` was measured on.
    """
    limit = cell["limit"]
    if limit is None:
        return "advisory", cell["why"]
    if ratio is None or noise is None:
        return "missing_metrics", "the run has no ratio, and its calibration has"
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
    calibration: dict[str, Any],
    calibration_sha256: str,
    *,
    budgets: Mapping[str, str] | None = None,
    approved: Mapping[str, Any] | None = None,
    observed: diagnostics.Diagnostics | None = None,
) -> dict[str, Any]:
    """Hold ``candidate`` to the calibrated limits of ``base``, both measured in ``run``.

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
    subjects = {role: compare.identity(run.subject(label)) for role, label in (("base", base), ("candidate", candidate))}
    verdict: dict[str, Any] = {"schema": VERDICT_SCHEMA}
    frame = {
        **subjects,
        "again": again,
        "run_sha256": run.sha256,
        "calibration_sha256": calibration_sha256,
        "rule": calibration["rule"],
        "budgets": {name: {"workloads": pattern, **approved[name]} for name, pattern in budgets.items()},
        "plans": None,
    }
    differing, withheld = _unlike(calibration["conditions"], calibration["blocks"], run, base)
    if not compare.is_same_build(calibration["base"], run.subject(base)):
        differing.append("the calibration is of another build than the base")
    if differing:
        # Its limits say nothing about this run, so no cell is judged by them.
        problems = [{"reason_code": "incompatible_inputs", "where": None, "detail": why} for why in differing]
        return {**verdict, **_verdict(problems, 0), **frame, "enforced": 0, "cells": []}

    rows = _cells(compare.compare(run, base, run, candidate))
    noise = _cells(compare.compare(run, base, run, again))
    problems, cells = [], []

    def problem(code: str, where: tuple[str, str], detail: str | None, metric: str | None = None) -> None:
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
            blocks = _blocks(run, (base, candidate), where, metric)
            budget = budget_for(budgets, approved, where[1]) if metric == "wall_s" else None
            paired = _ratio_of(row, metric)
            ratio = ratio_of(*(row[side]["metrics"][metric]["median"] for side in ("candidate", "base"))) if budget else paired
            against_itself = _ratio_of(noise[where], metric)
            limit = known[metric]["limit"]
            if metric in withheld and limit is not None:
                # The limit is of other conditions, so it is not applied. The other metrics keep theirs.
                state, why, limit = "incompatible_inputs", "; ".join(withheld[metric]), None
            else:
                state, why = _judge(ratio, against_itself, blocks, known[metric], budget)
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
                    "base_against_itself": against_itself,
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
    known, base = calibration["conditions"], calibration["base"]
    c, pinned = known["environment"], known["lanes"].get(EQUIVALENT)
    partitions = f"{pinned['pinned target_partitions']} partitions" if pinned else "each build's own number of partitions"
    lines = [
        f"# Noise of `{base['label']}` over {len(calibration['runs'])} runs",
        "",
        f"- Build: commit `{base['commit'] or 'not recorded'}`, wheel `{base['wheel_sha256'][:16]}`",
        f"- Runner: {c['host.cpu_model']}, CPUs {c['host.usable_cpus']}, {c['host.os']}, {c['host.kernel']}",
        f"- Plan: {c['suite'][0]} v{c['suite'][1]}, {calibration['blocks']} blocks of {c['trials']} trials, {partitions}",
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
        f"- Run `{verdict['run_sha256'][:16]}`, calibration `{verdict['calibration_sha256'][:16]}`",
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
