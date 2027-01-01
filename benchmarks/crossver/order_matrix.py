"""The plan matrix of the ``ordering`` suite (#669): each sort a build ran, next to what is true of its input.

    python benchmarks/crossver/order_matrix.py DIR [--subject LABEL] [--out FILE]

``DIR`` holds the ``run.json`` and ``diagnostics.json`` of one run. The suite says of
every workload whether its rows are already in the order the query needs, and
the reference checked that against the data. This file reads from the plan which
sorts ran, on how many rows, and where on the way from the source the planner stopped
knowing an order. It measures nothing, and only reads what the diagnostics hold.
"""

from __future__ import annotations

import argparse
import itertools
import re
import runpy
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [entry for entry in sys.path if entry != here]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from crossver import baselines, compare, diagnostics, output, plans, runner
    from crossver.subjects import InvalidInput
else:
    from . import baselines, compare, diagnostics, output, plans, runner
    from .subjects import InvalidInput

ORDER: dict[str, str] = runpy.run_path(str(runner.HERE / "suites" / "ordering.py"))["ORDER"]
SORTS = ("SortExec", "SortExec(TopK)", "PartialSortExec")
# What the only sort of a plan was, given what is true of the rows. Only the data says so: the planner can know less.
VERDICTS = {
    "declared": "redundant",
    "derivable": "redundant",
    "withheld": "redundant, but nothing said so",
    "essential": "essential",
    "unordered": "not asked for",
}


def keys(order: list[dict[str, Any]]) -> str:
    """Sort keys in short: the expression without the columns' positions, with ``desc`` where it descends."""
    return ", ".join(re.sub(r"@\d+\b", "", k["expr"]) + (" desc" if k["descending"] else "") for k in order)


def below(nodes: list[dict[str, Any]], index: int) -> Iterator[int]:
    """The operators under ``index`` down to the first source, following the first input."""
    while inputs := plans.children(nodes, index):
        index = inputs[0]
        yield index


def lost_at(executions: list[dict[str, Any]], nodes: list[dict[str, Any]], index: int) -> str:
    """The operator under a sort that has no order while its own input has one or it is the source, or that the order is another."""
    path = list(below(nodes, index))
    # Only down to the next operator that has an order: what is lost under that one is another sort's to answer for.
    unordered = list(itertools.takewhile(lambda i: not nodes[i]["output_ordering"], path))
    if not unordered:
        return f"nowhere: it knew {keys(nodes[path[0]]['output_ordering'])}, not {keys(nodes[index]['output_ordering'])}"
    lowest = nodes[unordered[-1]]
    stable = [e for e in executions if e["site"] == "sort_input"]
    if lowest["name"] == "StreamingTableExec" and stable:
        # `sort` reads its input through a stream that plans it separately (`TableOrder`).
        # The capture does not say which input belongs to which sort, so with several it is not guessed.
        if len(stable) > 1:
            return "the stream of a stable sort's input; there are several"
        root = stable[0]["nodes"][0]
        known = keys(root["output_ordering"])
        return f"the stream a stable sort reads its input through ({'knew ' + known if known else 'which knew none'})"
    return f"{'source ' if len(unordered) == len(path) else ''}{lowest['name']} ({lowest['partitions']} partitions)"


def rows_read(executions: list[dict[str, Any]], nodes: list[dict[str, Any]], index: int) -> int | None:
    """The rows a sort read, or ``None`` where no operator counted them."""
    n = nodes[index]
    if n["rows_in"] is not None:
        return n["rows_in"]
    if n["fetch"] is None:
        # A memory source counts no rows, but a sort without a fetch returns all it read.
        return plans.rows_out(nodes, index)
    # A stable sort's input is an execution of its own, and that of a collected table is the collection.
    for site in ("sort_input", "materialize"):
        roots = [e["nodes"] for e in executions if e["site"] == site]
        if not roots:
            continue
        if len(roots) > 1:  # The capture does not say which of them belongs to this sort.
            return None
        if (rows := plans.rows_out(roots[0], 0)) is not None:
            return rows
    return None


def sorts(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Each sort that ran: its rows, keys, partitions and fetch, and where the order was lost under it."""
    return [
        {
            "operator": n["name"],
            "rows": rows_read(record["executions"], e["nodes"], i),
            "keys": len(n["output_ordering"]),
            "partitions": n["partitions"],
            "fetch": n["fetch"],
            "compute_ns": plans.metric(n, "elapsed_compute"),
            "lost_at": lost_at(record["executions"], e["nodes"], i),
        }
        for e in record["executions"]
        for i, n in enumerate(e["nodes"])
        if n["name"] in SORTS
    ]


def merges(record: dict[str, Any]) -> list[str]:
    """Each merge of ordered partitions into one: its rows, how many partitions, and its compute time."""
    found = []
    for e in record["executions"]:
        for i, n in enumerate(e["nodes"]):
            if n["name"] == "SortPreservingMergeExec":
                (source,) = plans.children(e["nodes"], i)
                rows, inputs = amount(plans.rows_out(e["nodes"], i)), e["nodes"][source]["partitions"]
                found.append(f"{rows} of {inputs}{compute(plans.metric(n, 'elapsed_compute'))}")
    return found


def compute(nanoseconds: int | None) -> str:
    return "" if nanoseconds is None else f", {nanoseconds / 1e6:,.0f} ms"


def verdict(workload: str, found: list[dict[str, Any]]) -> str:
    """Whether the query needed its sort. ``ORDER`` speaks of the query's rows, so it cannot tell several sorts apart."""
    if len(found) > 1:
        needed = ", at least one is essential" if ORDER[workload] == "essential" else ""
        return f"{len(found)} sorts, not judged one by one{needed}"
    if found:
        return VERDICTS[ORDER[workload]]
    return "MISSING: the rows are not in order and nothing sorts" if ORDER[workload] == "essential" else "no sort"


def aggregation(record: dict[str, Any]) -> str:
    """The stages of the aggregates that ran, source first, with their partitions and rows in and out."""
    stages = []
    for a in reversed(record["aggregations"]):
        node = record["executions"][a["execution"]]["nodes"][a["node"]]
        clustering = node["details"]["group_clustering_mode"]
        rows = f"{amount(node['rows_in'])} → {amount(plans.rows_out(record['executions'][a['execution']]['nodes'], a['node']))}"
        stages.append(f"{node['details']['mode']} ×{node['partitions']}{', ' + clustering if clustering != 'None' else ''}: {rows}")
    return "; ".join(stages)


def amount(rows: int | None) -> str:
    return "?" if rows is None else f"{rows:,}"


def sources(record: dict[str, Any]) -> str:
    """The partitions of each source, and how many of them returned a row if it counts them."""
    found = []
    for e in record["executions"]:
        for i, n in enumerate(e["nodes"]):
            if not plans.children(e["nodes"], i) and not n["held"]:
                active = n["active_partitions"]
                found.append(f"{n['partitions']}" if active is None else f"{active} of {n['partitions']}")
    return ", ".join(found)


def spilled(record: dict[str, Any]) -> int:
    """Rows written to disk, by the operators that count them: a top-k and an aggregate without keys do not."""
    counts = [plans.metric(n, "spilled_rows") for e in record["executions"] for n in e["nodes"]]
    return sum(c for c in counts if c is not None)


def again(run: Any, label: str) -> dict[tuple[str, str], str]:
    """The wall ratio of the same wheel under its other label, with the range of its blocks: the noise of a row."""
    wheel = run["subjects"][label]["wheel_sha256"]
    twin = next((other for other, s in run["subjects"].items() if other != label and s["wheel_sha256"] == wheel), None)
    if twin is None:
        return {}
    return {
        (lane, row["workload"]): f"{row['ratios']['wall_s']:.2f} ({blocks['min']:.2f}–{blocks['max']:.2f})"
        for lane, rows in compare.compare(run, label, run, twin)["lanes"].items()
        for row in rows
        if row["status"] == "comparable" and (blocks := row["block_wall_ratios"])
    }


def cell(value: str) -> str:
    return value.replace("|", "\\|") or "–"


def milliseconds(seconds: float | None) -> str:
    return "–" if seconds is None else f"{seconds * 1000:,.1f}"


def transitions(record: dict[str, Any]) -> list[str]:
    """The order and distribution the plan states after each operator, source first."""
    lines = []
    for e in record["executions"]:
        nodes = e["nodes"]
        lines += [
            "",
            f"`{e['site']}`, {e['target_partitions']} partitions requested",
            "",
            "| Operator | Partitions | Order in each partition | One sequence | Rows of a key are together | Rows out |",
            "|---|---|---|---|---|---|",
        ]
        for i in reversed(range(len(nodes))):
            n = nodes[i]
            order, single = keys(n["output_ordering"]), n["partitions"] == 1
            together = "one partition" if single else n["partitioning"] if n["partitioning"].startswith("Hash") else "not known"
            row = (
                n["name"], f"{n['partitions']}", cell(order), "yes" if single and order else "no", cell(together),
                amount(plans.rows_out(nodes, i)),
            )  # fmt: skip
            lines.append(f"| {' | '.join(row)} |")
    return lines


def suite_digest(suite: str = "ordering") -> str:
    """The digest a run of ``suite`` made with this checkout records, of the module ``ORDER`` comes from among others."""
    with tempfile.TemporaryDirectory() as directory:
        return runner.stage(suite, Path(directory))


def render(run: Any, found: Any, label: str) -> str:
    """The matrix and every plan's transitions, as Markdown."""
    if found["run_sha256"] != run.sha256:
        raise InvalidInput("the diagnostics are of another run")
    if run["suite"]["id"] != "ordering":
        raise InvalidInput(f"the run is of the suite {run['suite']['id']}, which does not say what order its inputs have")
    if (here := suite_digest()) != run["suite"]["sha256"]:
        raise InvalidInput(
            f"the digest of the run's suite, version {run['suite']['version']}, and of the harness files it ran with is "
            f"{run['suite']['sha256'][:12]}, and this checkout's is {here[:12]}: its claims about the rows may be others, "
            "so use the checkout the run was made with"
        )
    timed = {(r["lane"], r["workload"]): r for r in compare.flatten(run)["records"] if r["subject"] == label}
    records = [r for r in found["records"] if r["subject"] == label]
    if not records:
        raise InvalidInput(f"there is no subject {label}")
    pin, cpus = run["plan"]["pin"], run["plan"]["cpus"]
    lines = [
        f"# Plan matrix of `{label}`",
        "",
        f"Commit `{run['subjects'][label]['commit']}`, CPUs {','.join(map(str, cpus)) if cpus else 'not pinned'}. The equivalent lane is "
        f"pinned to {pin['target_partitions']} partitions and batches of {pin['batch_size']:,} rows. Generated by `order_matrix.py`.",
        "",
        "`Sorted` counts the rows each sort read, `Merged` the rows and partitions of each order-preserving merge. Their milliseconds are the "
        "operator's own compute time in one observed trial, summed over partitions that ran at once: not a part of the wall time. "
        "`Verdict for the query` compares a plan's only sort with the data, not with what the planner knew. `Rows are` says which order the "
        "query's rows have, not what each of several sorts read, so those are not judged one by one.",
        "",
        "Times are medians of the run. `Setup` opens the input, which includes loading it where the source is in memory, and is not part of "
        "`Wall`. Two sources differ in more than their sorts, so the difference of their times is that of the layouts.",
        "",
        "| Workload | Rows are | Sorted | Order lost at | Verdict for the query | Merged | Aggregation | Source partitions | Setup ms | Wall ms | CPU ms | CPU/wall | First output ms | Peak MiB | Same build again |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    details = []
    noise = again(run, label)
    for r in records:
        name = r["workload"]
        where = f"`{name}`" if r["lane"] == "equivalent" else f"`{name}` ({r['lane']})"
        metrics = timed[r["lane"], name]["metrics"]
        wall, cpu = metrics["wall_s"], metrics["cpu_s"]
        if r["status"] == "captured":
            ran = sorts(r)
            plan = (
                "; ".join(
                    f"{amount(s['rows'])} by {s['keys']} keys ×{s['partitions']}{', fetch ' + str(s['fetch']) if s['fetch'] else ''}"
                    + compute(s["compute_ns"])
                    for s in ran
                ),
                "; ".join(dict.fromkeys(s["lost_at"] for s in ran)),
                verdict(name, ran),
                "; ".join(merges(r)),
                aggregation(r),
                sources(r),
            )
            details += ["", f"### {where}", *transitions(r)]
            if rows := spilled(r):
                details += ["", f"Spilled {rows:,} rows."]
        else:
            plan = (f"{r['status']}: {'; '.join(r.get('reasons', ['only the plan is known']))}", "", "", "", "", "")
        times = (
            milliseconds(metrics["setup_s"]),
            milliseconds(wall),
            milliseconds(cpu),
            "–" if not wall or cpu is None else f"{cpu / wall:.2f}",
            milliseconds(metrics["first_output_s"]),
            "–" if metrics["peak_rss_bytes"] is None else f"{metrics['peak_rss_bytes'] / 2**20:,.0f}",
            noise.get((r["lane"], name), "–"),
        )
        lines.append(f"| {' | '.join((where, ORDER[name], *map(cell, plan), *times))} |")
    captured = [r for r in records if r["status"] == "captured"]
    busy = [o["other_cpu_cores"] for o in run["observations"] if o.get("other_cpu_cores") is not None]
    total = sum(spilled(r) for r in captured)
    if busy:
        beside = sum(b > 1 for b in busy)
        lines += ["", f"Other processes used more than one core beside {beside} of the run's {len(busy)} processes, of all subjects, and at most {max(busy):.1f}."]
    lines += ["", f"Rows spilled to disk in all {len(captured)} captured workloads, by the operators that count them: {total:,}.", "", "## Transitions", ""]
    lines.append("What each operator states of its output, from the source to the result. It is the planner's knowledge, not the data's.")
    return "\n".join([*lines, *details]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    return report(parser, render, argv)


def report(parser: argparse.ArgumentParser, render: Callable[[Any, Any, str], str], argv: list[str] | None) -> int:
    """Print or write what ``render`` makes of a directory's run and diagnostics for one subject."""
    parser.add_argument("directory", type=Path, help="a directory with a run.json and its diagnostics.json")
    parser.add_argument("--subject", help="default: the run's first")
    parser.add_argument("--out", type=Path, help="write to this file, which may not exist, instead of printing")
    args = parser.parse_args(argv)
    try:
        run = baselines.read_run(args.directory / "run.json")
        found = diagnostics.read(args.directory / "diagnostics.json")
        text = render(run, found, args.subject or next(iter(run["subjects"])))
        if args.out:
            output.write_new({args.out: text.encode()})
        else:
            print(text, end="")
    except (InvalidInput, output.OutputExists, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
