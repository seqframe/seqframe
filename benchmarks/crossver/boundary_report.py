"""What the consumers of ordered boundaries cost in one run of the ``boundaries`` suite, and how they ran (#602).

    python benchmarks/crossver/boundary_report.py DIR [--subject LABEL] [--out FILE]

``DIR`` holds the ``run.json`` and ``diagnostics.json`` of one run. This puts each
workload's times next to the runs and groups of its input, the direct reader
or plan that answered, and the splits of its source. It measures nothing. A count of runs is
set against a count of groups only where every group of the input is one run: elsewhere they
are different questions, and no ratio is given.
"""

from __future__ import annotations

import argparse
import re
import runpy
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [entry for entry in sys.path if entry != here]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from crossver import baselines, compare, diagnostics, order_matrix, output, plans, runner
    from crossver.order_matrix import amount, cell, milliseconds
    from crossver.subjects import InvalidInput
else:
    from . import baselines, compare, diagnostics, order_matrix, output, plans, runner
    from .order_matrix import amount, cell, milliseconds
    from .subjects import InvalidInput

_SUITE = runpy.run_path(str(runner.HERE / "suites" / "boundaries.py"))
KIND: dict[str, str] = _SUITE["KIND"]
FACTS: dict[str, Any] = _SUITE["FACTS"]
PARTITION_SIZES = re.compile(r"partition_sizes=\[([\d, ]*)\]")


def source(node: dict[str, Any]) -> str:
    """The partitions of a source and the batches it returned, or ``?`` where neither a counter nor its text has them."""
    batches = plans.metric(node, "output_batches")
    if batches is None and (sizes := PARTITION_SIZES.search(node["display"])):
        batches = sum(int(n) for n in sizes[1].split(",") if n.strip())
    return f"{node['partitions']} / {amount(batches)}"


def splits(record: dict[str, Any]) -> str:
    """The sources of all plans that ran, each kind once, with how often it was there."""
    found = Counter(
        source(n)
        for e in record["executions"]
        for i, n in enumerate(e["nodes"])
        if not plans.children(e["nodes"], i) and not n["held"]
    )
    kinds = [text if times == 1 else f"{times:,} × {text}" for text, times in found.most_common(3)]
    return "; ".join(kinds) + (f"; {len(found) - 3} other kinds" if len(found) > 3 else "")


def route(record: dict[str, Any]) -> str:
    """Which direct reader answered, or why none did."""
    readers = []
    for r in record["routes"]:
        detail = f" on {r['threads']} threads" if r["threads"] else f": {r['reason']}" if r["reason"] else ""
        readers.append(f"`{r['route']}` {r['outcome'].replace('_', ' ')}{detail}")
    ran = len(record["executions"])
    return "; ".join([*readers, *([f"{ran:,} plan{'s' if ran > 1 else ''}"] if ran else [])])


def ratios(run: Any, base: str, candidate: str) -> dict[tuple[str, str], str]:
    """The paired wall ratio of each workload that both builds answered under one contract."""
    return {
        (lane, row["workload"]): f"{row['ratios']['wall_s']:.2f} ({blocks['min']:.2f}–{blocks['max']:.2f})"
        for lane, rows in compare.compare(run, base, run, candidate)["lanes"].items()
        for row in rows
        if row["status"] == "comparable" and (blocks := row["block_wall_ratios"])
    }


def inputs(names: list[str]) -> list[str]:
    lines = [
        "| Input | Rows | Runs | Groups | Mean run | Longest run | Rows that start a run | Every group is one run |",
        "|---|--:|--:|--:|--:|--:|--:|---|",
    ]
    for name in names:
        f = FACTS[name]
        mean, density = (f"{f.rows / f.runs:,.1f}", f"{100 * f.runs / f.rows:.3g}%") if f.runs else ("–", "–")
        lines.append(
            f"| `{name}` | {f.rows:,} | {f.runs:,} | {f.groups:,} | {mean} | {f.longest:,} | {density} | {'yes' if f.contiguous else 'no'} |"
        )
    return lines


def runs_against_groups(run: Any, timed: dict[tuple[str, str], dict[str, Any]], lane: str) -> list[str]:
    """The count of runs over the count of groups, for the inputs on which both have one answer."""
    lines = []
    for name in run["plan"]["workloads"]:
        form, _, where = name.partition("_")
        other = timed.get((lane, f"groups_{where}"))
        if form not in ("runs", "predicate") or other is None:
            continue
        f = FACTS[timed[lane, name]["dataset"]]
        walls = [r["metrics"]["wall_s"] for r in (timed[lane, name], other)]
        if timed[lane, name]["contract"] != "run-count/1":
            verdict = "none: a NULL key starts a run of its own in this form"
        elif not f.contiguous:
            verdict = f"none: {f.runs:,} runs, {f.groups:,} groups"
        elif not f.rows:
            verdict = "none: no rows"
        elif None in walls:
            verdict = "none: not both are valid"
        else:
            verdict = f"{walls[0] / walls[1]:.2f}"
        lines.append(f"| `{name}` | {milliseconds(walls[0])} | {milliseconds(walls[1])} | {verdict} |")
    head = ["| Count of runs | Wall ms | Global group count, wall ms | Ratio |", "|---|--:|--:|---|"]
    return [*head, *lines] if lines else []


def render(run: Any, found: Any, label: str) -> str:
    if found["run_sha256"] != run.sha256:
        raise InvalidInput("the diagnostics are of another run")
    if run["suite"]["id"] != "boundaries":
        raise InvalidInput(f"the run is of the suite {run['suite']['id']}, which does not say what runs its inputs have")
    if (here := order_matrix.suite_digest("boundaries")) != run["suite"]["sha256"]:
        raise InvalidInput(
            f"the run's suite and harness have the digest {run['suite']['sha256'][:12]}, and this checkout's {here[:12]}: "
            "its inputs may have other runs, so use the checkout the run was made with"
        )
    if label not in run["subjects"]:
        raise InvalidInput(f"there is no subject {label}")
    flat = [r for r in compare.flatten(run)["records"] if r["subject"] == label]
    timed = {(r["lane"], r["workload"]): r for r in flat}
    observed = {(r["lane"], r["workload"]): r for r in found["records"] if r["subject"] == label}
    wheel = run["subjects"][label]["wheel_sha256"]
    others = {
        other: ratios(run, other, label) for other, s in run["subjects"].items() if other != label and s["wheel_sha256"] != wheel
    }
    noise = order_matrix.again(run, label)
    pin, plan = run["plan"]["pin"], run["plan"]
    lines = [
        f"# Boundary consumers of `{label}`",
        "",
        f"Commit `{run['subjects'][label]['commit']}`, wheel `{wheel[:16]}`. {plan['blocks']} blocks of {plan['trials']} trials, "
        f"{pin['target_partitions']} partitions, batches of {pin['batch_size']:,} rows, CPUs "
        f"{','.join(map(str, plan['cpus'])) if plan['cpus'] else 'not pinned'}. Generated by `boundary_report.py`.",
        "",
        *inputs(list(dict.fromkeys(r["dataset"] for r in flat))),
        "",
        "Times are medians. `Setup` opens the input and declares its order, loading included where it is read from memory. A ratio is "
        "the median over the blocks, with their range. `Source` has the partitions of each source and the batches it returned; `?` where "
        "the engine counts none. Each batch after the first is a seam a run can cross.",
        "",
        "| Workload | Asks for | Answered by | Source | Setup ms | Wall ms | Million rows/s | First output ms | CPU/wall | Peak MiB | "
        + "".join(f"`{label}` / `{other}` | " for other in others)
        + "Same build again |",
        "|---|---|---|---|--:|--:|--:|--:|--:|--:|" + "---|" * (len(others) + 1),
    ]
    for (lane, name), r in timed.items():
        m, seen = r["metrics"], observed[lane, name]
        if r["status"] != "valid":
            how = (r["status"].replace("_", " "), "")
        elif seen["status"] == "captured":
            how = (route(seen), splits(seen))
        else:
            how = (f"{seen['status']}: {'; '.join(seen.get('reasons', ['only the plan is known']))}", "")
        wall, cpu, rate, peak = m["wall_s"], m["cpu_s"], m["rows_per_s"], m["peak_rss_bytes"]
        row = (
            f"`{name}`" if lane == "equivalent" else f"`{name}` ({lane})", KIND[name], *map(cell, how),
            milliseconds(m["setup_s"]), milliseconds(wall), "–" if not rate else f"{rate / 1e6:,.1f}",
            milliseconds(m["first_output_s"]), "–" if not wall or cpu is None else f"{cpu / wall:.2f}",
            "–" if peak is None else f"{peak / 2**20:,.0f}",
            *(by.get((lane, name), "–") for by in others.values()), noise.get((lane, name), "–"),
        )  # fmt: skip
        lines.append(f"| {' | '.join(row)} |")
    for lane in plan["lanes"]:
        if table := runs_against_groups(run, timed, lane):
            lines += ["", f"## Runs against groups{'' if lane == 'equivalent' else f' ({lane})'}", "", *table]
    busy = [o["other_cpu_cores"] for o in run["observations"] if o.get("other_cpu_cores") is not None]
    if busy:
        beside = sum(b > 1 for b in busy)
        lines += ["", f"Other processes used more than one core beside {beside} of the run's {len(busy)} processes, of all subjects, and at most {max(busy):.1f}."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    return order_matrix.report(parser, render, argv)


if __name__ == "__main__":
    sys.exit(main())
