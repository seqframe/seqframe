"""A captured plan in a form two builds can be compared in. Pure: no build, no file, no clock.

What ``seqframe._testing.capture_execution`` returns holds paths of this
machine, generated names and measurements. ``normalized`` takes the first two
out and keeps the third apart from the structure, and ``fingerprint`` is the
digest of the structure alone: operators and their edges, sort keys with
direction and NULL placement, fetch, what each operator requires of its input
and guarantees of its output, distribution, build side, partition counts, and
which direct reader answered.

A metric that is not there is ``None`` or absent, never 0. Times are per
operator and summed over partitions that ran at the same time, so they are
neither durations nor parts of one: nothing here adds those of two operators.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from .api import PACKAGES

# The site of a plan the engine makes and runs for a ``sort`` while another plan runs.
# Two of them can start in either order, so the order they were seen in means nothing.
CONCURRENT_SITES = ("sort_input",)
# Operators that pass every row on, and may not count them.
ROW_PRESERVING = ("RepartitionExec", "CooperativeExec", "StableOrderExec", "SortPreservingMergeExec")
# How many inputs an operator has, whatever a saved file says of it: ``aggregations`` reads the
# one input of the first two, and a tail has none beside the plan it holds.
INPUTS = {"AggregateExec": 1, "RepartitionExec": 1, "TailExec": 0}
# How many plans an operator holds that are not its inputs (``src/capture.rs``). Every other one holds none.
HOLDS = {"TailExec": 1}
# How the values of one metric's partitions combine. A gauge is a level, so its sum means nothing.
COMBINED = {"count": sum, "time_ns": sum, "pruning": sum, "ratio": sum, "gauge": max, "custom": None}
# The kinds whose values are a pair: a part and its total, or what was pruned and what was kept.
PAIRS = ("ratio", "pruning")
MEASURED = ("metrics", "rows_in", "active_partitions")

_DATA_FILE = re.compile(r"/?(?:[^\s,\[\](){}'\"=/]+/)+[^\s,\[\](){}'\"=/]+\.(?:parquet|csv|arrow)")
_VOLATILE = (
    # A plan's text can be printed with its metrics, or with a filter's value of the moment.
    (re.compile(r", metrics=\[.*\]$", re.M), ""),
    (re.compile(r"DynamicFilter \[[^\]]*\]"), "DynamicFilter [*]"),
    (re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"), "$UUID"),
    (re.compile(r"\b0x[0-9a-f]+\b"), "$ADDRESS"),
    # The working columns were named after the project until #606 renamed it.
    (re.compile(rf"\b__(?:{'|'.join(PACKAGES)})_"), "__package_"),
)
# ``__common_expr_7``: the number is a counter of the session, so it depends on what ran before.
_GENERATED = re.compile(r"\b(__[A-Za-z]\w*?_)(\d+)\b")
# How a line of a plan's text starts: with the operator's name, alone or before its details.
_OPERATOR = re.compile(r"(\w+Exec)(?=$|[:,\s])")
# ``tail`` holds its input's plan instead of having it as a child, and prints it on its own line (``src/ops/tail.rs``).
_TAIL_INPUT = re.compile(r"TailExec: n=\d+, input=\[")
_TAIL_EDGE = " <- "


def normalizer(inputs: Iterable[str]) -> Callable[[Any], Any]:
    """A function that takes the volatile parts out of every text of one plan.

    ``inputs`` are the paths of the workload's data. DataFusion prints a path
    without its leading slash. One function is for one plan: it numbers
    generated names in the order they first appear in.
    """
    spellings = {text for path in inputs for text in (path, path.lstrip("/"))}
    given = sorted(filter(None, spellings), key=len, reverse=True)
    names: dict[str, str] = {}
    counts: Counter[str] = Counter()

    def generated(match: re.Match[str]) -> str:
        if match[0] not in names:
            names[match[0]] = f"{match[1]}{counts[match[1]]}"
            counts[match[1]] += 1
        return names[match[0]]

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [clean(item) for item in value]
        if not isinstance(value, str):
            return value
        for path in given:
            value = value.replace(path, "$INPUT")
        value = _DATA_FILE.sub("$PATH", value)
        for pattern, text in _VOLATILE:
            value = pattern.sub(text, value)
        return _GENERATED.sub(generated, value)

    return clean


def combined_metrics(raw: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """One entry per metric name, with its value in each partition and, where that means something, in all."""
    if raw is None:
        return None
    metrics: dict[str, Any] = {}
    for m in raw:
        entry = metrics.setdefault(m["name"], {"kind": m["kind"], "by_partition": {}})
        key = "all" if m["partition"] is None else str(m["partition"])
        combine = COMBINED[m["kind"]] or max
        # An operator registers some metrics once per file or per output of a partition.
        held = entry["by_partition"].get(key)
        new = [m["value"], m["other"]]
        entry["by_partition"][key] = new if held is None else [
            combine(pair) if None not in pair else None for pair in zip(held, new, strict=True)
        ]
    for entry in metrics.values():
        entry["combined"] = combined(entry)
    return dict(sorted(metrics.items()))


def combined(entry: dict[str, Any]) -> list[int | None] | None:
    """A metric's values over all its partitions, or ``None`` where they do not combine."""
    combine = COMBINED[entry["kind"]]
    if combine is None:
        return None
    columns = zip(*entry["by_partition"].values(), strict=True)
    return [None if None in column else combine(column) for column in columns]


def metric(node: dict[str, Any], name: str) -> int | None:
    """A metric of the whole operator, or ``None`` if the operator did not report it."""
    entry = (node["metrics"] or {}).get(name)
    return entry["combined"][0] if entry and entry["combined"] else None


def by_partition(node: dict[str, Any], name: str, part: int = 0) -> list[int] | None:
    """One number of a metric in each partition, or ``None`` if the operator did not report it."""
    entry = (node["metrics"] or {}).get(name)
    if entry is None or part and entry["kind"] not in PAIRS:
        return None
    return [values[part] for values in entry["by_partition"].values()]


def children(nodes: list[dict[str, Any]], index: int) -> list[int]:
    return [i for i, node in enumerate(nodes) if node["parent"] == index]


def misshapen(execution: dict[str, Any]) -> Iterator[str]:
    """Why the operators of a plan are not those it was captured with, in the places they had.

    Every edge is either to an input or to a held plan, and an operator has as
    many of each as its kind has. Of its inputs it says so itself, with one
    ``maintains_order`` for each. What an edited file says of itself can fit a
    plan that was cut, so the operators are also held to the plan's text,
    which names each of them once more.
    """
    nodes = execution["nodes"]
    edges = Counter((node["parent"], node["held"]) for node in nodes)
    above: list[int] = []  # The operators from the root to the one before.
    places: list[tuple[int | None, str]] = []  # As ``text_tree`` has them.
    for index, node in enumerate(nodes):
        while above and above[-1] != node["parent"]:
            above.pop()
        if (node["parent"] is None) != (index == 0) or index and not above:
            yield f"node {index} ({node['name']}) is not where a tree listed from its root has it"
            return
        if index == 0 and node["held"]:
            yield f"node 0 ({node['name']}) is held, and nothing is above it to hold it"
        inside = node["held"] or above and places[above[-1]][0] is None
        # A sort with a fetch is named ``SortExec(TopK)`` and prints ``SortExec: TopK(...)``.
        places.append((None if inside else len(above), node["name"].split("(")[0]))
        above.append(index)
        inputs, holds = edges[index, False], edges[index, True]
        stated = INPUTS.get(node["name"], len(node["maintains_order"]))
        if inputs != stated:
            yield f"node {index} ({node['name']}) has {inputs} inputs, not {stated}"
        if holds != HOLDS.get(node["name"], 0):
            yield f"node {index} ({node['name']}) holds {holds} plans, not {HOLDS.get(node['name'], 0)}"
    # A literal that cuts a line of the text is in its operator's own ``display`` too. Nothing else excuses the text.
    cut = any(_TAIL_EDGE in node["display"] or len(node["display"].splitlines()) > 1 for node in nodes)
    if not cut and text_tree(execution["physical_plan"]) != places:
        yield "its physical_plan does not show the operators of its nodes"


def rows_out(nodes: list[dict[str, Any]], index: int) -> int | None:
    """The rows an operator returned: its own count, or that of the input it passes on whole."""
    rows = metric(nodes[index], "output_rows")
    if rows is None and nodes[index]["name"] in ROW_PRESERVING and nodes[index]["fetch"] is None:
        return rows_in(nodes, index)
    return rows


def rows_in(nodes: list[dict[str, Any]], index: int) -> int | None:
    """The rows its inputs returned. ``None`` for a leaf, and if one of them does not say."""
    counts = [rows_out(nodes, child) for child in children(nodes, index)]
    return None if not counts or None in counts else sum(c for c in counts if c is not None)


def active_partitions(node: dict[str, Any]) -> int | None:
    """How many partitions returned a row, or ``None`` if the operator does not count them."""
    rows = by_partition(node, "output_rows")
    return None if rows is None else sum(n > 0 for n in rows)


def underived(nodes: list[dict[str, Any]]) -> Iterator[str]:
    """The measurements of a normalized plan that do not follow from its counters and edges."""
    for index, node in enumerate(nodes):
        for name, entry in (node["metrics"] or {}).items():
            if entry["combined"] != combined(entry):
                yield f"metrics.{name}.combined of node {index}"
        if node["rows_in"] != rows_in(nodes, index):
            yield f"rows_in of node {index}"
        if node["active_partitions"] != active_partitions(node):
            yield f"active_partitions of node {index}"


def normalized(execution: dict[str, Any], inputs: Iterable[str], scrub: Callable[[Any], Any] = lambda v: v) -> dict[str, Any]:
    """One execution without what is volatile, with its metrics combined and its fingerprint.

    ``scrub`` takes out what else must not be published, before the fingerprint is made.
    """
    volatile = normalizer(inputs)

    def clean(value: Any) -> Any:
        return scrub(volatile(value))

    # The text first: it names everything in the order a reader meets it.
    text = clean(execution["physical_plan"]).rstrip()
    nodes = [
        {**clean({k: v for k, v in node.items() if k != "metrics"}), "metrics": combined_metrics(node["metrics"])}
        for node in execution["nodes"]
    ]
    for index, node in enumerate(nodes):
        node["rows_in"] = rows_in(nodes, index)
        node["active_partitions"] = active_partitions(node)
    result = {**execution, "options": clean(execution["options"]), "physical_plan": text, "nodes": nodes}
    return {**result, "fingerprint": plan_fingerprint(nodes)}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def structure(node: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in node.items() if key not in MEASURED}


def plan_fingerprint(nodes: list[dict[str, Any]]) -> str:
    """The digest of a normalized plan's structure."""
    return _digest([structure(node) for node in nodes])


def text_fingerprint(text: str) -> str:
    """The digest of a normalized plan's text, for builds that give nothing else."""
    return _digest(text)


def text_tree(text: str) -> list[tuple[int | None, str]] | None:
    """The operators in a plan's text from the root on, each with its depth, or ``None`` if a tail holds it.

    ``TailExec`` prints what it holds inside its own line, in the same order
    but without the depths. ``None`` for the whole if a part of the text does
    not start as an operator does: a line break or an arrow in a literal of
    the query cuts a line in two, and what is left would name operators that
    are not there.
    """
    operators: list[tuple[int | None, str]] = []
    for line in text.splitlines():
        depth: int | None = (len(line) - len(line.lstrip())) // 2
        parts = line.split(_TAIL_EDGE) if _TAIL_INPUT.match(line.lstrip()) else [line]
        for part in map(str.strip, parts):
            while held := _TAIL_INPUT.match(part):  # The input of a tail can start with another.
                operators.append((depth, "TailExec"))
                depth, part = None, part[held.end() :]
            operator = _OPERATOR.match(part)
            if operator is None or operator[1] == "TailExec":  # A tail that does not show its input.
                return None
            operators.append((depth, operator[1]))
    return operators


def text_operators(text: str) -> Counter[str] | None:
    """How often each operator is in a plan's text, or ``None`` if the text does not say."""
    operators = text_tree(text)
    return None if operators is None else Counter(name for _, name in operators)


def taken(routes: list[dict[str, Any]]) -> list[list[Any]]:
    """Which readers were asked and what became of it, without the threads that happened to be free."""
    return [[r["route"], r["outcome"], r["tasks"]] for r in routes]


def fingerprint(executions: list[dict[str, Any]], routes: list[dict[str, Any]]) -> str:
    """The digest of everything one trial ran."""
    plans = [[e["site"], e["fingerprint"]] for e in executions]
    ordered = [p for p in plans if p[0] not in CONCURRENT_SITES]
    concurrent = sorted(p for p in plans if p[0] in CONCURRENT_SITES)
    return _digest([taken(routes), ordered, concurrent])


def parallelism(executions: list[dict[str, Any]], routes: list[dict[str, Any]]) -> dict[str, Any]:
    """The partitions and threads there were. What was asked for is the record's ``engine``.

    ``active`` counts the partitions of the operator with the most of them
    that returned a row. A plan can have four partitions and use one.
    """
    observed = []
    for e in executions:
        active = [n["active_partitions"] for n in e["nodes"] if n["active_partitions"] is not None]
        observed.append(
            {
                "site": e["site"],
                "session_target_partitions": e["target_partitions"],
                "root": e["nodes"][0]["partitions"],
                "leaves": [n["partitions"] for i, n in enumerate(e["nodes"]) if not children(e["nodes"], i)],
                "widest": max(n["partitions"] for n in e["nodes"]),
                "active": max(active, default=None),
            }
        )
    readers = [{k: r[k] for k in ("route", "tasks", "threads", "pool")} for r in routes if r["tasks"] is not None]
    return {"executions": observed, "readers": readers}


def _skew(values: list[int] | None) -> dict[str, Any] | None:
    """How unevenly rows fell on an operator's partitions, the largest over the mean, if all of them counted."""
    if values is None:
        return None
    mean = sum(values) / len(values)
    return {"partitions": len(values), "max": max(values), "mean": mean, "max_over_mean": max(values) / mean if mean else None}


def _in_each(node: dict[str, Any], name: str, partitions: int, part: int = 0) -> list[int] | None:
    """One number of a metric in partitions 0, 1, ..., or ``None`` unless exactly these reported it."""
    values = by_partition(node, name, part)
    # The count comes first: a saved file can claim any number of partitions, and only those it lists cost memory.
    if values is None or len(values) != partitions:
        return None
    reported = dict(zip(node["metrics"][name]["by_partition"], values, strict=True))
    wanted = [str(p) for p in range(partitions)]
    return [reported[p] for p in wanted] if reported.keys() == set(wanted) else None


def rows_in_each(nodes: list[dict[str, Any]], index: int) -> list[int] | None:
    """The rows each partition of an aggregate read, or ``None`` if the counters do not cover them all.

    A partition of an aggregate reads the same partition of its input, so what
    the input returned there is the answer. An input that does not count leaves
    the aggregate's own counters: ``reduction_factor`` stops where a partial
    stage gives up, and ``skipped_aggregation_rows`` has the rest. They count
    only if they add up to ``rows_in``.
    """
    node, source = nodes[index], children(nodes, index)
    if len(source) != 1:
        return None
    workers = node["partitions"]
    returned = _in_each(nodes[source[0]], "output_rows", workers)
    if returned is not None:
        return returned
    read = _in_each(node, "reduction_factor", workers, 1)
    if read is not None and "skipped_aggregation_rows" in node["metrics"]:
        skipped = _in_each(node, "skipped_aggregation_rows", workers)
        read = None if skipped is None else [a + b for a, b in zip(read, skipped, strict=True)]
    return read if read is not None and sum(read) == rows_in(nodes, index) else None


def _below(nodes: list[dict[str, Any]], index: int) -> Iterator[int]:
    """The operators under one, down to where the plan branches or ends."""
    while len(below := children(nodes, index)) == 1:
        index = below[0]
        yield index


def _exchange(nodes: list[dict[str, Any]], path: list[int], lowest: int | None) -> dict[str, Any] | None:
    """The hash exchange in front of an aggregate, and how much it moved of what an unreduced one would have.

    The sizes are those of Arrow buffers, which can hold more than their rows
    need, and not of bytes sent anywhere. So both, and their ratio, are estimates.
    """
    index = next((i for i in path if nodes[i]["name"] == "RepartitionExec" and nodes[i]["partitioning"].startswith("Hash")), None)
    if index is None:
        return None
    moved = metric(nodes[index], "output_bytes")
    # The input of the lowest aggregate under the exchange, or its own if nothing was reduced before it.
    unreduced = metric(nodes[children(nodes, index if lowest is None else lowest)[0]], "output_bytes")
    return {
        "partitioning": nodes[index]["partitioning"],
        "preserve_order": nodes[index]["details"].get("preserve_order"),
        "rows": rows_out(nodes, index),
        "estimated_bytes": moved,
        "estimated_bytes_over_unreduced": moved / unreduced if moved is not None and unreduced else None,
    }


def aggregations(execution: dict[str, Any]) -> list[dict[str, Any]]:
    """Each aggregate of a plan, root first, with how far it reduced its input and what fed it.

    ``reduction`` is rows out over rows in, across all workers; on a
    ``Partial`` stage, partial rows over raw rows. A key that several workers
    meet is one partial row in each, so the number of groups would understate
    it. ``skipped_rows`` are rows a partial stage passed on unaggregated,
    decided while it ran; a planner that never split the aggregate shows in
    ``mode`` instead (``Single`` or ``SinglePartitioned``).
    """
    nodes = execution["nodes"]
    stages = []
    for index, node in enumerate(nodes):
        if node["name"] != "AggregateExec":
            continue
        below = list(_below(nodes, index))
        lower = [i for i in below if nodes[i]["name"] == "AggregateExec"]
        path = below[: below.index(lower[0])] if lower else below
        source = children(nodes, index)
        read, returned = node["rows_in"], metric(node, "output_rows")
        stages.append(
            {
                "node": index,
                "mode": node["details"].get("mode"),
                "group_clustering_mode": node["details"].get("group_clustering_mode"),
                "output_partitioning": node["partitioning"],
                "output_ordering": node["output_ordering"],
                "input_partitioning": nodes[source[0]]["partitioning"] if source else None,
                "input_ordering": nodes[source[0]]["output_ordering"] if source else [],
                # What stands between it and the next aggregate or the source: exchanges, sorts and merges.
                "input_path": [
                    {
                        "name": nodes[i]["name"],
                        "partitioning": nodes[i]["partitioning"],
                        "preserve_order": nodes[i]["details"].get("preserve_order"),
                        "fetch": nodes[i]["fetch"],
                    }
                    for i in path
                ],
                "rows_in": read,
                "rows_out": returned,
                "reduction": returned / read if returned is not None and read else None,
                "rows_in_skew": _skew(rows_in_each(nodes, index)),
                "rows_out_skew": _skew(_in_each(node, "output_rows", node["partitions"])),
                "skipped_rows": metric(node, "skipped_aggregation_rows"),
                "spill": {name: metric(node, name) for name in ("spill_count", "spilled_bytes", "spilled_rows")},
                "exchange": _exchange(nodes, path, lower[-1] if lower else None),
            }
        )
    return stages
