"""The comparison harness of #331: the queries agree with a plain Python reference,
and a wrong answer, a contended cell or an unfinished run cannot become a result.

DuckDB and Polars are in the ``bench`` group only, so their cells are skipped
where that is not installed; SeqFrame's and pandas' run everywhere.
"""

import dataclasses
import importlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

pa = pytest.importorskip("pyarrow")
import pyarrow.parquet as pq  # noqa: E402

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
RESULTS = BENCHMARKS / "comparison" / "results"


def load(name):
    sys.path.insert(0, str(BENCHMARKS))
    try:
        return importlib.import_module(f"comparison.{name}")
    finally:
        sys.path.remove(str(BENCHMARKS))


cells, data, report, run = load("cells"), load("data"), load("report"), load("run")

# (userid, eventtime, watchid, url), in file order. The user IDs differ by one
# above 2**53, where a float64 no longer tells them apart.
BIG = 2**60
A, B, C = (step + "/x" for step in cells.STEPS)
HITS = [
    (BIG, 100, 1, A),
    (BIG, 100, 2, B),
    (BIG, 1900, 3, C),  # A gap of exactly 1800 s does not start a session.
    (BIG, 3701, 4, A),  # 1801 s does.
    (BIG, 3702, 5, B),
    (BIG + 1, 3703, 1, C),  # Another user: a session of their own, and no funnel.
    (BIG + 1, 3704, 2, A),
    (BIG + 1, 3705, 3, "http://liver.ru/"),
    (BIG + 1, 3706, 4, B),
    (BIG + 1, 3707, 5, A),
    (BIG + 1, 3708, 6, B),
    (BIG + 1, 3709, 7, C),
    (BIG + 2, 9000, 1, C),
]
SESSIONS, FUNNELS = 4, 2


@pytest.fixture
def hits(tmp_path):
    columns = dict(zip(("userid", "eventtime", "watchid", "url"), zip(*HITS), strict=True))
    path = tmp_path / "hits.parquet"
    pq.write_table(pa.table({k: list(v) for k, v in columns.items()}), path, row_group_size=4)
    return path


@pytest.fixture
def series(tmp_path):
    path = tmp_path / "series.parquet"
    data.series(path, 2 * data.ROWS_PER_KEY + 5)
    return path


def expected(workload, hits, series):
    if workload == "sessions":
        return SESSIONS
    if workload == "funnel":
        return FUNNELS
    if workload == "top_urls":
        counts = Counter(row[3] for row in HITS)
        return [list(pair) for pair in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:10]]
    rows = pq.read_table(series).to_pylist()
    prev, mean = [], []
    for i, row in enumerate(rows):
        window = [r["v"] for r in rows[max(0, i - cells.WINDOW + 1) : i + 1] if r["key"] == row["key"]]
        prev.append(window[-2] if len(window) > 1 else None)
        mean.append(sum(window) / len(window))
    table = pa.table(
        {"key": [r["key"] for r in rows], "ts": [r["ts"] for r in rows], "prev": prev, "mean": mean}
    )
    return cells.answer(workload, table)


def answer(name, hits, series, monkeypatch):
    """A cell's answer, computed in this process, whose Arrow pool pandas' setup resizes."""
    cell = cells.CELLS[name]
    module = pytest.importorskip(cell.engine)
    if cell.engine == "duckdb" and not callable(getattr(module, "connect", None)):
        pytest.skip("real duckdb not installed (stubbed module registered)")
    threads = module.thread_pool_size() if cell.engine == "polars" else 2
    path = series if cell.workload == "features" else hits
    monkeypatch.setenv("RAYON_NUM_THREADS", str(threads))
    arrow_threads = pa.cpu_count()
    try:
        return cells.answer(cell.workload, cell.run(cell.setup(str(path), threads, "1GiB")))
    finally:
        pa.set_cpu_count(arrow_threads)


@pytest.mark.parametrize("name", list(cells.CELLS))
def test_every_formulation_gives_the_reference_answer(name, hits, series, monkeypatch):
    assert answer(name, hits, series, monkeypatch) == expected(cells.CELLS[name].workload, hits, series)


def test_a_formulation_that_raises_leaves_the_arrow_pool_as_it_was(hits, series, monkeypatch):
    pytest.importorskip("pandas")
    name, before, seen = "sessions/pandas/numpy", pa.cpu_count(), []

    def fail(path):
        seen.append(pa.cpu_count())
        raise RuntimeError("no answer")

    monkeypatch.setitem(cells.CELLS, name, dataclasses.replace(cells.CELLS[name], run=fail))
    pa.set_cpu_count(5)
    try:
        with pytest.raises(RuntimeError, match="no answer"):
            answer(name, hits, series, monkeypatch)
        assert (seen, pa.cpu_count()) == ([2], 5)
    finally:
        pa.set_cpu_count(before)


def test_duckdb_reads_a_path_with_an_apostrophe(hits, series, monkeypatch):
    directory = hits.parent / "Pat's data"
    directory.mkdir()
    moved = hits.rename(directory / hits.name)
    name = "sessions/duckdb/partitioned"
    assert answer(name, moved, series, monkeypatch) == SESSIONS


@pytest.mark.parametrize("threads", [1, 3])
def test_a_seqframe_table_is_created_under_the_requested_partition_count(threads, hits, monkeypatch):
    from seqframe import SeqFrame
    from seqframe._testing import current_engine_config

    monkeypatch.setenv("RAYON_NUM_THREADS", str(threads))
    before, seen, read = current_engine_config(), [], SeqFrame.read_parquet

    def spy(path):
        seen.append(current_engine_config()["target_partitions"])
        return read(path)

    monkeypatch.setattr(SeqFrame, "read_parquet", spy)
    cells.CELLS["sessions/seqframe/kernel"].setup(str(hits), threads, "1GiB")
    assert seen == [threads]
    assert current_engine_config() == before


def test_seqframe_is_not_measured_with_another_rayon_pool(hits, monkeypatch):
    setup = cells.CELLS["funnel/seqframe/kernel"].setup
    monkeypatch.setenv("RAYON_NUM_THREADS", "2")
    with pytest.raises(RuntimeError, match="RAYON_NUM_THREADS is 2, not 3"):
        setup(str(hits), 3, "1GiB")
    monkeypatch.delenv("RAYON_NUM_THREADS")
    with pytest.raises(RuntimeError, match="RAYON_NUM_THREADS is None, not 3"):
        setup(str(hits), 3, "1GiB")


@pytest.mark.skipif(not Path("/proc/self/task").is_dir(), reason="counts threads in Linux's /proc/self/task")
@pytest.mark.parametrize("name", ["sessions/seqframe/kernel", "funnel/seqframe/kernel"])
def test_a_kernel_runs_on_as_many_workers_as_requested(name, hits):
    """In a new process, since rayon's pool is made once. Another count than any host's default."""
    threads = (os.cpu_count() or 1) + 3
    script = (
        "import os, sys; sys.path.insert(0, sys.argv[1])\n"
        "from comparison import cells\n"
        "cell = cells.CELLS[sys.argv[2]]; table = cell.setup(sys.argv[3], int(sys.argv[4]), '1GiB')\n"
        "before = len(os.listdir('/proc/self/task')); cell.run(table)\n"
        "print(len(os.listdir('/proc/self/task')) - before)"
    )
    done = subprocess.run(
        [sys.executable, "-c", script, str(BENCHMARKS), name, str(hits), str(threads)],
        env={**os.environ, "RAYON_NUM_THREADS": str(threads)}, capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert int(done.stdout) == threads


def test_a_worker_gets_the_requested_thread_counts_whatever_the_shell_has(tmp_path, monkeypatch):
    monkeypatch.setenv("RAYON_NUM_THREADS", "77")
    monkeypatch.setenv("RAYON_RS_NUM_CPUS", "78")
    python = tmp_path / "python"
    python.write_text(
        "#!/bin/sh\nprintf '{\"seen\": \"%s %s %s\"}' "
        '"$RAYON_NUM_THREADS" "$RAYON_RS_NUM_CPUS" "$POLARS_MAX_THREADS" > "$4"\n'
    )
    python.chmod(0o755)
    monkeypatch.setattr(run, "anonymous_bytes", lambda pid: 2**20)
    assert run.run_worker(python, {"threads": 3}, 2**40, 60)["seen"] == "3  3"


def test_a_table_digest_sees_a_value_a_null_and_not_the_row_order():
    base = {"key": [1, 1, 2], "ts": [1, 2, 1], "prev": [None, 5, None], "mean": [5.0, 6.0, 7.0]}
    digest = cells.table_digest(pa.table(base))
    assert cells.table_digest(pa.table(base).take([2, 0, 1])) == digest
    # pandas' form of the same column: a float with NaN for the missing values.
    assert cells.table_digest(pa.table({**base, "prev": [float("nan"), 5.0, float("nan")]})) == digest
    assert cells.table_digest(pa.table({**base, "prev": [0, 5, None]})) != digest
    assert cells.table_digest(pa.table({**base, "mean": [5.0, 6.000000000000001, 7.0]})) != digest
    # Values swapped between rows: each column still holds the same ones.
    assert cells.table_digest(pa.table({**base, "mean": [6.0, 5.0, 7.0]})) != digest


@pytest.mark.parametrize("column", ["key", "ts", "prev"])
@pytest.mark.parametrize(
    "value", [1.5, float("inf"), -float("inf"), 2.0**53, -(2.0**53), 2.0**63, 1e300, pa.scalar(2**63, pa.uint64())]
)
def test_a_value_that_is_no_exact_integer_is_refused(column, value):
    kind = pa.uint64() if isinstance(value, pa.Scalar) else pa.float64()
    base = {"key": [1, 1], "ts": [1, 2], "prev": [None, 1], "mean": [5.0, 6.0]}
    right = pa.table({**base, column: pa.array([None, 1], kind)})
    cells.table_digest(right)
    wrong = pa.table({**base, column: pa.array([None, value.as_py() if kind == pa.uint64() else value], kind)})
    with pytest.raises(cells.InvalidResult, match=f"{column} holds"):
        cells.table_digest(wrong)


def test_the_largest_exact_values_are_kept_apart():
    def digest(prev, kind):
        table = {"key": [1], "ts": [1], "prev": pa.array([prev], kind), "mean": [5.0]}
        return cells.table_digest(pa.table(table))

    assert digest(2**53 - 1, pa.int64()) == digest(2.0**53 - 1, pa.float64())
    assert digest(2**63 - 1, pa.int64()) != digest(2**63 - 2, pa.int64())
    assert digest(2**63 - 1, pa.int64()) == digest(2**63 - 1, pa.uint64())


def test_counts_and_means_of_another_type_are_refused():
    with pytest.raises(cells.InvalidResult):
        cells.answer("sessions", 4.0)
    with pytest.raises(cells.InvalidResult):
        cells.answer("top_urls", pa.table({"url": ["a"], "cnt": [2.5]}))
    with pytest.raises(cells.InvalidResult):
        cells.answer("top_urls", pa.table({"url": ["a"], "cnt": pa.array([None], pa.int64())}))
    with pytest.raises(cells.InvalidResult):
        cells.table_digest(pa.table({"key": [1], "ts": [1], "prev": [1], "mean": [5]}))
    with pytest.raises(cells.InvalidResult):
        cells.table_digest(pa.table({"key": ["1"], "ts": [1], "prev": [1], "mean": [5.0]}))


def test_key_order_is_checked_inside_and_between_batches():
    table = pa.table({"key": [1, 1, 2], "ts": [1, 2, 1]})
    assert cells.in_key_order(table)
    assert not cells.in_key_order(table.take([1, 0, 2]))
    assert not cells.in_key_order(pa.concat_tables([table.slice(2), table.slice(0, 2)]))


def test_every_workload_has_every_engine_and_a_duckdb_reference():
    for workload in cells.WORKLOADS:
        engines = {c.engine for c in cells.CELLS.values() if c.workload == workload.name}
        assert engines == set(cells.ENGINES)
        reference = cells.CELLS[cells.REFERENCE[workload.name]]
        assert (reference.workload, reference.engine) == (workload.name, "duckdb")


def test_describe_reports_an_order_break_between_row_groups(tmp_path):
    path = tmp_path / "broken.parquet"
    pq.write_table(pa.table({"key": [2, 3, 0, 1], "ts": [0, 0, 0, 0]}), path, row_group_size=2)
    about = data.describe(path, ["key", "ts"])
    assert (about["order_checked"], about["order_breaks"], about["row_groups"]) == (False, 1, 2)


# --- The controller, on canned workers -----------------------------------------


def trial(wall, value=7, others=0.0):
    return {"wall_s": wall, "cpu_s": wall, "peak_rss_bytes": 2**30, "other_cpu_s": others, "answer": value}


def measured(*trials):
    return {
        "status": "measured", "trials": list(trials), "peak_anonymous_bytes": 2**29, "versions": {},
    }  # fmt: skip


@pytest.fixture
def controller(monkeypatch, tmp_path):
    """``compare`` with its environment, data and workers replaced; returns its exit status and record."""

    def start(worker, *arguments):
        monkeypatch.setattr(run, "require_accounting", lambda: None)
        monkeypatch.setattr(run, "make_environment", lambda root: Path(sys.executable))
        about = {"path": tmp_path / "x.parquet", "rows": 10}
        monkeypatch.setattr(run, "datasets", lambda *_: {"hits": about, "series": about})
        monkeypatch.setattr(run, "run_worker", lambda python, request, limit, timeout: worker(request))
        monkeypatch.setattr(run, "wait_until_quiet", lambda patience: 0.0)
        out = tmp_path / "out"
        status = run.main(["--out", str(out), "--only", "^sessions/", *arguments])
        return status, json.loads((out / "run.json").read_text()), out

    return start


def test_a_complete_run_writes_its_tables(controller):
    status, record, out = controller(lambda request: measured(*[trial(1.0)] * request["trials"]))
    assert (status, record["status"]) == (0, "complete")
    assert all(len(processes) == 3 for processes in record["cells"].values())
    assert (out / "tables.md").read_text() == report.tables(record)


def test_a_wrong_answer_fails_the_run_and_gives_no_table(controller):
    def worker(request):
        wrong = request["cell"] == "sessions/polars/streaming" and request["warmups"]
        return measured(*[trial(1.0)] * 4, trial(1.0, value=8 if wrong else 7))

    status, record, out = controller(worker)
    assert (status, record["status"]) == (1, "failed")
    assert "sessions/polars/streaming" in record["reason"]
    assert not (out / "tables.md").exists()
    with pytest.raises(SystemExit, match="mean nothing"):
        report.tables(record)


@pytest.fixture
def real_worker(monkeypatch, tmp_path):
    """The worker's own ``main`` on a cell whose runs give ``results``; an exception among them is raised."""
    worker = load("worker")
    monkeypatch.setattr(worker, "build_problems", lambda version: [])
    monkeypatch.setattr(worker.importlib.metadata, "version", lambda name: "0")

    def respond(request, results):
        left = iter(results)

        def result(state):
            value = next(left)
            if isinstance(value, Exception):
                raise value
            return value

        cell = dataclasses.replace(cells.CELLS[request["cell"]], setup=lambda *_: None, run=result)
        monkeypatch.setitem(cells.CELLS, request["cell"], cell)
        asked, answered = tmp_path / "request.json", tmp_path / "response.json"
        asked.write_text(json.dumps(request))
        worker.main([str(asked), str(answered)])
        return json.loads(answered.read_text()), list(left)

    return respond


def test_an_invalid_result_fails_the_run_and_gives_no_table(controller, real_worker):
    """A count that is no integer, through the worker's own response, whichever engines are installed."""

    def worker(request):
        if request["cell"] != "sessions/polars/streaming":
            return measured(*[trial(1.0)] * request["trials"])
        response, _ = real_worker(request, [7, 7.5])
        assert response["status"] == "invalid"
        return response

    status, record, out = controller(worker)
    assert (status, record["status"]) == (1, "failed")
    assert record["reason"].startswith("sessions/polars/streaming returned an invalid result: ")
    assert "7.5" in record["reason"]
    assert not (out / "tables.md").exists()


def test_a_wrong_answer_before_a_failing_trial_fails_the_run_and_gives_no_table(controller, real_worker):
    asked = Counter()

    def worker(request):
        if request["cell"] != "sessions/polars/streaming":
            return measured(*[trial(1.0)] * request["trials"])
        asked["processes"] += 1
        # The warm-up, a right trial, a wrong one, and one that must not start.
        response, left = real_worker(request, [7, 7, 8, RuntimeError("out of luck")])
        assert len(left) == 1
        # Busy neighbours do not get a wrong answer measured again.
        return {**response, "trials": [{**t, "other_cpu_s": 1e9} for t in response["trials"]]}

    status, record, out = controller(worker)
    assert (status, record["status"], asked["processes"]) == (1, "failed", 1)
    assert record["reason"] == "sessions/polars/streaming did not return DuckDB's answer"
    [process] = record["cells"]["sessions/polars/streaming"]
    assert (process["status"], [t["answer"] for t in process["trials"]]) == ("wrong", [7, 8])
    assert not (out / "tables.md").exists()


def test_a_trial_that_raises_after_right_answers_is_a_failed_cell_only(controller, real_worker):
    def worker(request):
        if request["cell"] != "sessions/polars/streaming":
            return measured(*[trial(1.0)] * request["trials"])
        response, _ = real_worker(request, [7, 7, RuntimeError("out of luck")])
        return {**response, "peak_anonymous_bytes": 2**29}

    status, _, out = controller(worker)
    assert status == 0
    assert "| Polars | streaming | failed |" in (out / "tables.md").read_text()


@pytest.mark.parametrize(("said", "kept"), [("wrong", "wrong"), ("invalid", "invalid"), ("measured", "timeout")])
def test_a_process_stopped_after_a_wrong_answer_still_gave_it(tmp_path, monkeypatch, said, kept):
    python, wrote = tmp_path / "python", tmp_path / "wrote"
    python.write_text(f"#!/bin/sh\nprintf '{{\"status\": \"{said}\"}}' > \"$4\"\n: > '{wrote}'\nexec sleep 60\n")
    python.chmod(0o755)
    monkeypatch.setattr(run, "anonymous_bytes", lambda pid: 2**20)
    # Time runs out as soon as the response is there.
    monkeypatch.setattr(run.time, "monotonic", lambda: 100.0 if wrote.exists() else 0.0)
    assert run.run_worker(python, {"threads": 3}, 2**40, 50)["status"] == kept


def replace_proc(monkeypatch, text):
    """Every file in /proc holds ``text``; None for a system without /proc."""
    real = Path.read_text

    def read(path, *args, **kwargs):
        if not str(path).startswith("/proc/"):
            return real(path, *args, **kwargs)
        if text is None:
            raise FileNotFoundError(path)
        return text

    monkeypatch.setattr(Path, "read_text", read)


@pytest.mark.parametrize(
    ("status", "held"),
    [
        ("State:\tR\nVmRSS:\t 9 kB\nRssAnon:\t 5 kB\nRssFile:\t 4 kB\nVmSwap:\t 2 kB\n", 7 * 1024),
        ("State:\tZ (zombie)\nThreads:\t1\n", 0),  # Exiting: the kernel has no memory to state.
        ("State:\tR\nVmRSS:\t 9 kB\n", None),  # Running, on a kernel that does not split its memory.
        (None, None),
    ],
    ids=["running", "exiting", "no-rssanon", "no-proc"],
)
def test_memory_that_cannot_be_read_is_not_that_of_an_exiting_process(monkeypatch, status, held):
    replace_proc(monkeypatch, status)
    assert run.anonymous_bytes(1) == held


@pytest.mark.parametrize(("memory", "busy"), [(None, 1), (0, 1), (2**20, None)])
def test_a_system_without_accounting_is_refused_before_any_work(tmp_path, monkeypatch, capsys, memory, busy):
    monkeypatch.setattr(run, "anonymous_bytes", lambda pid: memory)
    monkeypatch.setattr(run, "busy_jiffies", lambda: busy)
    monkeypatch.setattr(run, "make_environment", lambda root: pytest.fail("work began"))
    out = tmp_path / "out"
    assert run.main(["--out", str(out), "--smoke"]) == 2
    said = capsys.readouterr().err
    assert "runs on Linux only" in said
    assert ("--memory-limit-gib" in said, "/proc/stat" in said) == (not memory, busy is None)
    assert not out.exists()


def test_a_running_worker_whose_memory_cannot_be_read_is_stopped(tmp_path, monkeypatch):
    python, pids = tmp_path / "python", []
    python.write_text("#!/bin/sh\nexec sleep 60\n")
    python.chmod(0o755)
    monkeypatch.setattr(run, "anonymous_bytes", lambda pid: pids.append(pid))
    with pytest.raises(run.Unusable, match="can no longer be read"):
        run.run_worker(python, {"threads": 3}, 2**40, 60)
    [pid] = pids  # At the first look, not at the timeout.
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_a_worker_that_ended_before_its_memory_was_read_keeps_its_response(tmp_path, monkeypatch):
    python = tmp_path / "python"
    python.write_text("#!/bin/sh\nprintf '{\"status\": \"measured\"}' > \"$4\"\n")
    python.chmod(0o755)

    def gone(pid):
        os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT)  # Ended, and left for the controller to reap.

    monkeypatch.setattr(run, "anonymous_bytes", gone)
    assert run.run_worker(python, {"threads": 3}, 2**40, 60)["status"] == "measured"


@pytest.mark.skipif(sys.platform != "linux", reason="reads Linux's /proc/PID/status")
def test_a_worker_over_the_limit_is_stopped_by_the_kernels_own_count(tmp_path):
    run.require_accounting()
    python = tmp_path / "python"
    python.write_text(f"#!/bin/sh\nexec '{sys.executable}' -c 'import time; x = b\"1\" * 2**26; time.sleep(60)'\n")
    python.chmod(0o755)
    response = run.run_worker(python, {"threads": 3}, 2**25, 60)
    assert response["status"] == "memory_limit"
    assert response["peak_anonymous_bytes"] > 2**25


def test_a_refused_build_fails_the_run(controller):
    def worker(request):
        return measured(trial(1.0)) if not request["warmups"] else {"status": "refused", "reason": "a local build"}

    status, record, _ = controller(worker)
    assert (status, record["reason"]) == (1, "the SeqFrame build was refused: a local build")


def test_a_contended_cell_is_measured_again_and_its_attempts_are_kept(controller):
    busy = iter([4.0, 4.0])

    def worker(request):
        kernel = request["cell"] == "sessions/seqframe/kernel" and request["warmups"]
        return measured(trial(1.0, others=next(busy, 0.0) if kernel else 0.0))

    _, record, _ = controller(worker, "--rounds", "1")
    [process] = record["cells"]["sessions/seqframe/kernel"]
    assert (process["contended"], len(process["contended_attempts"])) == (False, 2)


def test_a_process_starts_once_the_machine_is_quiet(monkeypatch):
    # 8 busy cores, then 8, then idle, on a clock that only sleeping moves.
    clock, ticks = [0.0], run.os.sysconf("SC_CLK_TCK")
    monkeypatch.setattr(run.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(run.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(run, "busy_jiffies", lambda: int(min(clock[0], 6) * 8 * ticks))
    assert run.wait_until_quiet(60) == 9
    clock[0] = 0.0
    assert run.wait_until_quiet(2) == 3  # Patience is over: measure, and let the check afterwards judge.


def test_a_cell_that_stays_contended_is_marked(controller):
    _, _, out = controller(lambda request: measured(trial(1.0, others=4.0)), "--rounds", "1")
    assert "kernel † |" in (out / "tables.md").read_text()


def test_a_cell_over_the_memory_limit_is_reported_and_not_repeated(controller):
    asked = Counter()

    def worker(request):
        asked[request["cell"]] += 1
        if request["cell"] == "sessions/pandas/numpy":
            return {"status": "memory_limit", "reason": "held more", "peak_anonymous_bytes": 2**33}
        return measured(trial(1.0))

    status, _, out = controller(worker)
    assert (status, asked["sessions/pandas/numpy"]) == (0, 1)
    assert "| pandas | numpy | stopped: over the memory limit | | | | 8.00 |" in (out / "tables.md").read_text()


def test_a_real_comparison_needs_five_trials_and_a_new_directory(tmp_path, capsys):
    with pytest.raises(SystemExit):
        run.parse(["--out", str(tmp_path), "--trials", "4"])
    assert "5 trials" in capsys.readouterr().err
    assert run.parse(["--out", str(tmp_path), "--trials", "1", "--smoke"]).smoke
    (tmp_path / "run.json").write_text("{}")
    with pytest.raises(SystemExit):
        run.parse(["--out", str(tmp_path)])
    assert "already holds a run" in capsys.readouterr().err


def test_rounds_start_at_different_cells():
    items = list("abcdef")
    assert [rotated[0] for rotated in (run.rotated(items, i, 3) for i in range(3))] == ["a", "c", "e"]
    assert sorted(run.rotated(items, 1, 3)) == items


def test_the_documented_publication_makes_a_report_and_then_only_replaces_its_tables(controller):
    _, record, out = controller(lambda request: measured(*[trial(1.0)] * request["trials"]))
    into = out / "REPORT.md"
    report.main([str(out / "run.json"), "--into", str(into)])
    text = into.read_text()
    assert report.UNREVIEWED in text
    assert report.shown(text) == report.tables(record).strip()
    into.write_text(text.replace("# TITLE", "# Written by hand"))
    report.main([str(out / "run.json"), "--into", str(into)])
    assert into.read_text() == text.replace("# TITLE", "# Written by hand")


# --- The committed results ----------------------------------------------------


@pytest.mark.parametrize("path", sorted(RESULTS.glob("*/run.json")), ids=lambda path: path.parent.name)
def test_a_committed_report_shows_its_run_unchanged(path):
    record = json.loads(path.read_text())
    assert (record["status"], record["smoke"], record["harness"]["dirty"]) == ("complete", False, False)
    text = (path.parent / "REPORT.md").read_text()
    assert report.shown(text) == report.tables(record).strip()
    assert report.UNREVIEWED in text or (path.parent / "REVIEW.md").is_file()
    assert all(about["order_checked"] for about in record["datasets"].values())
    for cell, processes in record["cells"].items():
        expected_answer = record["references"][cell.split("/")[0]]["answer"]
        for process in processes:
            assert not run.wrong_answers(process, expected_answer)
            assert process["status"] != "measured" or len(process["trials"]) >= run.MIN_TRIALS
