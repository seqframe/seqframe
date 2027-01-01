"""The boundaries suite of the cross-version benchmarks (#602).

The measured runs take more than an hour, so what CI holds is that every query still gives its independent
answer, on the made-up inputs cut short and on small stand-ins for the public data; that
the frozen facts and answers are checked; and that the report keeps runs and groups apart.
"""

import dataclasses
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import seqframe

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

import boundary_inputs
from crossver import api, baselines, boundary_report, cli, compare, order_matrix, order_replay
from crossver import content, reference, runner, worker
from crossver.suites import boundaries

SUITE = boundaries.SUITE
ROWS = 4000
EDGES = ("aba", "empty", "spanning")


def stamps(values):
    return pa.array(np.datetime64("2023-01-01T00:00:00", "us").astype(np.int64) + values * 10**6, pa.timestamp("us"))


def events():
    rng = np.random.default_rng(602)
    table = pa.table(
        {
            "actor_id": rng.integers(0, 300, ROWS),
            "created_at": stamps(rng.integers(0, 50, ROWS)),
            "id": rng.permutation(ROWS),
            "event_type": np.array(["PushEvent", "CreateEvent", "ForkEvent"])[rng.integers(0, 3, ROWS)],
        }
    )
    return table.sort_by([(key, "ascending") for key in boundaries.ORDER["events"]])


def trips(zone_type):
    rng = np.random.default_rng(603)
    table = pa.table(
        {
            "PULocationID": pa.array(rng.integers(1, 20, ROWS), zone_type),
            "tpep_pickup_datetime": stamps(rng.permutation(ROWS)),
            "tpep_dropoff_datetime": stamps(rng.integers(5000, 6000, ROWS)),
            "trip_distance": rng.integers(0, 200, ROWS) / 10,
        }
    )
    return table.sort_by([(key, "ascending") for key in boundaries.ORDER["trips"]])


def shuffled(table):
    return table.take(np.random.default_rng(1).permutation(len(table)))


def key_of(dataset):
    return ("a", "b") if dataset.startswith("composite") else boundaries.KEY.get(dataset.split("-")[0], ("k",))


@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    """A small file for each dataset. The edge cases are the suite's own."""
    tables = {
        "events-ordered": events(),
        "events-original": shuffled(events()),
        "trips-ordered": trips(pa.int64()),
        "trips-original": shuffled(trips(pa.int64())),
        "year-ordered": trips(pa.int32()),
    }
    for dataset in SUITE.datasets:
        if isinstance(dataset, api.Dataset):
            short = dataset if dataset.id in EDGES else dataclasses.replace(dataset, rows=ROWS)
            tables[dataset.id] = dataset.generate(short)
    directory = tmp_path_factory.mktemp("boundaries")
    for name, table in tables.items():
        pq.write_table(table, directory / f"{name}.parquet", row_group_size=500)
    return {name: str(directory / f"{name}.parquet") for name in tables}


@pytest.fixture
def facts_of_the_small_inputs(inputs, monkeypatch):
    """The suite's facts are of a million rows and more, so the small inputs have their own."""
    for name, path in inputs.items():
        if name not in EDGES:
            monkeypatch.setitem(boundaries.FACTS, name, boundaries.facts(pq.read_table(path), key_of(name)))


def answer(workload, path, tmp_path, partitions):
    (adapter,) = workload.adapters
    request = {"dataset": path, "warmups": 0, "trials": 1, "export": str(tmp_path / "out.arrow")}
    context, _, reason = worker.layout(seqframe, {"target_partitions": partitions, "batch_size": 256})
    assert reason == ""
    with context:
        worker.measure(seqframe, workload, adapter, request)
    return {"workload": workload.name, "contract": adapter.contract, "path": worker.export_path(request["export"], 0)}


@pytest.mark.parametrize("partitions", [1, 4])
@pytest.mark.parametrize("workload", SUITE.workloads, ids=lambda w: w.name)
def test_every_query_gives_its_independent_answer(
    inputs, facts_of_the_small_inputs, tmp_path, monkeypatch, workload, partitions
):
    path = inputs[workload.dataset]
    name = f"{workload.dataset} {workload.contract}"
    if name in boundaries.FROZEN and workload.dataset not in EDGES:
        # The answer over a million rows is another, except that no pattern fits in a run of one row.
        if workload.name != "pattern_alternating":
            with pytest.raises(ValueError, match="not the frozen one") as refused:
                workload.expected[workload.contract](pq.read_table(path))
            monkeypatch.setitem(boundaries.FROZEN, name, str(refused.value).split("digest ")[1][:64])
    result = answer(workload, path, tmp_path, partitions)
    request = {"results": [result], "datasets": {workload.dataset: path}}
    assert reference.validate(SUITE, request)["verdicts"] == [["valid", None]]


def moved(a, b):
    """The partitions ``a`` and ``b`` with the first row of each in the other."""
    return [pa.concat_tables([b[:1], a[1:]]), pa.concat_tables([a[:1], b[1:]])]


# What a build could return as the partitions of an input with the keys ``keys``, given the right ones in ``parts``.
PARTITIONINGS = {
    "right": lambda keys, parts: (keys, parts),
    "in another order": lambda keys, parts: (keys[::-1], parts[::-1]),
    "all rows in one": lambda keys, parts: (keys[:1], [pa.concat_tables(parts)]),
    "all rows in each": lambda keys, parts: (keys, [pa.concat_tables(parts)] * len(keys)),
    "two rows swapped": lambda keys, parts: (keys, [*moved(*parts[:2]), *parts[2:]]),
    "two keys swapped": lambda keys, parts: ([keys[1], keys[0], *keys[2:]], parts),
    "a row lost": lambda keys, parts: (keys, [parts[0][1:], *parts[1:]]),
    "a row twice": lambda keys, parts: (keys, [pa.concat_tables([parts[0][:1], parts[0]]), *parts[1:]]),
    "a row twice and one lost": lambda keys, parts: (
        keys, [pa.concat_tables([parts[0][:1], parts[0]]), parts[1][1:], *parts[2:]]
    ),
    "no partitions": lambda keys, parts: ([], []),
}  # fmt: skip
# The rows of these are the input's, each once. Only the partition they were returned in is wrong.
MISPLACED = ("all rows in one", "two rows swapped", "two keys swapped")


@pytest.mark.parametrize("returned", PARTITIONINGS)
@pytest.mark.parametrize("name", ["partitions_aba", "partitions_trips_ordered", "partitions_trips_original"])
def test_a_full_partition_is_valid_only_with_each_row_once_under_its_own_key(
    inputs, facts_of_the_small_inputs, tmp_path, monkeypatch, name, returned
):
    workload = SUITE.workload(name)
    path, key = inputs[workload.dataset], key_of(workload.dataset)[0]
    table = pq.read_table(path)
    keys = sorted(set(table[key].to_pylist()))
    parts = [table.filter(pa.array([k == found for k in table[key].to_pylist()])) for found in keys]
    made = dict(zip(*PARTITIONINGS[returned](keys, parts), strict=True))
    monkeypatch.setattr(
        seqframe.SeqFrame, "partition",
        lambda self, *by: {k: seqframe.SeqFrame.from_arrow(part) for k, part in made.items()},
    )  # fmt: skip
    columns = boundaries.ORDER["trips"] if "trips" in name else ("k", "v")
    expected = table.select(columns).append_column("partition", table[key])
    frozen = f"{workload.dataset} {workload.contract}"
    monkeypatch.setitem(boundaries.FROZEN, frozen, content.digest(expected, ordered=False))
    result = answer(workload, path, tmp_path, 1)
    ((status, reason),) = reference.validate(SUITE, {"results": [result], "datasets": {workload.dataset: path}})["verdicts"]
    assert status == ("valid" if returned in ("right", "in another order") else "wrong_result"), reason
    if returned in MISPLACED:
        with pa.memory_map(result["path"]) as source:
            rows = pa.ipc.open_file(source).read_all().select(columns)
        assert content.difference(rows, table.select(columns), ordered=False) is None


def test_every_answer_is_frozen_and_every_input_has_facts():
    assert set(boundaries.FACTS) == {d.id for d in SUITE.datasets}
    needed = {f"{w.dataset} {w.contract}" for w in SUITE.workloads}
    assert set(boundaries.FROZEN) | set(boundaries.COUNTED) == needed
    assert not set(boundaries.FROZEN) & set(boundaries.COUNTED)
    assert {w.name for w in SUITE.workloads} == set(boundaries.KIND)


def test_an_input_with_other_runs_is_refused(inputs):
    workload = SUITE.workload("runs_aba")
    with pytest.raises(ValueError, match="aba has Facts"):
        workload.expected[workload.contract](pq.read_table(inputs["spanning"]))


@pytest.mark.parametrize("shape", boundary_inputs.SHAPES)
def test_the_made_up_inputs_are_those_of_the_kernel_suite(shape):
    """Their starts are known from how the rows were made, so they check the reference's too."""
    dataset = SUITE.dataset(f"{shape}-1m")
    assert isinstance(dataset, api.Dataset)
    table = dataset.generate(dataclasses.replace(dataset, rows=ROWS))
    data = boundary_inputs.build(shape, ROWS)
    assert boundaries.run_starts(boundaries.codes(table, ("k",))).tolist() == data.starts.tolist()
    sizes = np.bincount(table["batch"].to_numpy())
    assert sizes.tolist() == [b.num_rows for b in data.batches][: len(sizes)]
    assert not any(b.num_rows for b in data.batches[len(sizes) :])


def read(name, inputs, monkeypatch):
    """The batches the suite hands to ``from_arrow``."""
    seen = []
    own = seqframe.SeqFrame.from_arrow
    monkeypatch.setattr(seqframe.SeqFrame, "from_arrow", lambda table: seen.append(table) or own(table))
    boundaries.batches(seqframe, inputs[name])
    return seen[0].to_batches() if len(seen[0]) else []


def test_the_inputs_keep_their_empty_batches_and_offsets(inputs, monkeypatch):
    spanning = read("spanning", inputs, monkeypatch)
    assert [b.num_rows for b in spanning] == [5, 3, 0, 4]
    assert {k for b in spanning for k in b["k"].to_pylist()} == {7}
    fragmented = read("fragmented-1m", inputs, monkeypatch)
    assert max(b.num_rows for b in fragmented) <= 16 and min(b.num_rows for b in fragmented) == 0
    at = [b["k"].offset for b in read("offsets-1m", inputs, monkeypatch)]
    assert at == [0, 3]  # Not at the start of a byte of the validity bitmap.


def test_runs_groups_and_nulls_are_told_apart():
    table = pa.table({"k": pa.array([1, 2, 1, None, None, 1]), "v": range(6)})
    key = ("k",)
    assert boundaries.facts(table, key) == (6, 5, 3, 2)
    assert boundaries.expect_runs(table, key)["count"].to_pylist() == [5]
    assert boundaries.expect_predicate(table, key)["count"].to_pylist() == [6]
    assert boundaries.expect_groups(table, key)["count"].to_pylist() == [3]
    assert boundaries.expect_first_rows(table, key, ("v",))["v"].to_pylist() == [0, 1, 2, 3, 5]
    assert boundaries.expect_distinct(table, key, ("v",))["v"].to_pylist() == [0, 1, 3]
    assert not boundaries.FACTS["aba"].contiguous and boundaries.FACTS["spanning"].contiguous


def test_the_suite_brings_the_inputs_it_imports(tmp_path):
    """From where it is staged, without the checkout on the path. Other suites keep the digest they had."""
    digest = runner.stage("boundaries", tmp_path / "a")
    assert (tmp_path / "a" / "boundary_inputs.py").read_bytes() == (BENCHMARKS / "boundary_inputs.py").read_bytes()
    assert digest != runner.stage("public", tmp_path / "b")
    assert not (tmp_path / "b" / "boundary_inputs.py").exists()


# --- Recorded runs and report -------------------------------------------------

RECORDED = order_replay.BOUNDARIES
# The runs that docs/BENCHMARK_BOUNDARIES.md promises for each issue. Written out, so that the mapping is not its own judge.
SMALL = ["events", "trips", "partitions", "made", "fragmented", "edges"]
PROMISED = {
    557: ["events", "trips", "year", "partitions", "made", "fragmented", "edges"],
    554: ["events", "trips", "year"],
    648: ["events", "trips", "year"],
    560: SMALL,
    561: SMALL,
    235: ["events", "trips"],
}


def test_the_recorded_runs_cover_the_suite_once():
    measured = [w for run in RECORDED["runs"].values() for w in run["workloads"]]
    assert sorted(measured) == sorted(w.name for w in SUITE.workloads)
    assert {issue for run in RECORDED["runs"].values() for issue in run["issues"]} == set(PROMISED)


@pytest.mark.parametrize("issue", PROMISED)
def test_a_replay_takes_the_promised_runs_with_their_plan(monkeypatch, tmp_path, issue):
    made = {}
    monkeypatch.setattr(cli, "run", lambda args: made.update({args.out.name: cli.make_plan(args, SUITE)}) or 0)
    monkeypatch.setattr(cli, "diagnose", lambda args: 0)
    monkeypatch.setattr(boundary_report, "main", lambda argv: 0)
    command = ["--suite", "boundaries", "--issue", str(issue), "--subject", "main=commit:HEAD", "--out", str(tmp_path)]
    assert order_replay.main(command) == 0
    assert list(made) == PROMISED[issue]
    for name, plan in made.items():
        recorded = RECORDED["runs"][name]
        assert set(plan["workloads"]) == set(recorded["workloads"])
        assert plan["pin"] == {key: recorded[key] for key in ("target_partitions", "batch_size")}
        assert (plan["blocks"], plan["warmups"], plan["trials"]) == tuple(recorded[k] for k in ("blocks", "warmups", "trials"))
    with pytest.raises(SystemExit):  # A run of the other suite.
        order_replay.main(["window", *command[:2], *command[4:]])


def timed(workload, wall_s, contract="run-count/1"):
    return {"dataset": SUITE.workload(workload).dataset, "contract": contract, "metrics": {"wall_s": wall_s}}


def test_runs_are_set_against_groups_only_where_they_are_the_same_rows():
    names = {
        "runs_trips_parquet": timed("runs_trips_parquet", 0.2),
        "groups_trips_parquet": timed("groups_trips_parquet", 0.1),
        "runs_trips_original": timed("runs_trips_original", 0.2),
        "groups_trips_original": timed("groups_trips_original", 0.1),
        "predicate_nullable": timed("predicate_nullable", 0.2, "run-count-null-starts/1"),
        "groups_nullable": timed("groups_nullable", 0.1),
        "runs_empty": timed("runs_empty", 0.2),
        "groups_empty": timed("groups_empty", 0.1),
        "runs_spanning": timed("runs_spanning", None),
        "groups_spanning": timed("groups_spanning", 0.1),
    }
    run = {"plan": {"workloads": list(names)}}
    lines = boundary_report.runs_against_groups(run, {("equivalent", n): r for n, r in names.items()}, "equivalent")
    verdicts = {line.split("`")[1]: line.split(" | ")[-1].removesuffix(" |") for line in lines[2:]}
    assert verdicts == {
        "runs_trips_parquet": "2.00",
        "runs_trips_original": "none: 2,860,674 runs, 257 groups",
        "predicate_nullable": "none: a NULL key starts a run of its own in this form",
        "runs_empty": "none: no rows",
        "runs_spanning": "none: not both are valid",
    }


def test_the_splits_of_a_source_come_from_its_counter_or_its_text():
    def leaf(display, metrics=None, partitions=2):
        return {"display": display, "metrics": metrics, "partitions": partitions, "parent": None, "held": False}

    counted = {"output_batches": {"kind": "count", "by_partition": {"0": [3], "1": [2]}, "combined": [5]}}
    plans = [
        leaf("DataSourceExec: file_groups={...}", counted),
        leaf("DataSourceExec: partitions=2, partition_sizes=[1, 3]"),
        leaf("DataSourceExec: partitions=2, partition_sizes=[1, 3]"),
        leaf("StreamingTableExec: partition_sizes=1", partitions=1),
    ]
    assert boundary_report.splits({"executions": [{"nodes": [n]} for n in plans]}) == "2 × 2 / 4; 2 / 5; 1 / ?"
    with_reader = {"routes": [{"route": "r", "outcome": "not_eligible", "reason": "why", "threads": None}], "executions": [1, 2]}
    assert boundary_report.route(with_reader) == "`r` not eligible: why; 2 plans"


def test_the_report_refuses_a_run_of_another_suite(capsys):
    assert boundary_report.main([str(BENCHMARKS / "crossver" / "results" / "ordering")]) == 2
    assert "does not say what runs its inputs have" in capsys.readouterr().err


# --- The archived baseline ----------------------------------------------------

RESULTS = BENCHMARKS / "crossver" / "results"


@pytest.fixture(scope="module")
def archive(tmp_path_factory):
    """The files of the recorded runs, which are archived together: unpacked they are 20 MB."""
    held = RESULTS / RECORDED["evidence"]["archive"]
    assert hashlib.sha256(held.read_bytes()).hexdigest() == RECORDED["evidence"]["sha256"]
    directory = tmp_path_factory.mktemp("archive")
    with tarfile.open(held) as files:
        files.extractall(directory, filter="data")
    return directory


@pytest.mark.parametrize("name", RECORDED["runs"])
def test_an_archived_run_is_the_recorded_one_and_gives_its_report(archive, name, monkeypatch, tmp_path):
    recorded, directory = RECORDED["runs"][name], archive / name
    for file, digest in recorded["evidence"].items():
        assert hashlib.sha256((directory / file).read_bytes()).hexdigest() == digest
    run = baselines.read_run(directory / "run.json")
    assert set(run["plan"]["workloads"]) == set(recorded["workloads"])
    assert run["plan"]["pin"] == {key: recorded[key] for key in ("target_partitions", "batch_size")}
    assert {o["status"] for o in run["observations"]} == {"valid"}
    assert run["subjects"]["main"]["commit"] == RECORDED["build"]
    assert run["suite"]["version"] == recorded["suite_version"]
    assert run["suite"]["sha256"] == RECORDED["evidence"]["suites"][str(recorded["suite_version"])]
    for diff in directory.glob("diff-*.json"):
        candidate = diff.stem.removeprefix("diff-")
        assert json.loads(diff.read_text()) == compare.compare(run, "main", run, candidate)
    # An edit of the suite changes its digest, and not how the files of these runs are read.
    monkeypatch.setattr(order_matrix, "suite_digest", lambda suite: run["suite"]["sha256"])
    assert boundary_report.main([str(directory), "--out", str(tmp_path / "report.md")]) == 0
    report = (tmp_path / "report.md").read_text()
    assert report == (RESULTS / "boundaries" / name / "report.md").read_text() == (directory / "report.md").read_text()


@pytest.mark.parametrize("name", RECORDED["runs"])
def test_an_archived_run_answers_the_contracts_the_suite_has_now(archive, name):
    """Version 2 changed the full partition alone, so a run of version 1 is evidence as long as it has none."""
    run = baselines.read_run(archive / name / "run.json")
    now = api.describe(SUITE, {})["workloads"]
    assert {w: run["suite"]["workloads"][w] for w in run["plan"]["workloads"]} == {w: now[w] for w in run["plan"]["workloads"]}


def test_a_copy_of_the_harness_with_the_first_suite_has_the_digest_its_runs_recorded(archive, tmp_path):
    """The replay of docs/BENCHMARK_BOUNDARIES.md: version 1 over a copy, which has to run its own files and not the checkout's."""
    now = order_matrix.suite_digest("boundaries")
    copy = tmp_path / "benchmarks"
    shutil.copytree(BENCHMARKS / "crossver", copy / "crossver", ignore=shutil.ignore_patterns("results", "__pycache__"))
    shutil.copytree(archive / "suite-1", copy, dirs_exist_ok=True)
    code = "from crossver.order_matrix import suite_digest; print(suite_digest('boundaries'))"
    found = subprocess.run([sys.executable, "-c", code], cwd=copy, capture_output=True, text=True, check=True)
    assert found.stdout.strip() == RECORDED["evidence"]["suites"]["1"]
    assert order_matrix.suite_digest("boundaries") == now


def test_the_archived_replay_ran_the_same_plan_on_the_same_builds(archive):
    first, again = (baselines.read_run(archive / name / "run.json") for name in ("events", "events-replay"))
    assert first["plan"] == again["plan"] and first["suite"] == again["suite"]
    wheels = [{label: s["wheel_sha256"] for label, s in run["subjects"].items()} for run in (first, again)]
    assert wheels[0] == wheels[1]
    diff = json.loads((archive / "events-replay" / "diff-main-before.json").read_text())
    assert diff == compare.compare(first, "main", again, "main")
    assert {row["status"] for row in diff["lanes"]["equivalent"]} == {"comparable"}


def test_a_report_needs_the_suite_and_the_diagnostics_of_its_run(archive, monkeypatch):
    run = baselines.read_run(archive / "edges" / "run.json")
    found = json.loads((archive / "edges" / "diagnostics.json").read_text())
    monkeypatch.setattr(order_matrix, "suite_digest", lambda suite: "0" * 64)
    with pytest.raises(runner.InvalidInput, match="use the checkout the run was made with"):
        boundary_report.render(run, found, "main")
    with pytest.raises(runner.InvalidInput, match="another run"):
        boundary_report.render(run, {**found, "run_sha256": "0" * 64}, "main")
    monkeypatch.setattr(order_matrix, "suite_digest", lambda suite: run["suite"]["sha256"])
    with pytest.raises(runner.InvalidInput, match="no subject other"):
        boundary_report.render(run, found, "other")
