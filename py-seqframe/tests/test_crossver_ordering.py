"""The ordering suite of the cross-version benchmarks (#669).

A run over the real data takes hours, so what CI holds is that every query of
the suite still gives its independent answer, on rows made up here, that the
suite's claims about its inputs are checked and not believed, and that the
committed plan matrices are what the committed runs give.
"""

import dataclasses
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import seqframe

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

from crossver import baselines, content, diagnostics, order_matrix, reference, runner, worker
from crossver.suites import ordering

SUITE = ordering.SUITE
ROWS = 4000


def stamps(values):
    return pa.array(np.datetime64("2023-01-01T00:00:00", "us").astype(np.int64) + values * 10**6, pa.timestamp("us"))


def shuffled(table):
    return table.take(np.random.default_rng(1).permutation(len(table)))


def trips(zone_type):
    """In the order of the 2023 file, with rows that tie on the three trip keys and fares that jump."""
    rng = np.random.default_rng(669)
    table = pa.table(
        {
            "PULocationID": pa.array(np.repeat([1, 4, 7, 9], [700, 5, 2295, 1000]), zone_type),
            "tpep_pickup_datetime": stamps(rng.integers(0, 300, ROWS)),
            "tpep_dropoff_datetime": stamps(rng.integers(300, 303, ROWS)),
            "DOLocationID": pa.array(rng.integers(1, 5, ROWS), zone_type),
            "VendorID": rng.integers(1, 3, ROWS),
            "payment_type": rng.integers(1, 4, ROWS),
            "total_amount": rng.integers(-500, 100_000, ROWS) / 100,
            "trip_distance": rng.integers(0, 200, ROWS) / 10,
        }
    )
    return table.sort_by([(key, "ascending") for key in ordering.MANIFEST])


def events():
    rng = np.random.default_rng(670)
    # The catalog writes names as digests of the real ones.
    names = [f"owner_{owner:012x}/repo_{repo:012x}" for owner, repo in rng.integers(0, 2**48, (ROWS, 2))]
    table = pa.table(
        {
            "id": rng.permutation(ROWS),
            "event_type": ["PushEvent", "ForkEvent"] * (ROWS // 2),
            "actor_id": rng.integers(0, 700, ROWS),
            "actor_login": [f"user-{i % 70}" for i in range(ROWS)],
            "repo_name": names,
            "created_at": stamps(rng.integers(0, 50, ROWS)),
        }
    )
    return table.sort_by([(key, "ascending") for key in ordering.EVENT])


def pageviews():
    rng = np.random.default_rng(671)
    table = pa.table(
        {
            "hour_ts": stamps(rng.integers(0, 6, ROWS) * 3600),
            "domain_code": [f"d{i:03}" for i in rng.integers(0, 150, ROWS)],
            "page_title": [f"Title_{i}" for i in rng.integers(0, 900, ROWS)],
            "count_views": rng.integers(1, 3000, ROWS),
        }
    )
    return table.sort_by([("count_views", "descending"), *((key, "ascending") for key in ordering.VIEWS[1:])])


@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    clocks = dataclasses.replace(SUITE.dataset("clocks-1m"), rows=ROWS)
    tables = {
        "taxi-2023-ordered": trips(pa.int64()),
        "taxi-2025-ordered": trips(pa.int32()),
        "github-ordered": events(),
        "wikimedia-ordered": pageviews(),
        "clocks-1m": clocks.generate(clocks),
    }
    for name in ("taxi-2023", "taxi-2025", "wikimedia"):
        tables[f"{name}-original"] = shuffled(tables[f"{name}-ordered"])
    tables["github-small-original"] = shuffled(tables["github-ordered"])
    directory = tmp_path_factory.mktemp("ordering")
    for name, table in tables.items():
        pq.write_table(table, directory / f"{name}.parquet", row_group_size=500)
    return {name: str(directory / f"{name}.parquet") for name in tables}


@pytest.mark.parametrize("workload", SUITE.workloads, ids=lambda w: w.name)
def test_every_query_gives_its_independent_answer(inputs, tmp_path, monkeypatch, workload):
    """And its claim about the order of its input holds, or the answer would raise."""
    monkeypatch.chdir(tmp_path)  # Where a workload of several files writes them.
    path = inputs[workload.dataset]
    (adapter,) = workload.adapters
    request = {"dataset": path, "warmups": 1, "trials": 1, "export": str(tmp_path / "out.arrow")}
    context, _, reason = worker.layout(seqframe, {"target_partitions": 4, "batch_size": 256})
    assert reason == ""
    with context:
        answer = worker.measure(seqframe, workload, adapter, request)
    assert answer["samples"]["rows"][0] > 0
    result = {"workload": workload.name, "contract": adapter.contract, "path": worker.export_path(request["export"], 0)}
    judged = reference.validate(SUITE, {"results": [result], "datasets": {workload.dataset: path}})
    if workload.name in ordering.TIE_SENSITIVE:  # docs/reference/limitations.md: the same rows, in the order of the keys.
        expected = workload.expected[workload.contract](pq.read_table(path))
        with pa.memory_map(result["path"]) as source:
            actual = pa.ipc.open_file(source).read_all()
        assert actual["PULocationID"] == expected["PULocationID"]
        assert content.digest(actual, ordered=False) == content.digest(expected, ordered=False)
    else:
        assert judged["verdicts"] == [["valid", None]]


def test_the_generated_columns_are_what_their_workloads_say(inputs):
    """Each image is in order, or not, for the reason the suite gives."""
    table = ordering.images(pq.read_table(inputs["clocks-1m"]))
    assert all(ordering.in_order(table, (name,)) for name in ("id", "small", "near_limit", "month_end", "utc", "local"))
    assert table["wrapped"].to_numpy().min() < 0 < table["wrapped"].to_numpy().max()
    for unique in ("wrapped", "next_month"):  # A window over ties would have no single answer.
        assert len(table[unique].unique()) == ROWS
    assert table["next_month"].to_numpy().max() < np.datetime64("2023-03-01")


@pytest.mark.parametrize("already", [True, False])
def test_a_false_claim_about_an_input_is_refused(already):
    table = pa.table({"a": [1, 1, 2], "b": [1, 2, 1] if not already else [2, 1, 1]})
    with pytest.raises(ValueError, match="in the order of a, b"):
        ordering.put_in_order(table, ("a", "b"), already)


def test_a_filter_that_keeps_no_row_is_refused(inputs):
    table = pq.read_table(inputs["github-ordered"])
    unnamed = table.set_column(table.column_names.index("repo_name"), "repo_name", pa.array(["owner_1/data-1"] * ROWS))
    with pytest.raises(ValueError, match="checks nothing"):
        ordering.expect_named(unnamed)


def test_the_order_check_reads_all_keys_and_directions():
    table = pa.table({"a": [2, 2, 1], "b": ["x", "y", "a"]})
    assert ordering.in_order(table, ("a", "b"), desc=("a",))
    assert not ordering.in_order(table, ("a", "b"), desc=("a", "b"))
    assert not ordering.in_order(table, ("a",))
    with pytest.raises(ValueError, match="NULL"):
        ordering.in_order(pa.table({"a": [1, None]}), ("a",))


# --- The committed evidence ---------------------------------------------------

COMMITTED = sorted((BENCHMARKS / "crossver" / "results").glob("ordering-*"))


@pytest.mark.parametrize("directory", COMMITTED, ids=lambda d: d.name)
def test_the_committed_matrix_is_what_its_run_gives(directory, capsys):
    run = baselines.read_run(directory / "run.json")
    found = diagnostics.read(directory / "diagnostics.json")
    matrix = order_matrix.render(run, found, next(iter(run["subjects"])))
    assert (directory / "matrix.md").read_text() == matrix
    assert "MISSING" not in matrix
    # Only the order of tied rows may be wrong: a known limitation (#585), which the page on the runs reports.
    refused = {o["workload"] for o in run["observations"] if o["status"] != "valid"}
    assert refused <= ordering.TIE_SENSITIVE
    assert {o["status"] for o in run["observations"] if o["workload"] in refused} <= {"wrong_result"}
    assert order_matrix.main([str(directory)]) == 0
    assert capsys.readouterr().out == matrix


def test_the_committed_runs_cover_the_suite():
    measured = {name for d in COMMITTED for name in baselines.read_run(d / "run.json")["plan"]["workloads"]}
    assert measured == {w.name for w in SUITE.workloads} == set(ordering.ORDER)


@pytest.mark.parametrize("directory", COMMITTED, ids=lambda d: d.name)
def test_the_matrix_counts_every_sort_of_the_plans(directory):
    """A top-k prints another name than a full sort; missing one once made an essential sort look absent."""
    for record in diagnostics.read(directory / "diagnostics.json")["records"]:
        if record["status"] != "captured":
            continue
        plans = [line for e in record["executions"] for line in e["physical_plan"].splitlines()]
        assert len(order_matrix.sorts(record)) == sum("SortExec:" in line for line in plans)


def test_a_matrix_needs_diagnostics_of_its_own_run(capsys):
    results = BENCHMARKS / "crossver" / "results"
    assert order_matrix.main([str(results / "executed")]) == 2
    assert "does not say what order its inputs have" in capsys.readouterr().err
    run = baselines.read_run(COMMITTED[0] / "run.json")
    with pytest.raises(runner.InvalidInput, match="another run"):
        order_matrix.render(run, diagnostics.read(COMMITTED[1] / "diagnostics.json"), "main")
