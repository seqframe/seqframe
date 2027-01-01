"""The ordering suite of the cross-version benchmarks (#669).

A run over the real data takes hours, so what CI holds is that every query of
the suite still gives its independent answer, on rows made up here, that the
suite's claims about its inputs are checked and that the matrix accounts for
the sorts in locally captured plans.
"""

import dataclasses
import hashlib
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

import seqframe

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

from crossver import api, baselines, cli, content, diagnostics, order_matrix, order_replay
from crossver import plans, reference, runner, worker
from crossver.suites import ordering
from seqframe._testing import capture_execution, pinned_engine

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


def layouts(path, directory):
    """What ``ordering.LAYOUTS`` is for the dataset at ``path`` and the pyarrow of the tests: both change the digests."""
    found = {}
    for layout in ordering.LAYOUTS:
        ordering.write_files(str(path), str(directory / layout), "overlapping" if layout == "overlapping" else "")
        files = sorted((directory / layout).iterdir())
        found[layout] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    return found


@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    generated = SUITE.dataset("clocks-1m")
    assert isinstance(generated, api.Dataset)
    clocks = dataclasses.replace(generated, rows=ROWS)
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
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ordering, "LAYOUTS", layouts(directory / "clocks-1m.parquet", tmp_path_factory.mktemp("layouts")))
        yield {name: str(directory / f"{name}.parquet") for name in tables}


def measured(workload, path, tmp_path):
    """One result of the workload on ``path``, as the harness hands it to the reference."""
    (adapter,) = workload.adapters
    request = {"dataset": str(path), "warmups": 1, "trials": 1, "export": str(tmp_path / "out.arrow")}
    context, _, reason = worker.layout(seqframe, {"target_partitions": 4, "batch_size": 256})
    assert reason == ""
    with context:
        answer = worker.measure(seqframe, workload, adapter, request)
    assert answer["samples"]["rows"][0] > 0
    return {"workload": workload.name, "contract": adapter.contract, "path": worker.export_path(request["export"], 0)}


def verdicts(result, workload, path):
    return reference.validate(SUITE, {"results": [result], "datasets": {workload.dataset: path}})["verdicts"]


def kept_trips(table, name):
    return table.filter(pc.field("trip_distance") > 1.0) if "filter" in name else table


def only_ties_moved(actual, expected, trips):
    """Whether ``actual`` has the rows of ``expected`` in the order of all three keys of ``trips``, its input in order.

    A query returns only one of the keys. But the rows of one full key are at the same places in every right
    answer, so each such range has to hold the same rows, in any order.
    """
    keys = [trips[key].to_numpy() for key in ordering.TRIP]
    starts = np.concatenate([[True], np.any([key[1:] != key[:-1] for key in keys], axis=0)])
    group = pa.array(np.cumsum(starts))
    if len(actual) != len(group):
        return False
    placed = [content.digest(t.append_column("group", group), ordered=False) for t in (actual, expected)]
    return placed[0] == placed[1]


def test_the_tie_check_refuses_rows_that_do_not_tie():
    times = stamps(np.array([0, 0, 0, 5]))
    trips = pa.table(dict(zip(ordering.TRIP, ([1] * 4, times, stamps(np.array([9, 9, 10, 9]))), strict=True)))
    expected = pa.table({"PULocationID": [1] * 4, "total_amount": [1.0, 2.0, 3.0, 4.0]})
    assert only_ties_moved(expected.take([1, 0, 2, 3]), expected, trips)
    assert not only_ties_moved(expected.take([0, 2, 1, 3]), expected, trips)  # Another drop-off time.
    assert not only_ties_moved(expected.take([0, 1, 3, 2]), expected, trips)  # Another pickup time.
    assert not only_ties_moved(expected.take([0, 0, 2, 3]), expected, trips)
    assert not only_ties_moved(expected.slice(0, 3), expected, trips)


ORDERED_TRIPS = [w for w in SUITE.workloads if w.dataset in ("taxi-2023-ordered", "taxi-2025-ordered") and w.ordered]


@pytest.mark.parametrize("workload", ORDERED_TRIPS, ids=lambda w: w.name)
def test_only_the_ties_family_depends_on_the_order_of_tied_trips(inputs, workload):
    """The suite's promise: everywhere else, a wrong result is more than the known limit on tied rows (#585)."""
    keys = ordering.MANIFEST if workload.name.startswith("arm_manifest") else ordering.TRIP
    table = pq.read_table(inputs[workload.dataset])
    moved = shuffled(table).sort_by([(key, "ascending") for key in keys])
    answer = workload.expected[workload.contract]
    same = content.digest(answer(moved), ordered=True) == content.digest(answer(table), ordered=True)
    assert same == (not workload.name.startswith("ties_"))


@pytest.mark.parametrize("workload", SUITE.workloads, ids=lambda w: w.name)
def test_every_query_gives_its_independent_answer(inputs, tmp_path, workload):
    """And its claim about the order of its input holds, or the answer would raise."""
    path = inputs[workload.dataset]
    result = measured(workload, path, tmp_path)
    if workload.name in ordering.TIE_SENSITIVE:  # docs/reference/limitations.md: only tied rows may change places.
        table = pq.read_table(path)
        with pa.memory_map(result["path"]) as source:
            actual = pa.ipc.open_file(source).read_all()
        assert only_ties_moved(actual, workload.expected[workload.contract](table), kept_trips(table, workload.name))
    else:
        assert verdicts(result, workload, path) == [["valid", None]]


UNORDERED = [w for w in SUITE.workloads if ordering.ORDER[w.name] == ordering.UNORDERED]


@pytest.mark.parametrize("workload", UNORDERED, ids=lambda w: w.name)
def test_an_unordered_query_needs_no_order_and_no_declaration(inputs, tmp_path, monkeypatch, workload):
    """`first` and `last` of a group do: they go by the declared keys."""
    monkeypatch.setattr(seqframe.SeqFrame, "assume_sorted", lambda self, *keys, **options: self)
    path = inputs[workload.dataset]
    pq.write_table(shuffled(pq.read_table(path)), tmp_path / "shuffled.parquet")
    result = measured(workload, tmp_path / "shuffled.parquet", tmp_path)
    assert verdicts(result, workload, path) == [["valid", None]]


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


def test_an_input_is_put_in_order_whatever_the_type_of_its_keys():
    columns = {"f": [0.75, 0.25, 0.25, 2.5], "s": ["b", "b", "a", "a"], "i": [0, -(2**63), 1, 2], "row": range(4)}
    table = pa.table(columns)
    for keys, desc, rows in (
        (("f",), (), [1, 2, 0, 3]),
        (("s", "f"), (), [2, 3, 1, 0]),
        (("s",), ("s",), [0, 1, 2, 3]),
        (("i",), ("i",), [3, 2, 0, 1]),
    ):
        already = rows == [0, 1, 2, 3]
        assert ordering.put_in_order(table, keys, already, desc)["row"].to_pylist() == rows


@pytest.mark.parametrize("overlapping", [False, True])
def test_several_files_are_written_once_beside_the_dataset(tmp_path, monkeypatch, overlapping):
    work, store = tmp_path / "cwd", tmp_path / "datasets"
    work.mkdir()
    store.mkdir()
    monkeypatch.chdir(work)
    path = store / "clocks.parquet"
    rows = pa.table({"id": range(10)})
    pq.write_table(rows, path)
    (tmp_path / "layouts").mkdir()
    monkeypatch.setattr(ordering, "LAYOUTS", layouts(path, tmp_path / "layouts"))
    setup = ordering.files(overlapping)
    own = pq.write_table
    # Not in this process, which would be a measured one: Arrow's memory and threads would stay in it.
    monkeypatch.setattr(pq, "write_table", lambda *args, **options: pytest.fail("written in the measured process"))
    assert setup(seqframe, str(path)).to_arrow().sort_by("id") == rows
    (directory,) = (p for p in store.iterdir() if p.is_dir())  # No scratch directory is left.
    held = [pq.read_table(directory / f"part-{i}.parquet")["id"].to_pylist() for i in range(4)]
    assert sorted(sum(held, [])) == list(range(10)) and all(part == sorted(part) for part in held)
    assert (sum(held, []) == list(range(10))) != overlapping
    before = {p.name: p.stat().st_mtime_ns for p in directory.iterdir()}
    assert setup(seqframe, str(path)).to_arrow().sort_by("id") == rows
    monkeypatch.setattr(pq, "write_table", own)
    ordering.write_files(str(path), str(directory), "overlapping" if overlapping else "")  # Having lost the race.
    assert {p.name: p.stat().st_mtime_ns for p in directory.iterdir()} == before
    assert sorted(p.name for p in store.iterdir()) == sorted([path.name, directory.name])
    assert not list(work.iterdir())
    assert {p.stat().st_mode & 0o777 for p in directory.iterdir()} == {0o444}
    for damage in (lambda: (directory / "part-3.parquet").unlink(), lambda: (directory / "part-9.parquet").touch()):
        damage()  # One file short, and then four with a wrong one.
        with pytest.raises(ValueError, match="delete it"):
            setup(seqframe, str(path))


def test_several_files_of_another_layout_are_refused(tmp_path, monkeypatch):
    """They hold the right rows, so every answer would be right and the time that of something else."""
    path = tmp_path / "clocks.parquet"
    pq.write_table(pa.table({"id": range(100)}), path)
    (tmp_path / "layouts").mkdir()
    frozen = layouts(path, tmp_path / "layouts")
    monkeypatch.setattr(ordering, "LAYOUTS", frozen)
    setup = ordering.files(False)
    setup(seqframe, str(path))
    (directory,) = tmp_path.glob("clocks-disjoint-*")
    part = directory / "part-2.parquet"
    rows = pq.read_table(part)
    part.unlink()
    pq.write_table(rows, part, row_group_size=5)
    assert pq.read_table(directory).sort_by("id")["id"].to_pylist() == list(range(100))
    with pytest.raises(ValueError, match="by the digest of part-2.parquet: delete it"):
        setup(seqframe, str(path))
    # Another recipe has a directory of its own, so it does not meet these files.
    monkeypatch.setattr(ordering, "LAYOUTS", {**frozen, "disjoint": dict.fromkeys(frozen["disjoint"], "0" * 64)})
    with pytest.raises(ValueError, match="is not the layout of this suite"):
        setup(seqframe, str(path))
    assert len(list(tmp_path.glob("clocks-disjoint-*"))) == 2


def test_the_frozen_layouts_are_of_four_files_each():
    for files in ordering.LAYOUTS.values():
        assert list(files) == [f"part-{i}.parquet" for i in range(4)]
        assert all(len(digest) == 64 for digest in files.values())
    assert len({digest for files in ordering.LAYOUTS.values() for digest in files.values()}) == 8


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


# --- Plan matrix --------------------------------------------------------------

def test_every_workload_has_an_order_claim():
    assert {w.name for w in SUITE.workloads} == set(ordering.ORDER)


@pytest.mark.parametrize("top_k", [False, True])
def test_the_matrix_counts_every_sort_of_the_plans(inputs, top_k, monkeypatch, tmp_path, capsys):
    """A top-k prints another name than a full sort; missing one once made an essential sort look absent."""
    path = inputs["taxi-2023-ordered"]
    with pinned_engine(target_partitions=2, batch_size=256), capture_execution() as seen:
        query = seqframe.SeqFrame.read_parquet(path).sort("total_amount")
        (query.head(5) if top_k else query).to_arrow()
    executions = [plans.normalized(e, [path]) for e in seen["executions"]]
    case = {"subject": "main", "lane": "equivalent", "workload": "opposite_order"}
    captured = dict(case, executions=executions, aggregations=[], status="captured")
    sorts = order_matrix.sorts(captured)
    assert len(sorts) == sum(e["physical_plan"].count("SortExec:") for e in executions) > 0
    assert any(s["fetch"] == 5 for s in sorts) == top_k
    assert order_matrix.verdict("opposite_order", []).startswith("MISSING")

    # Supply fixed timing data independently of the live plan to check the CLI's units and verdict.
    class Run(dict):
        sha256 = "a" * 64

    run = Run(
        suite={"id": "ordering", "sha256": order_matrix.suite_digest()},
        subjects={"main": {"commit": "test", "wheel_sha256": "b" * 64}},
        plan={"cpus": None, "pin": {"target_partitions": 2, "batch_size": 256}},
        observations=[],
    )
    metrics = {"setup_s": 0.5, "wall_s": 0.012, "cpu_s": 0.024, "first_output_s": 0.001, "peak_rss_bytes": 2**20}
    monkeypatch.setattr(baselines, "read_run", lambda path: run)
    monkeypatch.setattr(order_matrix.diagnostics, "read", lambda path: {"run_sha256": run.sha256, "records": [captured]})
    monkeypatch.setattr(order_matrix.compare, "flatten", lambda run: {"records": [dict(case, metrics=metrics)]})
    assert order_matrix.main([str(tmp_path)]) == 0
    matrix = capsys.readouterr().out
    assert "| `opposite_order` | essential |" in matrix
    assert "| essential |" in matrix.split("keys ×", 1)[1]
    assert "| 500.0 | 12.0 | 24.0 | 2.00 | 1.0 | 1 |" in matrix
    assert "| SortExec" in matrix


def test_several_sorts_of_a_plan_get_no_verdict_together():
    """The second sort here is essential. The first only repairs what the split source lost, so it is redundant."""
    rows = pa.table({"id": range(ROWS), "value": np.random.default_rng(5).permutation(ROWS)})
    with pinned_engine(target_partitions=4, batch_size=256), capture_execution() as seen:
        table = seqframe.SeqFrame.from_arrow(rows).assume_sorted("id")
        table.derive(previous=lambda r: r.value.shift(1)).sort("value").to_arrow()
    found = order_matrix.sorts({"executions": [plans.normalized(e, []) for e in seen["executions"]]})
    assert len(found) == 2
    assert order_matrix.verdict("opposite_order", found) == "2 sorts, not judged one by one, at least one is essential"
    assert order_matrix.verdict("trace_lag_memory", found) == "2 sorts, not judged one by one"
    assert [order_matrix.verdict("opposite_order", [s]) for s in found] == ["essential"] * 2
    assert order_matrix.verdict("trace_lag_memory", found[1:]) == "redundant"


def test_the_rows_of_a_top_k_come_from_the_collection_it_reads(inputs):
    """No operator under it counts them, whether or not the sort reads its input in an execution of its own."""
    path = inputs["taxi-2023-ordered"]
    with pinned_engine(target_partitions=2, batch_size=256), capture_execution() as seen:
        ordering.totals(seqframe.SeqFrame.read_parquet(path)).collect().sort("trips").head(5).to_arrow()
    executions = [plans.normalized(e, [path]) for e in seen["executions"]]
    assert sorted(e["site"] for e in executions) == ["materialize", "sort_input", "to_arrow"]
    without = [e for e in executions if e["site"] != "sort_input"]
    twice = [*without, next(e for e in executions if e["site"] == "materialize")]
    for held, rows in ((executions, 4), (without, 4), (twice, None)):  # Of two collections, neither is guessed.
        (top,) = order_matrix.sorts({"executions": held})
        assert (top["fetch"], top["rows"]) == (5, rows)


# A run of four workloads at eight partitions and batches of 256 rows, on the data of the suite.
SAVED = BENCHMARKS / "crossver" / "results" / "ordering"


@pytest.fixture
def saved(monkeypatch):
    """The saved run, taken as one of this checkout: an edit of the suite does not change how its files are read."""
    run = baselines.read_run(SAVED / "run.json")
    monkeypatch.setattr(order_matrix, "suite_digest", lambda: run["suite"]["sha256"])
    return run


def test_the_matrix_of_a_saved_run_is_made_from_its_files(saved, capsys, tmp_path):
    assert order_matrix.main([str(SAVED), "--out", str(tmp_path / "matrix.md")]) == 0
    assert order_matrix.main([str(SAVED)]) == 0
    matrix = capsys.readouterr().out
    assert (tmp_path / "matrix.md").read_text() == matrix == (SAVED / "matrix.md").read_text()
    lines = [line for line in matrix.splitlines() if line.startswith(("| Workload", "| `"))]
    header, *rows = ([c.strip() for c in line.strip("|").split(" | ")] for line in lines)
    cells = {row[0].strip("`"): dict(zip(header, row, strict=True)) for row in rows}
    assert set(cells) == set(saved["plan"]["workloads"])
    wrong = {o["workload"] for o in saved["observations"] if o["status"] == "wrong_result"}
    assert wrong == {"ties_filter_stream"}
    for name, row in cells.items():
        times = {row["Setup ms"], row["Wall ms"], row["CPU ms"], row["Peak MiB"]}
        if name in wrong:  # No time, and the reason in place of the sorts.
            assert times == {"–"} and "wrong_result; column total_amount" in row["Sorted"]
        else:
            assert "–" not in times and " keys ×" in row["Sorted"]
    judged = {name: row["Verdict for the query"] for name, row in cells.items() if name not in wrong}
    assert judged == {
        "trace_zone_size_memory": "3 sorts, not judged one by one",
        "opposite_order": "essential",
        "files_overlapping_sort": "essential",
    }


def test_each_sort_of_a_plan_has_its_own_place_where_the_order_was_lost(saved):
    """The first sort answers for the source. The next ones read what it put in order again."""
    records = diagnostics.read(SAVED / "diagnostics.json")["records"]
    record = next(r for r in records if r["workload"] == "trace_zone_size_memory")
    last, middle, first = (s["lost_at"] for s in order_matrix.sorts(record))
    assert first == "source DataSourceExec (8 partitions)"
    assert middle.startswith("nowhere: it knew PULocationID, ") and "not __group_id__, " in middle
    assert last == "CoalescePartitionsExec (1 partitions)"


def test_a_matrix_needs_the_suite_its_run_measured(saved, monkeypatch):
    """Or today's claims about the rows would be put next to the plans of other queries."""
    found = diagnostics.read(SAVED / "diagnostics.json")
    assert order_matrix.render(saved, found, "main")
    monkeypatch.setattr(order_matrix, "suite_digest", lambda: "0" * 64)
    with pytest.raises(runner.InvalidInput, match="use the checkout the run was made with"):
        order_matrix.render(saved, found, "main")


def test_the_digest_of_the_suite_is_the_one_a_run_records(tmp_path):
    assert order_matrix.suite_digest() == runner.stage("ordering", tmp_path)


# --- The recorded runs --------------------------------------------------------

RECORDED = order_replay.RECORDED


def test_the_recorded_runs_cover_the_suite():
    assert {w for run in RECORDED["runs"].values() for w in run["workloads"]} == {w.name for w in SUITE.workloads}


def test_a_replay_measures_the_recorded_plans(monkeypatch, tmp_path):
    """Through the parser of the harness, so that a name or an option it would read otherwise is seen here."""
    made = {}

    def shared_by_both(args):
        return args.store, args.repo, args.catalog, args.dataset_cache, args.offline, args.timeout

    def run(args):
        plan = cli.make_plan(args, SUITE)
        assert args.subject == ["main=commit:HEAD", "candidate=commit:HEAD"]
        assert shared_by_both(args) == expected
        made[args.out.name] = plan
        return 0

    def diagnose(args):
        assert (args.run, shared_by_both(args)) == (args.out / "run.json", expected)
        return 0

    expected = (cli.default_store().expanduser(), cli.REPO, None, cli.default_dataset_cache().expanduser(), True, 3600)
    monkeypatch.setattr(cli, "run", run)
    monkeypatch.setattr(cli, "diagnose", diagnose)
    monkeypatch.setattr(order_matrix, "main", lambda argv: 0)
    subjects = ["--subject", "main=commit:HEAD", "--subject", "candidate=commit:HEAD"]
    shared = [*subjects, "--offline", "--out", str(tmp_path)]
    assert order_replay.main([*RECORDED["runs"], *shared]) == 0
    assert set(made) == set(RECORDED["runs"])
    for name, recorded in RECORDED["runs"].items():
        assert set(made[name].pop("workloads")) == set(recorded["workloads"])
        assert made[name] == {
            "lanes": ["equivalent"],
            "blocks": recorded["blocks"],
            "warmups": recorded["warmups"],
            "trials": recorded["trials"],
            "pin": {key: recorded[key] for key in ("target_partitions", "batch_size")},
            "cpus": [0, 2, 5, 7],
        }

    made.clear()
    assert order_replay.main(["--issue", "646", *shared]) == 0
    assert "ties_filter_stream" in RECORDED["runs"]["ties-256-8"]["workloads"] and "ties-256-8" in made
    made.clear()
    expected = (*(tmp_path / name for name in ("store", "repo", "catalog", "cache")), True, 60)
    places = [text for name in ("store", "repo", "catalog") for text in (f"--{name}", str(tmp_path / name))]
    places += ["--dataset-cache", str(tmp_path / "cache"), "--timeout", "60", "--cpus", "none"]
    assert order_replay.main(["window", "window", *places, *shared]) == 0
    assert made["window"]["cpus"] is None
    made.clear()
    monkeypatch.setattr(cli, "diagnose", lambda args: 2)
    assert order_replay.main(["window", "views", *places, *shared]) == 2
    assert list(made) == ["window"]  # It stops at what failed.


def test_a_replay_reads_the_matrix_where_it_wrote_the_run(monkeypatch, tmp_path):
    """A shell leaves the ``~`` of ``--out=~/runs`` to the program, and the harness expands it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    places = []
    monkeypatch.setattr(cli, "run", lambda args: places.append(args.out) or 0)
    monkeypatch.setattr(cli, "diagnose", lambda args: places.append(args.run.parent) or 0)
    monkeypatch.setattr(order_matrix, "main", lambda argv: places.append(Path(argv[0])) or 0)
    command = ["window", "--subject", "main=commit:HEAD", "--out=~/runs"]
    assert order_replay.main(command) == 0
    assert places == [tmp_path / "runs" / "window"] * 3
    places[0].mkdir(parents=True)
    with pytest.raises(SystemExit):  # Before it measures again.
        order_replay.main(command)
    assert len(places) == 3


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["window", "nothing"],
        ["--issue", "1"],
        ["window", "--issue", "646"],
        ["window", "--blocks", "1"],  # The plan is the recorded one, and `diagnose` would refuse this after the run.
        ["window", "views"],
    ],
    ids=" ".join,
)
def test_a_replay_refuses_before_it_measures(arguments, monkeypatch, tmp_path):
    (tmp_path / "views").mkdir()
    monkeypatch.setattr(cli, "main", lambda argv: pytest.fail("started"))
    with pytest.raises(SystemExit) as refused:
        order_replay.main([*arguments, "--subject", "main=commit:HEAD", "--out", str(tmp_path)])
    assert refused.value.code == 2


def test_a_matrix_needs_diagnostics_of_its_own_run(capsys):
    results = BENCHMARKS / "crossver" / "results"
    assert order_matrix.main([str(results / "executed")]) == 2
    assert "does not say what order its inputs have" in capsys.readouterr().err
    run = baselines.read_run(results / "executed" / "run.json")
    with pytest.raises(runner.InvalidInput, match="another run"):
        order_matrix.render(run, {"run_sha256": "0" * 64}, "main")
