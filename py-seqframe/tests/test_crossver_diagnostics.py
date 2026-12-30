"""The diagnostics of the cross-version benchmarks (#671): what each build of a run executed.

The plans here are made by this checkout's own build. What a build without the
capture gives, and what goes wrong between a run and its diagnostics, is put
in by hand.
"""

from __future__ import annotations

import contextlib
import copy
import json
import sys
import tracemalloc
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import seqframe
from seqframe._testing import capture_execution, pinned_engine

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

from crossver import (
    api,
    cli,
    compare,
    diagnose,
    diagnostics,
    host,
    output,
    plans,
    record,
    reference,
    runner,
    subjects,
    worker,
)

ROWS = 2000


# --- Plans --------------------------------------------------------------------


@pytest.fixture
def path(tmp_path):
    table = pa.table({"k": [i // 100 for i in range(ROWS)], "v": [i * 37 % 1009 for i in range(ROWS)]})
    pq.write_table(table, tmp_path / "rows.parquet", row_group_size=250)
    return str(tmp_path / "rows.parquet")


def captured(path, build, partitions=4, batch_size=256):
    with pinned_engine(target_partitions=partitions, batch_size=batch_size):
        t = build(seqframe.SeqFrame.read_parquet(path))
    with capture_execution() as seen:
        pa.table(t)
    return seen


def executed(path, build, partitions=4, batch_size=256):
    """The outer plan of a query, normalized."""
    seen = captured(path, build, partitions, batch_size)
    return plans.normalized(next(e for e in seen["executions"] if e["site"] == "arrow_stream"), [path])


def totals(t):
    return t.agg(by=lambda r: r.k, total=lambda g: g.v.sum())


def test_a_fingerprint_does_not_depend_on_where_or_when_a_plan_ran(path, tmp_path):
    first = executed(path, totals)
    elsewhere = tmp_path / "another" / "place.parquet"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(Path(path).read_bytes())
    second = executed(str(elsewhere), totals)
    assert first["fingerprint"] == second["fingerprint"]
    assert first["physical_plan"] == second["physical_plan"]
    assert str(tmp_path) not in json.dumps([first, second])
    assert str(tmp_path).lstrip("/") not in json.dumps([first, second])
    assert "$INPUT" in first["physical_plan"]


@pytest.mark.parametrize(
    "one, other",
    [
        ("expr=[__common_expr_7@0 + __common_expr_9@1]", "expr=[__common_expr_2@0 + __common_expr_5@1]"),
        ("predicate=DynamicFilter [ empty ], x", "predicate=DynamicFilter [ v@1 < 5 ], x"),
        ("SortExec: x, metrics=[output_rows=5, elapsed_compute=1.2ms]", "SortExec: x"),
        ("[[a/b/part-0.parquet:0..9]]", "[[home/me/part-0.parquet:0..9]]"),
        ("table 3f2b8c1e-0000-4000-8000-1234567890ab at 0x7f00", "table 00000000-0000-4000-8000-1234567890ab at 0x1"),
        ("[__ltseq_position_0@2 ASC]", "[__seqframe_position_0@2 ASC]"),
    ],
    ids=["generated names", "dynamic filter", "metrics", "paths", "ids", "the old project name"],
)
def test_volatile_text_is_taken_out(one, other):
    assert plans.normalizer([])(one) == plans.normalizer([])(other)


@pytest.mark.parametrize(
    "one, other",
    [
        ("expr=[__common_expr_1@0 - __common_expr_2@1 - __common_expr_1@0]", "expr=[__common_expr_1@0 - __common_expr_2@1 - __common_expr_2@1]"),
        ("[[a/x.parquet:0..9]]", "[[a/x.parquet:0..8]]"),
        ("[v@0 ASC NULLS LAST]", "[v@0 ASC]"),
        ("predicate=v@1 < 5", "predicate=v@1 < 6"),
    ],
    ids=["which name", "byte range", "null placement", "literal"],
)
def test_meaningful_text_is_kept(one, other):
    assert plans.normalizer([])(one) != plans.normalizer([])(other)


CHANGES = {
    "an added sort": (lambda t: t.assume_sorted("k"), lambda t: t.sort("v"), 4),
    "another fetch": (lambda t: t.sort("v").head(5), lambda t: t.sort("v").head(6), 4),
    "another direction": (lambda t: t.sort("v"), lambda t: t.sort("v", desc=True), 4),
    "another filter": (lambda t: t.filter(lambda r: r.v > 5), lambda t: t.filter(lambda r: r.v > 6), 4),
}


@pytest.mark.parametrize("change", CHANGES)
def test_a_meaningful_change_changes_the_fingerprint(path, change):
    one, other, partitions = CHANGES[change]
    assert executed(path, one, partitions)["fingerprint"] == executed(path, one, partitions)["fingerprint"]
    assert executed(path, one, partitions)["fingerprint"] != executed(path, other, partitions)["fingerprint"]


def test_the_partition_count_is_part_of_the_fingerprint(path):
    assert executed(path, totals, 4)["fingerprint"] != executed(path, totals, 3)["fingerprint"]


def edits():
    """Every structural field of a node, changed on its own."""
    return {
        "name": "SortExec",
        "parent": 0,
        "held": True,
        "partitions": 77,
        "partitioning": "RoundRobinBatch(77)",
        "output_ordering": [{"expr": "k@0", "descending": True, "nulls_first": True}],
        "required_ordering": [{"hard": True, "alternatives": []}],
        "required_distribution": ["SinglePartition"],
        "maintains_order": [None],
        "fetch": 5,
        "details": {"build_side": "right"},
        "display": "another text",
    }


def test_every_structural_field_counts_and_no_measurement_does(path):
    nodes = executed(path, totals)["nodes"]
    whole = plans.plan_fingerprint(nodes)
    assert edits().keys() == plans.structure(nodes[2]).keys()
    for field, value in edits().items():
        changed = copy.deepcopy(nodes)
        assert changed[2][field] != value
        changed[2][field] = value
        assert plans.plan_fingerprint(changed) != whole, field
    for field in plans.MEASURED:
        changed = copy.deepcopy(nodes)
        changed[2][field] = None
        assert plans.plan_fingerprint(changed) == whole, field


def tail_of_a_tail(t):
    return t.sort("v").tail(9).filter(lambda r: r.k > 1).tail(5)


@pytest.mark.parametrize(
    ("build", "tails"),
    [(totals, 0), (lambda t: t.sort("v").tail(5), 1), (tail_of_a_tail, 2)],
    ids=["group", "tail", "tail_of_a_tail"],
)
def test_the_text_of_a_plan_has_the_operators_of_its_tree(path, build, tails):
    """``TailExec`` prints its input's plan on its own line, where a count of lines does not see it."""
    execution = executed(path, build)
    names = Counter(node["name"] for node in execution["nodes"])
    assert names["TailExec"] == tails
    assert plans.text_operators(execution["physical_plan"]) == names


SHAPES = {
    "group": totals,
    "tail_of_a_tail": tail_of_a_tail,
    "limit": lambda t: t.sort("v").slice(3, 9),
    "window": lambda t: t.sort("v").derive(before=lambda r: r.v.shift(1)),
    "distinct": lambda t: t.distinct("k"),
    "join": lambda t: t.join(t.filter(lambda r: r.v > 50), on=lambda a, b: a.k == b.k, how="inner"),
    "semi_join": lambda t: t.semi_join(t.filter(lambda r: r.v > 50), on=lambda a, b: a.k == b.k),
    "asof_join": lambda t: t.assume_sorted("k").asof_join(t.assume_sorted("k"), on=lambda a, b: a.k >= b.k),
    "union": lambda t: t.union(t.filter(lambda r: r.v > 50)),
    "tail_of_a_union": lambda t: t.union(t.filter(lambda r: r.v > 50)).tail(5),
    "union_of_tails": lambda t: t.sort("v").tail(9).union(tail_of_a_tail(t)),
    "literal_that_cuts_the_text": lambda t: t.derive(s=lambda r: r.v.cast("string")).filter(lambda r: r.s != "a\nSortExec: b <- c").tail(5),
}


def subtree(nodes, index):
    """The operators from ``index`` on that are below it, and it."""
    kept = {index}
    for i in range(index + 1, len(nodes)):
        if nodes[i]["parent"] in kept:
            kept.add(i)
    return kept


def without(nodes, gone):
    """The operators that are not ``gone``, with their edges."""
    kept = [i for i in range(len(nodes)) if i not in gone]
    return [{**nodes[i], "parent": None if nodes[i]["parent"] is None else kept.index(nodes[i]["parent"])} for i in kept]


@pytest.mark.parametrize("shape", SHAPES)
def test_every_operator_of_a_captured_plan_has_the_inputs_it_states(path, shape):
    """What refuses a saved plan that was cut must not refuse one that was captured."""
    seen = captured(path, SHAPES[shape])["executions"]
    assert seen
    for execution in seen:
        whole = plans.normalized(execution, [path])
        nodes = whole["nodes"]
        assert list(plans.misshapen(whole)) == []
        for index, node in enumerate(nodes[1:], 1):
            # Whatever is cut out with all that is below it, by an edge of either kind.
            left = without(nodes, subtree(nodes, index))
            assert list(plans.misshapen({**whole, "nodes": left})), node["name"]
            # And whatever the operator above it then says of its own inputs.
            left[node["parent"]] = {**left[node["parent"]], "maintains_order": [False] * len(plans.children(left, node["parent"]))}
            if shape != "literal_that_cuts_the_text":
                assert list(plans.misshapen({**whole, "nodes": left})), node["name"]
            # And an edge that is taken for one of the other kind.
            other = [{**n, "held": n["held"] != (i == index)} for i, n in enumerate(nodes)]
            assert list(plans.misshapen({**whole, "nodes": other})), node["name"]


@pytest.mark.parametrize("literal", ["a <- b", "a\nb"])
def test_operators_are_not_counted_in_a_text_a_literal_cuts(literal):
    t = seqframe.SeqFrame.from_arrow(pa.table({"s": ["a", literal]})).filter(lambda r: r.s == literal).tail(1)
    text = t._explain_pipeline()["physical_plan"]
    assert "a <- b" in text  # A tail also prints a line break this way.
    assert plans.text_operators(text) is None


@pytest.mark.parametrize("text", ["TailExec: n=5", "FilterExec: s@0 = a\nb\n  DataSourceExec: x", "no plan"])
def test_operators_are_not_counted_in_a_text_that_does_not_show_them(text):
    assert plans.text_operators(text) is None


def test_the_order_concurrent_inputs_were_seen_in_does_not_count():
    def execution(site, digest):
        return {"site": site, "fingerprint": digest}

    outer, a, b = execution("arrow_stream", "o"), execution("sort_input", "a"), execution("sort_input", "b")
    assert plans.fingerprint([outer, a, b], []) == plans.fingerprint([outer, b, a], [])
    assert plans.fingerprint([outer, a], []) != plans.fingerprint([outer, b], [])


def test_a_reader_that_declined_has_another_fingerprint_than_one_that_ran():
    route = {"route": "r", "outcome": "ran", "reason": None, "tasks": 4, "threads": 4, "pool": 8}
    assert plans.fingerprint([], [route]) == plans.fingerprint([], [{**route, "threads": 2}])
    assert plans.fingerprint([], [route]) != plans.fingerprint([], [{**route, "outcome": "declined"}])


# --- Metrics ------------------------------------------------------------------


def raw(name, kind, *values):
    return [{"name": name, "kind": kind, "partition": p, "value": v, "other": o} for p, v, o in values]


def test_metrics_are_combined_by_what_they_are():
    combined = plans.combined_metrics(
        [
            *raw("output_rows", "count", (0, 3, None), (1, 4, None), (0, 5, None)),
            *raw("peak", "gauge", (0, 3, None), (1, 9, None)),
            *raw("pruned", "pruning", (0, 1, 2), (1, 3, 4)),
            *raw("special", "custom", (0, 1, None)),
        ]
    )
    assert combined["output_rows"] == {"kind": "count", "by_partition": {"0": [8, None], "1": [4, None]}, "combined": [12, None]}
    assert combined["peak"]["combined"] == [9, None]
    assert combined["pruned"]["combined"] == [4, 6]
    assert combined["special"]["combined"] is None
    assert plans.combined_metrics(None) is None
    assert plans.combined_metrics([]) == {}


def test_an_aggregation_says_how_it_was_split_and_how_far_each_stage_reduced(path):
    final, partial = plans.aggregations(executed(path, totals))
    assert (final["mode"], partial["mode"]) == ("FinalPartitioned", "Partial")
    assert (partial["rows_in"], final["rows_out"]) == (ROWS, 20)
    assert partial["rows_out"] == final["rows_in"] >= 20
    assert partial["reduction"] == partial["rows_out"] / ROWS
    assert partial["skipped_rows"] == 0
    assert final["skipped_rows"] is None  # It has no such counter.
    assert partial["rows_in_skew"]["partitions"] == 4
    assert partial["rows_in_skew"]["mean"] == ROWS / 4
    assert partial["exchange"] is None  # Only a round-robin one is under it.
    exchange = final["exchange"]
    assert exchange["partitioning"].startswith("Hash(")
    assert (exchange["rows"], exchange["preserve_order"]) == (partial["rows_out"], "false")
    assert 0 < exchange["estimated_bytes_over_unreduced"] < 1
    assert final["spill"] == {"spill_count": 0, "spilled_bytes": 0, "spilled_rows": 0}


@pytest.mark.parametrize("keys", [100, 10_000, 300_000, 1_000_000])
@pytest.mark.parametrize("order", ["shuffled", "sorted"])
def test_the_counters_that_tell_aggregation_strategies_apart(tmp_path, order, keys):
    """The table in docs/BENCHMARK_CROSS_VERSION.md, whose conclusions rest on these."""
    n, partitions = 1_000_000, 4
    rng = np.random.default_rng(0)
    k = rng.permutation(n) if keys == n else rng.integers(0, keys, n)
    k = np.sort(k) if order == "sorted" else k
    path = str(tmp_path / "keys.parquet")
    pq.write_table(pa.table({"k": k, "v": np.arange(n)}), path, row_group_size=n // 8)
    build = (lambda t: totals(t.assume_sorted("k"))) if order == "sorted" else totals
    execution = executed(path, build, partitions, batch_size=8192)
    final, partial = plans.aggregations(execution)
    groups = len(np.unique(k))
    assert (final["mode"], partial["mode"], final["rows_out"]) == ("FinalPartitioned", "Partial", groups)
    assert "SortExec" not in {node["name"] for node in execution["nodes"]}
    assert final["exchange"]["preserve_order"] == ("true" if order == "sorted" else "false")
    source = execution["nodes"][partial["node"] + 1]
    read = plans.rows_in_each(execution["nodes"], partial["node"])
    assert read == [source["metrics"]["output_rows"]["by_partition"][str(p)][0] for p in range(partitions)]
    assert sum(read) == partial["rows_in"] == n
    assert partial["rows_in_skew"] == plans._skew(read)
    del source["metrics"]["output_rows"]["by_partition"]["0"]  # The aggregate's own counters say the same.
    assert plans.rows_in_each(execution["nodes"], partial["node"]) == read
    if order == "sorted":
        assert (final["group_clustering_mode"], partial["group_clustering_mode"]) == ("Full", "Full")
        assert groups <= partial["rows_out"] < groups + partitions  # A key is in two partitions only at a cut.
        assert partial["skipped_rows"] is None  # Streaming never stops trying.
    else:
        assert partial["group_clustering_mode"] == "None"
        if keys <= 10_000:
            assert groups <= partial["rows_out"] <= groups * partitions
            assert partial["skipped_rows"] == 0
        else:
            # Some partition reads at least a quarter of the rows, which is more than the probe needs.
            assert partial["skipped_rows"] > 0
            assert partial["reduction"] > 0.8


def skipping():
    """A plan whose partial stage gives up, over partitions that read 250,000 and 150,000 rows.

    The table is dealt out in batches of 150,000, 150,000 and 100,000. One is
    more than the probe needs, so each partition aggregates its first and the
    busier one skips the last.
    """
    n = 400_000
    with pinned_engine(target_partitions=2, batch_size=150_000):
        t = seqframe.SeqFrame.from_arrow(pa.table({"k": range(n), "v": range(n)}))
    with capture_execution() as seen:
        assert pa.table(totals(t)).num_rows == n
    execution = plans.normalized(seen["executions"][0], [])
    final, partial = plans.aggregations(execution)
    return execution, final, partial


def test_a_skip_at_run_time_is_not_a_stage_the_planner_left_out():
    """Every key is its own group, so the partial stage finds nothing to reduce and stops trying."""
    _, final, partial = skipping()
    assert (final["mode"], partial["mode"]) == ("FinalPartitioned", "Partial")
    assert partial["skipped_rows"] == 100_000
    assert partial["reduction"] == 1


UNEVEN = {"partitions": 2, "max": 250_000, "mean": 200_000, "max_over_mean": 1.25}


def test_the_rows_a_partition_skipped_count_in_its_input():
    execution, _, partial = skipping()
    aggregated = plans.by_partition(execution["nodes"][partial["node"]], "reduction_factor", 1)
    assert aggregated == [150_000, 150_000]  # Which alone would look even.
    assert plans.rows_in_each(execution["nodes"], partial["node"]) == [250_000, 150_000]
    assert partial["rows_in_skew"] == UNEVEN
    assert partial["rows_in_skew"]["mean"] * partial["rows_in_skew"]["partitions"] == partial["rows_in"] == 400_000


def over_an_input_that_does_not_count():
    """The same plan with an operator under the aggregate that passes rows on and has no metrics."""
    execution, _, partial = skipping()
    nodes, index = execution["nodes"], partial["node"]
    source = nodes[index + 1]
    for node in nodes[index + 1 :]:
        node["parent"] += 1
    nodes.insert(index + 1, {**source, "name": "CooperativeExec", "parent": index, "metrics": None})
    return execution, nodes[index]["metrics"]


def test_an_input_that_does_not_count_leaves_the_rows_to_the_aggregate():
    execution, metrics = over_an_input_that_does_not_count()
    assert plans.aggregations(execution)[-1]["rows_in_skew"] == UNEVEN
    # Partitions register in the order they start, so the two counters can list them differently.
    counts = metrics["skipped_aggregation_rows"]
    for order in (("0", "1"), ("1", "0")):
        counts["by_partition"] = {p: counts["by_partition"][p] for p in order}
        assert plans.aggregations(execution)[-1]["rows_in_skew"] == UNEVEN


@pytest.mark.parametrize(
    "lose",
    [
        lambda metrics: metrics.pop("reduction_factor"),
        lambda metrics: metrics["reduction_factor"].update(kind="count"),
        lambda metrics: metrics["reduction_factor"]["by_partition"].pop("1"),
        lambda metrics: metrics.pop("skipped_aggregation_rows"),
        lambda metrics: metrics["skipped_aggregation_rows"]["by_partition"].pop("1"),
        lambda metrics: metrics["skipped_aggregation_rows"].update(by_partition={"all": [100_000, None]}),
    ],
    ids=["no rows read", "another kind", "a partition's rows read", "no skipped rows", "a partition's skipped rows", "skipped rows of no partition"],
)
def test_counters_that_do_not_cover_the_input_give_no_skew(lose):
    execution, metrics = over_an_input_that_does_not_count()
    lose(metrics)
    stage = plans.aggregations(execution)[-1]
    assert (stage["rows_in"], stage["rows_in_skew"]) == (400_000, None)


def test_an_input_that_misses_a_partition_is_not_its_distribution():
    execution, _, partial = skipping()
    nodes, index = execution["nodes"], partial["node"]
    del nodes[index + 1]["metrics"]["output_rows"]["by_partition"]["1"]
    assert plans.aggregations(execution)[-1]["rows_in_skew"] == UNEVEN  # From the aggregate's own counters.
    del nodes[index]["metrics"]["reduction_factor"]
    assert plans.aggregations(execution)[-1]["rows_in_skew"] is None


@pytest.mark.parametrize(
    "reported",
    [
        {"1": [0, None], "2": [1, None], "3": [4, None]},
        {"0": [0, None], "1": [0, None], "2": [1, None]},
        {"all": [5, None]},
        {"0": [0, None], "1": [0, None], "2": [1, None], "all": [4, None]},
        {"0": [0, None], "1": [0, None], "2": [1, None], "4": [4, None]},
        {"0": [0, None], "1": [0, None], "2": [1, None], "3": [4, None], "4": [0, None]},
    ],
    ids=["no empty partition", "no busy partition", "rows of no partition", "some rows of no partition", "another partition", "one too many"],
)
def test_counters_that_do_not_cover_the_output_give_no_skew(path, reported):
    execution = executed(path, totals)
    stage = plans.aggregations(execution)[0]
    node = execution["nodes"][stage["node"]]
    counts = node["metrics"]["output_rows"]
    assert node["partitions"] == 4
    # Partitions register in the order they start.
    counts["by_partition"] = {"3": [4, None], "0": [0, None], "2": [1, None], "1": [0, None]}
    whole = {"partitions": 4, "max": 4, "mean": 1.25, "max_over_mean": 3.2}
    assert plans.aggregations(execution)[0]["rows_out_skew"] == whole
    counts["by_partition"] = reported
    counts["combined"] = plans.combined(counts)
    stage = plans.aggregations(execution)[0]
    assert (stage["rows_out"], stage["rows_out_skew"]) == (counts["combined"][0], None)


def test_an_aggregation_on_one_partition_is_planned_in_one_stage(path):
    (stage,) = plans.aggregations(executed(path, totals, partitions=1))
    assert (stage["mode"], stage["rows_in"], stage["rows_out"]) == ("Single", ROWS, 20)
    assert stage["exchange"] is None


def test_an_aggregation_of_nothing_has_no_reduction(path):
    stages = plans.aggregations(executed(path, lambda t: totals(t.filter(lambda r: r.v < 0))))
    assert [s["reduction"] for s in stages] == [None, None]
    assert [s["rows_in"] for s in stages] == [0, 0]


def test_partitions_that_did_nothing_are_told_from_those_that_were_planned(path):
    """One batch goes to one of the four sorts, and the plan says four all the same."""
    with pinned_engine(target_partitions=4):  # The default batch size holds the whole table.
        t = seqframe.SeqFrame.read_parquet(path).sort("v")
    with capture_execution() as seen:
        pa.table(t)
    executions = [plans.normalized(e, [path]) for e in seen["executions"]]
    observed = {e["site"]: e for e in plans.parallelism(executions, [])["executions"]}
    outer = observed["arrow_stream"]
    assert (outer["session_target_partitions"], outer["widest"]) == (4, 4)
    assert 1 <= outer["active"] <= 4
    sort = next(n for e in executions for n in e["nodes"] if n["name"] == "SortExec")
    assert sort["active_partitions"] == sum(v[0] > 0 for v in sort["metrics"]["output_rows"]["by_partition"].values())
    assert observed["sort_input"]["session_target_partitions"] == 1


# --- A run and its diagnostics ------------------------------------------------

SUITE = runner.load_suite("foundation")
SMALL = ("group_sum_10k", "sort_tail_10k", "session_count_10k")


@pytest.fixture(scope="module")
def events(tmp_path_factory):
    dataset = SUITE.dataset("events-10k")
    path = tmp_path_factory.mktemp("diagnostics") / "events.parquet"
    pq.write_table(dataset.generate(dataset), path, row_group_size=dataset.row_group_rows)
    return path


def subject(label, digest):
    return {
        "label": label,
        "requested": {"kind": "wheel", "value": "x.whl"},
        **dict.fromkeys(("commit", "tag_object", "build", "wheel_tags", "wheel_generator")),
        "version": "1",
        "wheel": "x.whl",
        "wheel_sha256": digest * 64,
        "extension": "seqframe/seqframe_core.abi3.so",
        "extension_sha256": digest * 64,
        "build_note": "not built here",
        "files": {},
    }


class Bench:
    """The harness on this checkout's build, in this process: nothing is installed, and the rest is real.

    ``old`` stands for a build from before the capture.
    """

    def __init__(self, tmp_path, events, monkeypatch):
        self.tmp_path = tmp_path
        self.store = subjects.Store(tmp_path / "store")
        self.subjects = [subject("old", "a"), subject("new", "b")]
        self.answer = lambda script, request, response: None
        self.scripts = []
        digest = subjects.sha256_file(events)
        described = {"events-10k": {**api.describe_generated(SUITE.dataset("events-10k")), "sha256": digest}}
        monkeypatch.setattr(runner, "environment", lambda store, wheel, *rest: Path(str(wheel)))
        monkeypatch.setattr(diagnostics, "environment", lambda store, wheel, *rest: Path(str(wheel)))
        monkeypatch.setattr(runner, "prepare", lambda *args: ({"events-10k": events}, copy.deepcopy(described), {}))
        monkeypatch.setattr(runner.Session, "call", lambda session, python, script, request: self.call(python, script, request))

    def call(self, python, script, request):
        self.scripts.append(script)
        if script == "reference.py":
            return reference.validate(SUITE, request)
        workload = SUITE.workload(request["workload"])
        adapter, reason = worker.choose_adapter(seqframe, workload, request["contract"])
        assert reason == ""
        context, engine, _ = worker.layout(seqframe, request["pin"])
        measure = diagnose.observe if script == "diagnose.py" else worker.measure
        hidden = pytest.MonkeyPatch()
        with hidden.context() as patch, context:
            if str(python).startswith("a"):
                patch.setattr(diagnose, "execution_capture", lambda package: None)
            measured = measure(seqframe, workload, adapter, request)
        response = {
            "interpreter": {"python": "3.13.0", "implementation": "CPython", "dependencies": {"pyarrow": "1"}},
            "adapter": adapter.name,
            "contract": adapter.contract,
            "engine": engine,
            **measured,
        }
        self.answer(script, request, response)
        return response

    def run(self, workloads=SMALL):
        plan = {
            "lanes": list(record.LANES),
            "workloads": list(workloads),
            "blocks": 1,
            "warmups": 1,
            "trials": 2,
            "pin": {"target_partitions": 2, "batch_size": 1024},
            "cpus": None,
        }
        with self.session() as session:
            return runner.execute(session, [dict(s) for s in self.subjects], plan, lambda message: None)

    @contextlib.contextmanager
    def session(self):
        with closing(runner.Session("foundation", self.store, self.tmp_path / "repo", 9)) as session:
            yield session

    def diagnose(self, run):
        with self.session() as session:
            diagnostics.require_pairable(session, run)
            return diagnostics.collect(session, run, [dict(s) for s in self.subjects], lambda message: None)


@pytest.fixture
def bench(tmp_path, events, monkeypatch):
    return Bench(tmp_path, events, monkeypatch)


def test_a_run_is_paired_with_what_its_builds_executed(bench, events):
    run = bench.run()
    assert set(bench.scripts) == {"worker.py", "reference.py"}
    found = bench.diagnose(run)
    assert found["run_sha256"] == run.sha256
    assert found["suite_sha256"] == run["suite"]["sha256"]
    new, old = found.of("new"), found.of("old")
    assert len(new) == len(old) == len(SMALL) * 2
    for (lane, name), r in new.items():
        assert r["status"] == "captured"
        assert len(set(r["trial_fingerprints"])) == 1 and len(r["trial_fingerprints"]) == 2
        assert r["engine"] == run.observations("new", lane, name)[0]["engine"]
        assert r["captured_over_plain"] > 0 and r["plain_over_run"] > 0
        assert len(r["timings"]["plain"]["wall_s"]) == len(r["timings"]["captured"]["wall_s"]) == 2
        assert r["same_digests_as_run"] or name == "group_sum_10k"  # Sums of floats can differ in the last digit.
    assert "events.parquet" not in found.data.decode()
    # Pinned to two partitions, and one per CPU by default: requested and observed are separate.
    pinned = new["equivalent", "group_sum_10k"]
    assert pinned["engine"]["target_partitions"] == 2
    assert [a["mode"] for a in pinned["aggregations"]] == ["FinalPartitioned", "Partial"]
    assert pinned["parallelism"]["executions"][0]["widest"] == 2
    scalar = new["equivalent", "session_count_10k"]
    assert (scalar["executions"], scalar["routes"][0]["outcome"]) == ([], "ran")
    assert scalar["parallelism"]["readers"][0]["tasks"] == 2
    assert "no plan was executed" in scalar["missing"]["executions"]
    # A build from before the capture shows a stream's plan, and nothing of a scalar.
    shown = old["equivalent", "group_sum_10k"]
    assert (shown["status"], shown["hook"]) == ("planned", "_explain_pipeline")
    assert shown["timings"]["captured"] is None and shown["captured_over_plain"] is None
    assert "did not run" in shown["missing"]["metrics"]
    assert old["equivalent", "session_count_10k"]["status"] == "unavailable"


def test_a_local_path_anywhere_in_a_plan_is_redacted_and_the_record_still_whole(bench):
    run = bench.run(SMALL[:1])
    repo = str((bench.tmp_path / "repo").resolve())

    def leak(script, request, response):
        for seen in response.get("captures", ()):
            seen["executions"][0]["nodes"][0]["display"] += f" {repo}/x"
        if response.get("explained"):
            response["explained"]["physical_plan"] += f" {repo}/x"

    bench.answer = leak
    found = bench.diagnose(run)
    assert {r["status"] for r in found["records"]} == {"captured", "planned"}
    assert repo not in found.data.decode()
    assert "$REPO/x" in found.data.decode()


def test_diagnostics_change_neither_the_run_nor_the_suites_digest(bench):
    run = bench.run(SMALL[:1])
    before = run.data
    bench.diagnose(run)
    assert run.data == before
    with bench.session() as session:
        assert session.suite_sha256 == run["suite"]["sha256"]
    assert "diagnose.py" not in runner.STAGED


def test_a_run_of_another_suite_lock_or_machine_is_refused_with_the_reason(bench, monkeypatch):
    run = bench.run(SMALL[:1])
    changed = json.loads(run.data)
    changed["suite"]["sha256"] = "0" * 64
    changed["requirements_sha256"] = "0" * 64
    changed["host"]["kernel"] = "another"
    with pytest.raises(diagnostics.Unpairable) as refused:
        bench.diagnose(record.Run(json.dumps(changed).encode()))
    for part in ("the suite", "the locked dependencies", "host.kernel", "stays valid"):
        assert part in str(refused.value)
    assert "host.machine" not in str(refused.value)
    assert "diagnose.py" not in bench.scripts


def test_storage_does_not_keep_a_run_from_being_diagnosed(bench):
    """It moves the peak RSS alone (#616), which diagnostics do not hold, and an older run did not record it."""
    run = bench.run(SMALL[:1])
    assert "storage" in run["host"]
    elsewhere, older = json.loads(run.data), json.loads(run.data)
    elsewhere["host"]["storage"]["store"] = {"filesystem": "another", "block_bytes": 1}
    older["schema"] = record.WITHOUT_STORAGE
    del older["host"]["storage"]
    for saved in (elsewhere, older):
        found = bench.diagnose(record.Run(json.dumps(saved).encode()))
        assert {r["status"] for r in found["records"]} <= {"captured", "planned"}


def test_another_wheel_or_other_data_cannot_be_paired(bench):
    run = bench.run(SMALL[:1])
    changed = json.loads(run.data)
    changed["suite"]["datasets"]["events-10k"]["sha256"] = "0" * 64
    with pytest.raises(diagnostics.Unpairable, match="data of the run"):
        bench.diagnose(record.Run(json.dumps(changed).encode()))
    bench.subjects[1] = subject("new", "c")
    with pytest.raises(diagnostics.Unpairable, match="^new could only be built again"):
        bench.diagnose(run)


def runs_with(**changed):
    """The answer of a process whose environment is another one, though the lock and the wheel are the same."""
    return lambda response: response["interpreter"].update(changed)


UNPAIRED = {
    "another Python": (runs_with(python="3.13.1"), "its Python is 3.13.1, the run's 3.13.0"),
    "another implementation": (runs_with(implementation="PyPy"), "its implementation is PyPy, the run's CPython"),
    "another dependency": (runs_with(dependencies={"pyarrow": "2"}), "its dependency pyarrow is 2, the run's 1"),
    "a dependency more": (
        runs_with(dependencies={"pyarrow": "1", "pandas": "3"}),
        "its dependency pandas is 3, the run's not installed",
    ),
    "a dependency less": (runs_with(dependencies={}), "its dependency pyarrow is not installed, the run's 1"),
    "another adapter": (lambda response: response.update(adapter="other"), "its adapter is other"),
    "another layout": (lambda response: response["engine"].update(target_partitions=7), "its engine is"),
    "a failure": (lambda response: response.update(status="execution_failure", reason="it broke"), "it broke"),
}


@pytest.mark.parametrize("change", UNPAIRED)
def test_a_process_that_did_something_else_explains_nothing(bench, change):
    run = bench.run(SMALL[:1])
    alter, reason = UNPAIRED[change]
    bench.answer = lambda script, request, response: alter(response) if script == "diagnose.py" else None
    for r in bench.diagnose(run)["records"]:
        assert r["status"] == "unpaired"
        assert any(reason in why for why in r["reasons"])
        assert "executions" not in r and "timings" not in r


def test_a_process_that_died_is_unpaired_for_that_reason_alone(bench):
    """It says nothing of its interpreter, which is no evidence of another one."""
    run = bench.run(SMALL[:1])

    def die(script, request, response):
        if script == "diagnose.py":
            response.clear()
            response.update(status="execution_failure", reason="the process ended with -9")

    bench.answer = die
    for r in bench.diagnose(run)["records"]:
        assert (r["status"], "the process ended with -9" in r["reasons"][-1]) == ("unpaired", True)
        assert not any("Python" in why or "dependency" in why for why in r["reasons"])


@pytest.mark.parametrize("kind", ["plain", "captured"])
def test_a_wrong_answer_of_either_kind_of_trial_explains_nothing(bench, monkeypatch, kind):
    """The two kinds are timed against each other, so a wrong one leaves no overhead to report."""
    run = bench.run(("sort_tail_10k",))
    write, spoiled = worker.write_result, []

    def spoil(result, path, pa):
        # One trial of the kind returns a row too few; every other result is right.
        if path.endswith(f".{kind}.1"):
            spoiled.append(path)
            result = result.slice(1)
        write(result, path, pa)

    monkeypatch.setattr(worker, "write_result", spoil)
    found = bench.diagnose(run)
    monkeypatch.undo()
    new, old = found.of("new"), found.of("old")
    for r in new.values():
        assert r["status"] == "unpaired"
        (reason,) = r["reasons"]
        assert reason.startswith(f"its {kind} trials are wrong_result, the run valid: trials 2: ")
        assert "timings" not in r and "captured_over_plain" not in r
    # A build without the capture has plain trials only.
    assert {r["status"] for r in old.values()} == {"unpaired" if kind == "plain" else "planned"}
    assert len(spoiled) == (4 if kind == "plain" else 2)


def test_the_results_of_both_kinds_of_trial_are_recorded(saved):
    new, old = (record_of(saved, label, "sort_tail_10k")["results"] for label in ("new", "old"))
    assert new["plain"] == new["captured"] == old["plain"]
    assert len(new["plain"]) == 1  # Both trials gave the one right answer.
    assert old["captured"] is None


def test_what_the_run_could_not_time_is_unavailable(bench):
    def fail(script, request, response):
        if script == "worker.py":
            response.clear()
            response.update(status="execution_failure", reason="no result")

    bench.answer = fail
    run = bench.run(SMALL[:1])
    records = bench.diagnose(run)["records"]
    assert {r["status"] for r in records} == {"unavailable"}
    assert records[0]["reasons"] == ["the run has no timing to explain: it is execution_failure", "no result"]
    assert "diagnose.py" not in bench.scripts


# --- Saved diagnostics --------------------------------------------------------


@pytest.fixture(scope="module")
def saved(tmp_path_factory, events):
    with pytest.MonkeyPatch.context() as patch:
        bench = Bench(tmp_path_factory.mktemp("saved"), events, patch)
        return json.loads(bench.diagnose(bench.run()).data)


def reread(value):
    return diagnostics.Diagnostics(json.dumps(value).encode())


def record_of(value, label, name, lane="equivalent"):
    return next(r for r in value["records"] if (r["subject"], r["workload"], r["lane"]) == (label, name, lane))


def scan(value):
    """The operator that reads the file, in the plan of an aggregation."""
    nodes = record_of(value, "new", "group_sum_10k")["executions"][0]["nodes"]
    return next(n for n in nodes if n["name"] == "DataSourceExec")


def scan_parent(value):
    nodes = record_of(value, "new", "group_sum_10k")["executions"][0]["nodes"]
    parent = nodes[scan(value)["parent"]]
    assert parent["name"] != "AggregateExec"  # Whose rows are checked through ``aggregations`` anyway.
    return parent


def timings(value, kind="plain", name="group_sum_10k"):
    return record_of(value, "new", name)["timings"][kind]


def grouped_metric(value, name):
    """A metric of the partial stage, whose rows read are counted by its ``reduction_factor``."""
    nodes = record_of(value, "new", "group_sum_10k")["executions"][0]["nodes"]
    return next(n for n in nodes if n["details"].get("mode") == "Partial")["metrics"][name]


def skew_without_a_partition(value):
    """Count the final stage's rows in one partition less, and state the skew of those that are left."""
    r = record_of(value, "new", "group_sum_10k")
    stage = r["aggregations"][0]
    node = r["executions"][0]["nodes"][stage["node"]]
    counts = node["metrics"]["output_rows"]["by_partition"]
    _, (rows, _) = counts.popitem()
    next(iter(counts.values()))[0] += rows  # So that the skew is all that changes.
    node["active_partitions"] = plans.active_partitions(node)
    r["parallelism"] = plans.parallelism(r["executions"], r["routes"])
    stage["rows_out_skew"] = plans._skew(plans.by_partition(node, "output_rows"))


def without_an_input(value, name, *, sealed=False):
    """Cut a plan below the last operator called ``name``, and with ``sealed`` make the plan's own statements fit."""
    r = record_of(value, "new", "group_sum_10k")
    execution = r["executions"][0]
    nodes = execution["nodes"]
    index = max(i for i, n in enumerate(nodes) if n["name"] == name)
    assert plans.children(nodes, index) == [index + 1]
    del nodes[index + 1 :]
    if sealed:
        nodes[index].update(maintains_order=[], required_distribution=[], required_ordering=[])
        for i, node in enumerate(nodes):
            node["rows_in"] = plans.rows_in(nodes, i)
        execution["fingerprint"] = plans.plan_fingerprint(nodes)
        r["fingerprint"] = plans.fingerprint(r["executions"], r["routes"])
        r["trial_fingerprints"] = [r["fingerprint"]] * 2


def with_a_second_input(value):
    nodes = record_of(value, "new", "group_sum_10k")["executions"][0]["nodes"]
    nodes.append(copy.deepcopy(nodes[-1]))


EDITS = {
    **{
        f"{what} without its input{', sealed' * sealed}": (
            lambda v, name=name, sealed=sealed: without_an_input(v, name, sealed=sealed),
            rf"new, equivalent, group_sum_10k: execution 0 is not whole: node \d+ \({name}\) has 0 inputs",
        )
        for what, name in (("an aggregate", "AggregateExec"), ("an exchange", "RepartitionExec"))
        for sealed in (False, True)
    },
    "an operator with an input too many": (with_a_second_input, r"execution 0 is not whole: node \d+ \(\w+\) has 2 inputs"),
    "a record of another wheel": (
        lambda v: record_of(v, "new", "group_sum_10k").update(wheel_sha256="0" * 64),
        f"its wheel_sha256 is .*{'0' * 64}.* and a subject is one build",
    ),
    "a record of another commit": (
        lambda v: record_of(v, "new", "group_sum_10k").update(commit="0" * 40),
        f"its commit is .*{'0' * 40}.* and a subject is one build",
    ),
    "a record of a commit nobody recorded": (
        lambda v: [r.update(commit="0" * 40) for r in v["records"] if r["subject"] == "new" and r["workload"] != "group_sum_10k"],
        "its commit is .*None.* and a subject is one build",
    ),
    "a trial without its fingerprint": (
        lambda v: record_of(v, "new", "group_sum_10k")["trial_fingerprints"].pop(0),
        "it has 1 of trial_fingerprints, not one for each of the 2 trials",
    ),
    "a fingerprint of no trial": (
        lambda v: record_of(v, "new", "group_sum_10k")["trial_fingerprints"].insert(0, "0" * 64),
        "it has 3 of trial_fingerprints",
    ),
    **{
        f"a {kind} trial without its {name}": (
            lambda v, kind=kind, name=name: timings(v, kind)[name].pop(),
            rf"it has 1 of timings.{kind}.{name}, not one for each of the 2 trials",
        )
        for kind in diagnostics.KINDS
        for name in diagnostics.TIMES
    },
    "a shown plan's trial without its times": (
        lambda v: [series.pop() for series in record_of(v, "old", "group_sum_10k")["timings"]["plain"].values()],
        "it has 1 of timings.plain.plan_s, 1 of",
    ),
    "a file that claims fewer trials": (lambda v: v.update(trials=1), "not one for each of the 1 trials"),
    **{
        f"no {name}": (
            lambda v, name=name: timings(v)[name].__setitem__(0, None),
            rf"timings.plain.{name}\[0\] is None",
        )
        for name in ("plan_s", "execute_s", "wall_s", "cpu_s")
    },
    "a first output in some trials": (
        lambda v: timings(v)["first_output_s"].__setitem__(0, None),
        "only some of its trials have a first output",
    ),
    "a stream without a first output": (
        lambda v: [timings(v, kind).update(first_output_s=[None, None]) for kind in diagnostics.KINDS],
        "no first output, and its stream returned rows",
    ),
    "a scalar with a first output": (
        lambda v: [timings(v, kind, "session_count_10k").update(first_output_s=[1e-9, 1e-9]) for kind in diagnostics.KINDS],
        "nothing it ran is a stream",
    ),
    "a first output after the end": (
        lambda v: timings(v)["first_output_s"].__setitem__(0, 1e6),
        "plain trial 0 has a first output after its end",
    ),
    "times of different trials": (
        lambda v: timings(v)["execute_s"].__setitem__(1, 1e6),
        "the parts of plain trial 1 do not add up",
    ),
    "more results than trials": (
        lambda v: record_of(v, "new", "group_sum_10k")["results"].update(plain=[d * 64 for d in "abc"]),
        "its 2 plain trials have 3 different results",
    ),
    "a result twice": (
        lambda v: record_of(v, "new", "group_sum_10k")["results"].update(captured=["a" * 64] * 2),
        "results.captured repeats a value",
    ),
    "a ratio without its total": (
        lambda v: grouped_metric(v, "reduction_factor")["by_partition"]["0"].__setitem__(1, None),
        r"records\[\d+\].executions\[0\].nodes\[\d+\].metrics.reduction_factor.by_partition.0\[1\] is None",
    ),
    "a ratio without its combined total": (
        lambda v: grouped_metric(v, "reduction_factor")["combined"].__setitem__(1, None),
        r"metrics.reduction_factor.combined\[1\] is None",
    ),
    "a pruning count without what was kept": (
        lambda v: scan(v)["metrics"]["row_groups_pruned_statistics"]["by_partition"]["0"].__setitem__(1, None),
        r"metrics.row_groups_pruned_statistics.by_partition.0\[1\] is None",
    ),
    "a count with a second number": (
        lambda v: scan(v)["metrics"]["output_rows"]["by_partition"]["0"].__setitem__(1, 7),
        r"metrics.output_rows.by_partition.0\[1\] is 7, not null",
    ),
    "a kind there is not": (lambda v: scan(v)["metrics"]["output_rows"].update(kind="sum"), "metrics.output_rows.kind is 'sum'"),
    "another schema": (lambda v: v.update(schema="ltseq-crossver-diagnostics/0"), "have the schema"),
    "an unknown field": (lambda v: v.update(more=1), "more is not a field"),
    "a plan under its old fingerprint": (
        lambda v: record_of(v, "new", "group_sum_10k")["executions"][0]["nodes"][0].update(fetch=5),
        "fingerprint of execution 0",
    ),
    "a reader under its old fingerprint": (
        lambda v: record_of(v, "new", "session_count_10k")["routes"][0].update(outcome="declined"),
        "fingerprint does not follow",
    ),
    "a reduction nobody measured": (
        lambda v: record_of(v, "new", "group_sum_10k")["aggregations"][0].update(reduction=0.125),
        "aggregations does not follow",
    ),
    "a shown plan that was edited": (
        lambda v: record_of(v, "old", "group_sum_10k").update(physical_plan="SortExec"),
        "text_fingerprint is not its plan's",
    ),
    "rows in that no input returned": (
        lambda v: scan_parent(v).update(rows_in=1),
        "rows_in of node .* in execution 0 does not follow",
    ),
    "rows in of an operator that counts none": (
        lambda v: scan(v).update(rows_in=0),
        "rows_in of node .* in execution 0 does not follow",
    ),
    "active partitions nobody counted": (
        lambda v: scan(v).update(active_partitions=2),
        "active_partitions of node .* in execution 0 does not follow",
    ),
    "active partitions left out": (
        lambda v: scan(v).update(active_partitions=None),
        "active_partitions of node .* in execution 0 does not follow",
    ),
    "a total that is not its partitions'": (
        lambda v: scan(v)["metrics"]["output_rows"].update(combined=[1, None]),
        "metrics.output_rows.combined of node .* in execution 0 does not follow",
    ),
    "a count that is no number": (
        lambda v: scan(v)["metrics"]["output_rows"]["by_partition"].update({"0": [None, None]}),
        r"output_rows.by_partition.0\[0\] is None",
    ),
    "a reason that does not apply": (
        lambda v: record_of(v, "new", "group_sum_10k")["missing"].update(metrics="none were taken"),
        "missing does not follow",
    ),
    "an overhead nobody measured": (
        lambda v: record_of(v, "new", "group_sum_10k").update(captured_over_plain=1.0),
        "captured_over_plain does not follow from its timings",
    ),
    "captured trials without their results": (
        lambda v: record_of(v, "new", "group_sum_10k")["results"].update(captured=None),
        "captured trials do not fit",
    ),
    "a skew over the partitions that are left": (
        skew_without_a_partition,
        "aggregations does not follow from its plans",
    ),
    "a record twice": (lambda v: v["records"].append(v["records"][0]), "is there twice"),
}


@pytest.mark.parametrize("change", EDITS)
def test_diagnostics_that_are_not_whole_are_refused(saved, change):
    edit, reason = EDITS[change]
    value = copy.deepcopy(saved)
    assert reread(value)["records"]
    edit(value)
    with pytest.raises(record.IncompatibleRun, match=reason):
        reread(value)


def test_a_partition_count_nobody_reported_costs_no_memory(saved):
    """A few bytes of a file can claim any number of partitions, and it is read as far as its aggregates."""
    value = copy.deepcopy(saved)
    execution = record_of(value, "new", "group_sum_10k")["executions"][0]

    def peak():
        tracemalloc.start()
        try:
            stages = plans.aggregations(execution)
            return stages, tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    whole, before = peak()
    assert all(stage["rows_in_skew"] and stage["rows_out_skew"] for stage in whole)
    for node in execution["nodes"]:
        if node["name"] == "AggregateExec":
            node["partitions"] = 100_000  # Not the most a file can claim, which would take the machine with it.
    stages, after = peak()
    assert [(stage["rows_in_skew"], stage["rows_out_skew"]) for stage in stages] == [(None, None)] * len(whole)
    assert after < before + 100_000  # Less than a byte for each.
    with pytest.raises(record.IncompatibleRun, match="the fingerprint of execution 0 is not its plan's"):
        reread(value)


@pytest.mark.parametrize("worthless", [None, -1, "x", [], {}, [None, None], True, 0.5], ids=repr)
def test_no_value_in_a_saved_file_escapes_as_another_error(saved, worthless):
    """Whatever a value is replaced by, the file is read or refused, and the command never ends in a traceback."""
    value = copy.deepcopy(saved)
    some = (("new", "group_sum_10k"), ("new", "session_count_10k"), ("old", "group_sum_10k"))
    value["records"] = [record_of(value, *which) for which in some]

    def places(part):
        for key in list(part) if isinstance(part, dict) else range(len(part)):
            yield part, key
            if isinstance(part[key], dict | list):
                yield from places(part[key])

    refused = 0
    for part, key in places(value):
        kept, part[key] = part[key], worthless
        try:
            reread(value)
        except record.IncompatibleRun:
            refused += 1
        part[key] = kept
    assert refused > 100
    assert reread(value)["records"]


def test_a_malformed_metric_stops_the_command_with_its_place(saved, tmp_path, capsys):
    value = copy.deepcopy(saved)
    grouped_metric(value, "reduction_factor")["by_partition"]["0"][1] = None
    (tmp_path / "diagnostics.json").write_text(json.dumps(value))
    assert cli.main(["plans", str(tmp_path / "diagnostics.json"), "--base", "old", "--candidate", "new"]) == 2
    assert "metrics.reduction_factor.by_partition.0[1] is None" in capsys.readouterr().err


@pytest.mark.parametrize("sealed", [False, True])
def test_a_plan_without_its_source_stops_the_command_with_its_place(saved, tmp_path, capsys, sealed):
    value = copy.deepcopy(saved)
    without_an_input(value, "RepartitionExec", sealed=sealed)
    (tmp_path / "diagnostics.json").write_text(json.dumps(value))
    assert cli.main(["plans", str(tmp_path / "diagnostics.json"), "--base", "old", "--candidate", "new"]) == 2
    assert "new, equivalent, group_sum_10k: execution 0 is not whole: node" in capsys.readouterr().err


def resealed(r):
    """Make everything a captured record derives from its plans fit them again, whatever they are now."""
    for e in r["executions"]:
        for index, node in enumerate(e["nodes"]):
            node["rows_in"] = plans.rows_in(e["nodes"], index)
        e["fingerprint"] = plans.plan_fingerprint(e["nodes"])
    r.update(json.loads(json.dumps(diagnostics._derived(r["executions"], r["routes"]))))
    r["trial_fingerprints"] = [r["fingerprint"]] * len(r["trial_fingerprints"])


def with_a_second_held_plan(nodes, tail):
    held = [copy.deepcopy(nodes[i]) for i in sorted(subtree(nodes, tail + 1))]
    shift = len(nodes) - (tail + 1)
    return [*nodes, *({**n, "parent": tail if n["parent"] == tail else n["parent"] + shift} for n in held)]


def edited(nodes, index, **fields):
    return [{**n, **fields} if i == index else n for i, n in enumerate(nodes)]


# What is done to a plan with a tail, given where the tail is, and what refuses it.
HELD_EDITS = {
    "missing": (lambda nodes, tail: without(nodes, subtree(nodes, tail + 1)), r"\(TailExec\) holds 0 plans, not 1"),
    "extra": (with_a_second_held_plan, r"\(TailExec\) holds 2 plans, not 1"),
    "under the operator above the tail": (
        lambda nodes, tail: edited(nodes, tail + 1, parent=nodes[tail]["parent"]),
        r"\((CooperativeExec|RepartitionExec)\) holds 1 plans, not 0",
    ),
    "taken for an input": (
        lambda nodes, tail: edited(edited(nodes, tail + 1, held=False), tail, maintains_order=[True]),
        r"\(TailExec\) has 1 inputs, not 0",
    ),
    "an input taken for one": (
        lambda nodes, tail: edited(edited(nodes, tail + 2, held=True), tail + 1, maintains_order=[]),
        r"holds 1 plans, not 0",
    ),
    "the root": (lambda nodes, tail: edited(nodes, 0, held=True), r"node 0 \(\w+\) is held"),
    "cut below its first operator": (
        lambda nodes, tail: edited(without(nodes, subtree(nodes, tail + 2)), tail + 1, maintains_order=[]),
        "its physical_plan does not show the operators of its nodes",
    ),
    "with its operators in another order": (
        lambda nodes, tail: edited(edited(nodes, tail + 1, name=nodes[tail + 2]["name"]), tail + 2, name=nodes[tail + 1]["name"]),
        "its physical_plan does not show the operators of its nodes",
    ),
}


@pytest.mark.parametrize("which", ["only", "outer", "inner"])
@pytest.mark.parametrize("change", HELD_EDITS)
def test_a_tail_without_the_plan_it_held_is_refused_whatever_the_file_says_of_itself(saved, path, tmp_path, capsys, change, which):
    edit, reason = HELD_EDITS[change]
    value = copy.deepcopy(saved)
    r = record_of(value, "new", "sort_tail_10k")
    if which != "only":
        r["executions"] = [executed(path, tail_of_a_tail)]
        resealed(r)
    assert reread(value)["records"]
    execution = r["executions"][0]
    tails = [i for i, n in enumerate(execution["nodes"]) if n["name"] == "TailExec"]
    assert len(tails) == (1 if which == "only" else 2)
    execution["nodes"] = edit(execution["nodes"], tails[-1 if which == "inner" else 0])
    resealed(r)
    (tmp_path / "diagnostics.json").write_text(json.dumps(value))
    assert cli.main(["plans", str(tmp_path / "diagnostics.json"), "--base", "old", "--candidate", "new"]) == 2
    with pytest.raises(record.IncompatibleRun, match=reason) as refused:
        reread(value)
    assert "new, equivalent, sort_tail_10k: execution 0 is not whole: " in str(refused.value)
    assert "sort_tail_10k: execution 0 is not whole" in capsys.readouterr().err


def test_a_literal_that_cuts_the_text_excuses_the_text_and_no_edge(path):
    whole = executed(path, SHAPES["literal_that_cuts_the_text"])
    assert any("SortExec: b <- c" in n["display"] for n in whole["nodes"])
    assert list(plans.misshapen(whole)) == []
    assert list(plans.misshapen({**whole, "physical_plan": "no plan"})) == []
    tail = next(i for i, n in enumerate(whole["nodes"]) if n["name"] == "TailExec")
    cut = {**whole, "nodes": without(whole["nodes"], subtree(whole["nodes"], tail + 1))}
    assert any("holds 0 plans" in why for why in plans.misshapen(cut))


def test_a_record_of_the_other_build_is_not_compared_under_this_ones_name(saved, tmp_path, capsys):
    value = copy.deepcopy(saved)
    mine, other = (record_of(value, label, "group_sum_10k") for label in ("new", "old"))
    mine.update({name: other[name] for name in ("wheel_sha256", "commit")})
    (tmp_path / "diagnostics.json").write_text(json.dumps(value))
    assert cli.main(["plans", str(tmp_path / "diagnostics.json"), "--base", "old", "--candidate", "new"]) == 2
    assert "its wheel_sha256 is" in capsys.readouterr().err


def test_a_run_is_no_diagnostics_and_the_other_way_round(saved, tmp_path):
    with pytest.raises(record.IncompatibleRun, match="have the schema"):
        reread({"schema": record.RUN_SCHEMA})
    with pytest.raises(record.IncompatibleRun, match="has the schema"):
        record.Run(json.dumps(saved).encode())


# --- Plan diffs ---------------------------------------------------------------


def as_new(saved, change=lambda r: None):
    """Diagnostics whose ``old`` is a copy of ``new``, changed and then made whole again."""
    value = copy.deepcopy(saved)
    kept = [r for r in value["records"] if r["subject"] == "new"]
    old = [{**copy.deepcopy(r), "subject": "old", "wheel_sha256": "a" * 64} for r in kept]
    for r in old:
        change(r)
        for e in r["executions"]:
            e["fingerprint"] = plans.plan_fingerprint(e["nodes"])
            for index, node in enumerate(e["nodes"]):
                node["rows_in"] = plans.rows_in(e["nodes"], index)
        r.update(json.loads(json.dumps(diagnostics._derived(r["executions"], r["routes"]))))
        r["trial_fingerprints"] = [r["fingerprint"]] * 2
    value["records"] = [*old, *kept]
    return reread(value)


def rows_of(found):
    diff = diagnostics.compare_plans(found, "old", found, "new")
    assert diff["advisory"] is True
    assert diagnostics.render(diff).count("\n| equivalent |") == len(SMALL)
    return {(r["lane"], r["workload"]): r for r in diff["rows"]}


def test_equal_plans_are_the_same(saved):
    assert {(r["status"], r["basis"]) for r in rows_of(as_new(saved)).values()} == {("same_plan", "execution")}


def test_an_altered_fetch_is_a_changed_plan_that_names_the_field(saved):
    def change(r):
        if r["workload"] == "sort_tail_10k":
            r["executions"][0]["nodes"][0]["fetch"] = 5

    rows = rows_of(as_new(saved, change))
    row = rows["equivalent", "sort_tail_10k"]
    assert row["status"] == "plan_changed"
    (field,) = row["changes"]["fields"]
    assert (field["field"], field["base"], field["candidate"]) == ("fetch", 5, None)
    assert rows["equivalent", "group_sum_10k"]["status"] == "same_plan"


def test_an_added_sort_is_a_changed_plan_that_names_the_operator(saved):
    def change(r):
        for e in r["executions"]:
            if e["site"] == "arrow_stream" and r["workload"] == "group_sum_10k":
                source = e["nodes"][-1]
                e["nodes"][-1:] = [
                    {**source, "name": "SortExec", "maintains_order": [False]},
                    {**source, "parent": len(e["nodes"]) - 1},
                ]
                *above, last = e["physical_plan"].splitlines()
                indent = " " * (len(last) - len(last.lstrip()))
                e["physical_plan"] = "\n".join([*above, f"{indent}SortExec: expr=[v@0 ASC]", f"  {last}"])

    row = rows_of(as_new(saved, change))["equivalent", "group_sum_10k"]
    assert row["status"] == "plan_changed"
    assert row["changes"]["operators"] == {"added": {}, "removed": {"SortExec": 1}}
    assert row["changes"]["fields"] is None  # The trees have another shape.
    assert any(line.startswith("-") and "SortExec" in line for line in row["changes"]["text"])


def test_a_reader_that_stopped_answering_is_a_changed_route(saved):
    def change(r):
        for route in r["routes"]:
            route["outcome"] = "declined"

    row = rows_of(as_new(saved, change))["equivalent", "session_count_10k"]
    assert row["status"] == "route_changed"
    assert row["changes"]["routes"]["base"][0][1] == "declined"
    assert "parquet_group_count declined to parquet_group_count ran" in diagnostics._in_short(row)


def test_a_build_that_only_shows_plans_is_compared_by_their_text(saved):
    rows = rows_of(reread(saved))
    streams = rows["equivalent", "group_sum_10k"]
    assert (streams["status"], streams["basis"]) == ("same_plan", "text")
    assert "cannot say what it executed" in streams["reasons"][-1]
    scalar = rows["equivalent", "session_count_10k"]
    assert (scalar["status"], scalar["changes"]) == ("unavailable", None)
    assert scalar["reasons"] == [
        "base: a scalar plans and runs inside its call, and the build has no execution capture"
    ]


def shown_by_old(saved, text):
    """Diagnostics whose ``old``, which only shows plans, shows this one for ``sort_tail_10k``."""
    value = copy.deepcopy(saved)
    record_of(value, "old", "sort_tail_10k").update(physical_plan=text, text_fingerprint=plans.text_fingerprint(text))
    return rows_of(reread(value))["equivalent", "sort_tail_10k"]


def test_a_sort_inside_a_tail_is_not_an_added_one(saved):
    """What ``v0.1.0`` plans, against ``TailExec``: both sort once, and only the older one asks for every row by fetch."""
    row = shown_by_old(
        saved,
        """\
ProjectionExec: expr=[id@0 as id, value@1 as value]
  StableOrderExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST]
    GlobalLimitExec: skip=9995, fetch=5
      SortPreservingMergeExec: [value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], fetch=10000
        SortExec: TopK(fetch=10000), expr=[value@1 ASC NULLS LAST, id@0 ASC NULLS LAST, __package_position_0@2 ASC NULLS LAST], preserve_partitioning=[true]
          StreamingTableExec: partition_sizes=2, projection=[id, value, __package_position_0]""",
    )
    assert (row["status"], row["basis"]) == ("plan_changed", "text")
    changed = row["changes"]["operators"]
    assert changed["removed"] == {"GlobalLimitExec": 1}
    assert changed["added"]["TailExec"] == 1
    assert not changed["added"].keys() & {"SortExec", "SortPreservingMergeExec", "StreamingTableExec"}
    assert any("TopK(fetch=10000)" in line for line in row["changes"]["text"])


def test_a_text_that_cannot_be_counted_is_still_compared(saved):
    row = shown_by_old(saved, "TailExec: n=5, input=[FilterExec: s@1 = a <- b <- DataSourceExec: partitions=1]")
    assert (row["status"], row["changes"]["operators"]) == ("plan_changed", None)
    assert diagnostics._in_short(row) == "operators not counted, see the text"
    assert row["changes"]["text"]


def test_trials_that_ran_two_plans_are_unstable(saved):
    value = json.loads(as_new(saved).data)
    record_of(value, "old", "group_sum_10k")["trial_fingerprints"][0] = "0" * 64
    row = rows_of(reread(value))["equivalent", "group_sum_10k"]
    assert (row["status"], row["changes"]) == ("unstable", None)


def test_plans_for_other_questions_are_not_compared(saved):
    def change(r):
        if r["workload"] == "group_sum_10k":
            r["dataset_sha256"] = "0" * 64
        elif r["workload"] == "sort_tail_10k":
            r["engine"]["target_partitions"] = 3

    rows = rows_of(as_new(saved, change))
    assert rows["equivalent", "group_sum_10k"]["reasons"] == ["dataset_sha256 differs"]
    assert rows["equivalent", "sort_tail_10k"]["status"] == "not_comparable"
    assert rows["equivalent", "sort_tail_10k"]["reasons"] == ["pinned target_partitions differs: 3 against 2"]
    # In the defaults lane a build's layout is part of the answer.
    assert rows["defaults", "sort_tail_10k"]["status"] == "same_plan"


@pytest.mark.parametrize("name", record.LAYOUT)
def test_builds_with_other_defaults_are_compared_at_the_same_pin(saved, name):
    def change(r):
        r["engine"][f"default_{name}"] = 12345
        if r["lane"] == "defaults":
            r["engine"][name] = 12345

    rows = rows_of(as_new(saved, change))
    ours = record_of(saved, "new", "group_sum_10k")["engine"][f"default_{name}"]
    for lane in record.LANES:
        row = rows[lane, "group_sum_10k"]
        assert (row["status"], row["reasons"]) == ("same_plan", [f"default {name} differs: 12345 against {ours}"])


@pytest.mark.parametrize("name", record.LAYOUT)
def test_builds_at_another_pin_are_not_compared_though_their_defaults_agree(saved, name):
    rows = rows_of(as_new(saved, lambda r: r["engine"].update({name: 3}) if r["lane"] == "equivalent" else None))
    ours = record_of(saved, "new", "group_sum_10k")["engine"][name]
    row = rows["equivalent", "group_sum_10k"]
    assert (row["status"], row["reasons"]) == ("not_comparable", [f"pinned {name} differs: 3 against {ours}"])


def test_a_layout_nobody_recorded_is_no_equal_pin(saved):
    value = json.loads(as_new(saved).data)
    for label in ("old", "new"):
        record_of(value, label, "group_sum_10k")["engine"] = None
    row = rows_of(reread(value))["equivalent", "group_sum_10k"]
    assert row["status"] == "not_comparable"
    assert row["reasons"] == [f"pinned {name} is not recorded for both" for name in sorted(record.LAYOUT)]


def test_the_plan_diff_says_nothing_about_speed(saved):
    diff = diagnostics.compare_plans(reread(saved), "old", reread(saved), "new")
    assert not any(word in json.dumps(diff) for word in ("wall_s", "timings", "over_plain", "elapsed"))


# --- The committed diagnostics ------------------------------------------------

COMMITTED = sorted((BENCHMARKS / "crossver" / "results").glob("*/diagnostics.json"))


@pytest.mark.parametrize("path", COMMITTED, ids=lambda p: p.parent.name)
def test_the_committed_diagnostics_are_whole_and_explain_the_run_beside_them(path):
    found, run = diagnostics.read(path), record.Run((path.parent / "run.json").read_bytes())
    assert (found["run_sha256"], found["suite_sha256"]) == (run.sha256, run["suite"]["sha256"])
    for r in found["records"]:
        assert r["wheel_sha256"] == run.subject(r["subject"])["wheel_sha256"]
        assert r["dataset_sha256"] == run["suite"]["datasets"][r["dataset"]]["sha256"]


@pytest.mark.parametrize("path", COMMITTED, ids=lambda p: p.parent.name)
def test_the_committed_plan_diffs_are_what_their_diagnostics_give(path):
    found = diagnostics.read(path)
    saved_diffs = sorted(path.parent.glob("plans-*.json"))
    assert saved_diffs
    for diff_path in saved_diffs:
        diff = json.loads(diff_path.read_text())
        assert diagnostics.compare_plans(found, diff["base"]["label"], found, diff["candidate"]["label"]) == diff
        assert diff_path.with_suffix(".md").read_text() == diagnostics.render(diff)


# --- The command line ---------------------------------------------------------


@pytest.fixture
def commanded(bench, monkeypatch):
    monkeypatch.setattr(subjects, "resolve_all", lambda *args: [dict(s) for s in bench.subjects])
    run = bench.run(SMALL[:1])
    output.write_new({bench.tmp_path / "run.json": run.data})
    return ["--store", str(bench.tmp_path / "store"), "--repo", str(bench.tmp_path)], bench.tmp_path


def test_the_commands_write_diagnostics_and_a_diff_that_can_be_made_again(commanded, capsys):
    options, directory = commanded
    assert cli.main([*options, "diagnose", str(directory / "run.json"), "--out", str(directory)]) == 0
    assert "# Plans of `old` against `new`" in capsys.readouterr().out
    found = str(directory / "diagnostics.json")
    again = ["plans", found, "--base", "old", "--candidate", "new", "--out", str(directory / "again")]
    assert cli.main(again) == 0
    for suffix in (".json", ".md"):
        assert (directory / f"again{suffix}").read_bytes() == (directory / f"plans-new{suffix}").read_bytes()
    # A changed plan is advice: what it says never reaches the exit status.
    assert cli.main([*again[:-1], str(directory / "again")]) == 2  # The name is taken.
    assert cli.main(["plans", found, "--base", "nobody", "--candidate", "new"]) == 2
    kept = list((directory / "store" / "diagnostics").iterdir())
    assert [p.read_bytes() for p in kept] == [Path(found).read_bytes()]


def test_an_existing_file_stops_the_command_before_any_process(commanded, bench):
    options, directory = commanded
    bench.scripts.clear()
    (directory / "plans-new.md").write_text("mine")
    assert cli.main([*options, "diagnose", str(directory / "run.json"), "--out", str(directory)]) == 2
    assert bench.scripts == []
    assert not (directory / "diagnostics.json").exists()


def test_an_unpairable_run_exits_2_and_names_why(commanded, capsys, monkeypatch):
    options, directory = commanded
    machine = host.describe(None)
    monkeypatch.setattr(host, "describe", lambda cpus: {**machine, "memory_bytes": 1})
    assert cli.main([*options, "diagnose", str(directory / "run.json"), "--out", str(directory)]) == 2
    assert "host.memory_bytes changed since" in capsys.readouterr().err


def test_the_export_names_the_command_that_has_what_it_lacks():
    assert all("cli.py diagnose" in compare.MISSING[name] for name in ("operator_metrics", "kernel", "bytes_read"))
