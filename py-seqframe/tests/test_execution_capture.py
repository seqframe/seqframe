"""``seqframe._testing.capture_execution``: what a query really ran (#671).

``_explain_pipeline()`` says what would be planned. These check that a capture
says what was executed: the plan with its counts, and the direct reader that
answered or stepped aside.
"""

import re
from pathlib import Path
from threading import Thread

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from seqframe import SeqFrame
from seqframe._testing import capture_execution, pinned_engine

ROWS = 1000
REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def path(tmp_path):
    table = pa.table(
        {
            "k": [i // 10 for i in range(ROWS)],
            "s": ["abcde"[i // 10 % 5] for i in range(ROWS)],
            "v": [i * 37 % 101 for i in range(ROWS)],
        }
    )
    pq.write_table(table, tmp_path / "t.parquet", row_group_size=100)
    return str(tmp_path / "t.parquet")


def seen_by(run):
    with capture_execution() as seen:
        assert seen == {}
        run()
    return seen


def total(node, name):
    """A count over all partitions, or ``None`` if the operator does not have it."""
    values = [m["value"] for m in node["metrics"] or () if m["name"] == name]
    return sum(values) if values else None


def named(execution, name):
    return [node for node in execution["nodes"] if node["name"] == name]


def test_a_stream_is_captured_as_the_plan_explain_shows_with_its_counts(path):
    with pinned_engine(target_partitions=3, batch_size=64):
        t = SeqFrame.read_parquet(path).agg(by=lambda r: r.k, total=lambda g: g.v.sum())
    seen = seen_by(lambda: pa.table(t))
    (execution,) = seen["executions"]
    assert (execution["site"], execution["target_partitions"], execution["batch_size"]) == ("arrow_stream", 3, 64)
    # Only options that differ from DataFusion's defaults are listed. Its default
    # for the partitions is the CPU count, which can be 3; no host's batch size is 64.
    assert execution["options"]["datafusion.execution.batch_size"] == "64"
    assert execution["physical_plan"] == t._explain_pipeline()["physical_plan"]
    stages = named(execution, "AggregateExec")
    assert [s["details"]["mode"] for s in stages] == ["FinalPartitioned", "Partial"]
    assert all("group_clustering_mode" in s["details"] for s in stages)
    assert total(stages[0], "output_rows") == ROWS // 10
    assert total(named(execution, "DataSourceExec")[0], "output_rows") == ROWS
    assert seen["routes"] == []
    assert seen["engine"].startswith("datafusion ")


def test_a_sorts_own_input_is_captured_too(path):
    """It is planned while the outer plan runs, on another thread, and the outer plan does not show it."""
    with pinned_engine(target_partitions=4):
        t = SeqFrame.read_parquet(path).sort("v").head(5)
    seen = seen_by(lambda: pa.table(t))
    by_site = {e["site"]: e for e in seen["executions"]}
    assert set(by_site) == {"arrow_stream", "sort_input"}
    assert by_site["sort_input"]["target_partitions"] == 1
    assert total(by_site["sort_input"]["nodes"][0], "output_rows") == ROWS
    (sort,) = named(by_site["arrow_stream"], "SortExec(TopK)")
    assert sort["fetch"] == 5
    assert (sort["output_ordering"][0]["descending"], sort["output_ordering"][0]["nulls_first"]) == (False, False)


def test_a_tails_input_and_the_sorts_under_it_are_captured(path):
    t = SeqFrame.read_parquet(path).sort("v").tail(5)
    seen = seen_by(lambda: pa.table(t))
    assert {e["site"] for e in seen["executions"]} == {"arrow_stream", "sort_input"}
    nodes = next(e for e in seen["executions"] if e["site"] == "arrow_stream")["nodes"]
    tail = next(i for i, n in enumerate(nodes) if n["name"] == "TailExec")
    held = [n for n in nodes if n["parent"] == tail]
    assert [n["held"] for n in held] == [True]
    assert total(held[0], "output_rows") == ROWS


def test_a_join_says_which_side_it_builds(path):
    t = SeqFrame.read_parquet(path)
    joined = t.join(t.filter(lambda r: r.v > 50), on=lambda a, b: a.k == b.k, how="inner")
    (execution,) = seen_by(lambda: pa.table(joined))["executions"]
    (join,) = named(execution, "HashJoinExec")
    assert (join["details"]["build_side"], join["details"]["join_type"]) == ("left", "Inner")
    assert len(join["required_distribution"]) == len(join["maintains_order"]) == 2


def test_a_stream_read_after_its_capture_ended_adds_nothing(path):
    t = SeqFrame.read_parquet(path).sort("v")
    with capture_execution() as seen:
        reader = pa.RecordBatchReader.from_stream(t)
    before = [e["site"] for e in seen["executions"]]
    assert before[0] == "arrow_stream"
    assert reader.read_all().num_rows == ROWS  # The sort may plan and run its input only now.
    assert [e["site"] for e in seen["executions"]] == before


def test_what_an_operator_does_not_report_is_not_zero(path):
    t = SeqFrame.read_parquet(path).sort("v").tail(5)
    seen = seen_by(lambda: pa.table(t))
    nodes = next(e for e in seen["executions"] if e["site"] == "arrow_stream")["nodes"]
    assert next(n for n in nodes if n["name"] == "TailExec")["metrics"] is None
    sort = next(n for n in nodes if n["name"] == "SortExec")
    assert total(sort, "spill_count") == 0
    assert total(sort, "skipped_aggregation_rows") is None


def count_groups(t):
    return lambda: t.group_ordered(lambda r: r.k != r.k.shift(1)).first().count()


def test_a_direct_reader_that_answers_executes_no_plan(path):
    with pinned_engine(target_partitions=2):
        t = SeqFrame.read_parquet(path).assume_sorted("k")
    seen = seen_by(count_groups(t))
    assert seen["executions"] == []
    (route,) = seen["routes"]
    assert (route["route"], route["outcome"], route["reason"]) == ("parquet_group_count", "ran", None)
    assert route["tasks"] == 2  # The pinned partitions, not the pool's threads.
    assert 1 <= route["threads"] <= min(route["tasks"], route["pool"])


def test_a_direct_reader_that_was_chosen_and_declined_is_told_from_one_that_ran(path):
    """The call is one the reader is chosen for, but not on a partition column of strings."""
    t = SeqFrame.read_parquet(path).assume_sorted("k")
    steps = (lambda r: r.v > 5, lambda r: r.v > 6)
    counts = {}
    for column in ("k", "s"):
        seen = seen_by(lambda: counts.update({column: t.search_pattern_count(*steps, partition_by=column)}))
        (route,) = seen["routes"]
        sites = [e["site"] for e in seen["executions"]]
        assert (route["outcome"], sites) == {"k": ("ran", []), "s": ("declined", ["pattern_input"])}[column]
    # The two columns have the same runs, so the plan's answer is the reader's.
    assert counts["k"] == counts["s"] > 0


@pytest.mark.parametrize(
    "open_table, predicate, reason",
    [
        (lambda p: SeqFrame.from_arrow(pq.read_table(p)).assume_sorted("k"), lambda r: r.k != r.k.shift(1), "not one local"),
        (lambda p: SeqFrame.read_parquet(p).assume_sorted("k"), lambda r: r.v > 50, "no fused form"),
    ],
    ids=["not a file", "another predicate"],
)
def test_a_direct_reader_that_was_not_chosen_says_why(path, open_table, predicate, reason):
    t = open_table(path)
    seen = seen_by(lambda: t.group_ordered(predicate).first().count())
    (route,) = seen["routes"]
    assert route["outcome"] == "not_eligible"
    assert reason in route["reason"]
    assert (route["tasks"], route["threads"]) == (None, None)
    assert [e["site"] for e in seen["executions"]] == ["group_count"]


def test_a_direct_reader_that_fails_says_so(path):
    t = SeqFrame.read_parquet(path).assume_sorted("k")
    Path(path).unlink()
    with capture_execution() as seen, pytest.raises(ValueError, match="I/O error"):
        count_groups(t)()
    assert [r["outcome"] for r in seen["routes"]] == ["failed"]


def two(path):
    return SeqFrame.read_parquet(path), SeqFrame.read_parquet(path)


TERMINALS = {
    "to_arrow": lambda t, out: t.to_arrow(),
    "arrow_stream": lambda t, out: pa.table(t),
    "count": lambda t, out: t.count(),
    "materialize": lambda t, out: t.collect(),
    "show": lambda t, out: t.show(3),
    "write_csv": lambda t, out: t.write_csv(str(out / "o.csv")),
    "write_parquet": lambda t, out: t.write_parquet(str(out / "o.parquet")),
    "position_snapshot": lambda t, out: t.rvs(),
    "is_subset": lambda t, out: t.is_subset(t),
    "search_pattern": lambda t, out: t.assume_sorted("k").search_pattern(lambda r: r.v > 5, lambda r: r.v > 6),
    "pivot_values": lambda t, out: t.pivot(index="k", columns="s", values="v"),
    "assume_sorted": lambda t, out: t.filter(lambda r: r.v > 5).assume_sorted("k"),
    "mutation": lambda t, out: t.delete(0),
    "asof_left": lambda t, out: t.assume_sorted("k").asof_join(t.assume_sorted("k"), on=lambda a, b: a.k >= b.k),
}


@pytest.mark.parametrize("site", TERMINALS)
def test_every_execution_is_seen(path, tmp_path, site, capsys):
    t = SeqFrame.read_parquet(path)
    seen = seen_by(lambda: TERMINALS[site](t, tmp_path))
    assert site in [e["site"] for e in seen["executions"]]


def test_no_execution_goes_past_the_capture():
    """One that calls DataFusion's own would be missing from a capture without a word."""
    direct = re.compile(r"\.(?:collect|count|collect_partitioned|execute_stream)\(\)\s*(?:\)|\.await)")
    engine = re.compile(r"block_on\(|\.await")
    found = []
    for source in sorted((REPO_ROOT / "src").rglob("*.rs")):
        code = source.read_text().split("#[cfg(test)]")[0]
        code = re.sub(r"//.*", "", code)
        for call in direct.finditer(code):
            around = code[max(0, call.start() - 80) : call.end()]
            if engine.search(around) and "capture::" not in around:
                found.append(f"{source.name}: {' '.join(around.split())[-90:]}")
    assert found == []


def test_a_capture_ends_with_its_block(path):
    t = SeqFrame.read_parquet(path)
    with pytest.raises(KeyError), capture_execution() as seen:
        t.count()
        raise KeyError
    assert [e["site"] for e in seen["executions"]] == ["count"]
    t.count()
    assert len(seen["executions"]) == 1
    with capture_execution(), pytest.raises(RuntimeError, match="already captures"), capture_execution():
        pass
    assert len(seen_by(t.count)["executions"]) == 1


def test_a_capture_sees_its_own_thread_only(path):
    t = SeqFrame.read_parquet(path)

    def elsewhere():
        thread = Thread(target=t.count)
        thread.start()
        thread.join()

    assert seen_by(elsewhere)["executions"] == []
