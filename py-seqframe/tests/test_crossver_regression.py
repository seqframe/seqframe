"""The calibrated regression check of the cross-version benchmarks (``benchmarks/crossver``, #600).

Runs are made by hand, so that each rule is tried on the numbers it is about.
What the check says of real builds with known faults is in the committed
evidence, which the last tests read again.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import tarfile
import zipfile
from pathlib import Path
from statistics import median

import pytest

import seqframe

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

from crossver import cli, compare, diagnostics, faults, record, regression, regression_job, subjects

from .test_ci_concurrency import Expression, top_level_block
from .test_ci_rust_cache import workflow_steps
from .test_ci_timeouts import job_keys
from .test_crossver_benchmark import WHEEL, make_subject, make_wheel, observation, read, settle
from .test_crossver_benchmark import run as one_run  # noqa: F401  (the fixture)

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "benchmark-regression.yml"
EVIDENCE = BENCHMARKS / "crossver" / "results" / "regression"
BLOCKS = 4
LABELS = {"base": "a", "again": "a", "placed": "b", "new": "c"}


@pytest.fixture
def make(one_run):  # noqa: F811
    """A run of the base twice, another placement of it and a candidate, given each one's wall times by block."""

    def build(labels=LABELS, *, started=0, peaks=None, workloads=("w",), **walls):
        run = copy.deepcopy(one_run)
        run["started"] = f"2027-01-01T00:00:{started:02}+00:00"  # Runs are told apart by their bytes.
        run["plan"].update(blocks=BLOCKS, lanes=["equivalent"], workloads=list(workloads))
        declared = run["suite"]["workloads"]["w"]
        run["suite"]["workloads"] = {w: copy.deepcopy(declared) for w in workloads}
        run["subjects"] = {label: make_subject(label, digest) for label, digest in labels.items()}
        run["observations"] = []
        for block in range(BLOCKS):
            order = record.order(list(labels), block)
            for workload in workloads:
                for label in labels:
                    wall = walls.get(label, 1.0)
                    o = observation(label, "equivalent", block, wall[block] if isinstance(wall, (list, tuple)) else wall)
                    o.update(workload=workload, position=order.index(label))
                    o["samples"]["peak_rss_bytes"] = [(peaks or {}).get(label, 1000)] * 2
                    run["observations"].append(o)
        return run

    return build


def calibrated(make, runs=3, **walls):
    """A calibration whose largest deviation is 1.05, so that the limit of each timing is 1.1025."""
    walls = walls or {"again": 1.02, "placed": 1.05}
    made = [read(make(started=i, peaks={"placed": 1010}, **walls)) for i in range(runs)]
    return regression.calibrate(made, "base", "again", ["placed"])


def check(run, calibration, candidate="new", **options):
    return regression.check(read(run), "base", "again", candidate, calibration, "f" * 64, **options)


def states(verdict):
    return {cell["metric"]: cell["state"] for cell in verdict["cells"]}


# --- Calibration --------------------------------------------------------------


def test_a_limit_covers_noise_and_placement_in_both_directions(make):
    cell = calibrated(make)["cells"]["equivalent"]["w"]["wall_s"]
    assert cell["limit"] == pytest.approx(1.05**2)
    assert [len(blocks) for blocks in (*cell["same_build"], *cell["placed"])] == [BLOCKS] * 6
    # A build that was faster by chance shows as much noise as one that was slower.
    faster = calibrated(make, again=1 / 1.2, placed=1.05)["cells"]["equivalent"]["w"]["wall_s"]
    assert faster["limit"] == pytest.approx(1.2**2)


def test_noise_of_one_binary_alone_gives_no_limit(make):
    """It cannot show what the addresses of the code do to a timing, which was up to 12% on #677."""
    runs = [read(make(started=i)) for i in range(3)]
    calibration = regression.calibrate(runs, "base", "again", [])
    for cell in calibration["cells"]["equivalent"]["w"].values():
        assert cell["limit"] is None and "placement" in cell["why"]
    verdict = check(make(new=3.0), calibration)
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("advisory", "advisory_only", 0)
    assert regression.exit_status(verdict) == 0
    assert verdict["cells"][0]["ratio"] == pytest.approx(3)  # Shown all the same.


def test_too_few_runs_give_no_limit(make):
    cells = calibrated(make, runs=2)["cells"]["equivalent"]["w"]
    assert {cell["limit"] for cell in cells.values()} == {None}


def test_a_metric_without_a_ratio_in_one_run_has_no_limit(make):
    runs = [make(started=i) for i in range(3)]
    for o in runs[1]["observations"]:
        if o["subject"] == "again":
            settle(o, status="wrong_result", reason="other rows")
    cells = regression.calibrate([read(r) for r in runs], "base", "again", ["placed"])["cells"]["equivalent"]["w"]
    assert {cell["why"] for cell in cells.values()} == {"only 20 of 24 calibration blocks have a ratio"}


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda runs: runs[1]["host"].update(kernel="another"), "host.kernel differs"),
        (lambda runs: runs[1]["suite"].update(sha256="9" * 64), "suite digest differs"),
        (lambda runs: runs.append(runs[0]), "each one once"),
        (lambda runs: runs[1]["subjects"]["placed"].update(wheel_sha256="d" * 64, extension_sha256="d" * 64), "different builds"),
        (lambda runs: [r["subjects"]["again"].update(wheel_sha256="d" * 64, extension_sha256="d" * 64) for r in runs], "not noise"),
    ],
    ids=["kernel", "suite", "twice", "builds", "not-the-same-wheel"],
)
def test_runs_that_are_not_repetitions_are_no_calibration(make, change, message):
    runs = [make(started=i) for i in range(3)]
    change(runs)
    with pytest.raises(subjects.InvalidInput, match=message):
        regression.calibrate([read(r) for r in runs], "base", "again", ["placed"])


def other_data(run, dataset=None):
    """The same suite over other bytes, which its digest does not show."""
    datasets = run["suite"]["datasets"]
    datasets[dataset or next(iter(datasets))]["sha256"] = "9" * 64
    return run


def test_runs_over_other_data_are_no_calibration(make):
    runs = [make(started=i) for i in range(3)]
    other_data(runs[2])
    with pytest.raises(subjects.InvalidInput, match=r"not alike: w: dataset\.\w+ differs"):
        regression.calibrate([read(r) for r in runs], "base", "again", ["placed"])


def test_the_base_is_not_a_placement_of_itself(make):
    with pytest.raises(subjects.InvalidInput, match="no placement of its own"):
        regression.calibrate([read(make(started=i)) for i in range(3)], "base", "again", ["again"])


# --- The check ----------------------------------------------------------------


def test_a_neutral_run_passes_without_getting_faster(make):
    verdict = check(make(again=1.01, new=1.01), calibrated(make))
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("pass", "no_regression", 3)
    assert set(states(verdict).values()) == {"ok"} and verdict["problems"] == []
    assert states(check(make(new=0.5), calibrated(make)))["wall_s"] == "improved"


def test_a_slowdown_beyond_the_limit_fails_and_one_within_it_does_not(make):
    calibration = calibrated(make)
    verdict = check(make(new=1.2), calibration)
    assert (verdict["verdict"], verdict["reason_code"]) == ("fail", "performance_regression")
    assert states(verdict) == {"wall_s": "performance_regression", "cpu_s": "performance_regression", "peak_rss_bytes": "ok"}
    assert regression.exit_status(verdict) == 1
    # 8% would fail the pilot's 5%. Here it is what placement alone can do.
    assert check(make(new=1.08), calibration)["verdict"] == "pass"


def test_a_larger_peak_fails_without_a_slowdown(make):
    verdict = check(make(peaks={"new": 2000}), calibrated(make))
    assert verdict["reason_code"] == "performance_regression"
    assert states(verdict) == {"wall_s": "ok", "cpu_s": "ok", "peak_rss_bytes": "performance_regression"}
    assert [p["where"] for p in verdict["problems"]] == ["equivalent/w/peak_rss_bytes"]


def test_a_run_that_disagrees_with_itself_cannot_tell(make):
    """Neither a pass nor a regression: an idle machine has to decide."""
    calibration = calibrated(make)
    unsteady = check(make(new=[1.3, 1.3, 1.3, 0.9]), calibration)
    assert (unsteady["verdict"], unsteady["reason_code"]) == ("invalid", "noisy_run")
    busy = check(make(again=1.3), calibration)
    assert (busy["verdict"], busy["reason_code"]) == ("invalid", "noisy_run")
    assert regression.exit_status(busy) == 1


@pytest.mark.parametrize(
    "label, status, code",
    [
        ("new", "wrong_result", "correctness_failure"),
        ("new", "execution_failure", "infra_failure"),
        ("new", "unsupported", "unvalidated_workload"),
        ("base", "wrong_result", "invalid_baseline"),
        ("again", "execution_failure", "invalid_baseline"),
    ],
)
def test_a_bad_result_is_never_a_pass(make, label, status, code):
    run = make(new=0.5)
    for o in run["observations"]:
        if (o["subject"], o["block"]) == (label, 1) or (o["subject"] == label and status == "unsupported"):
            settle(o, status=status, reason="broken")
    verdict = check(run, calibrated(make))
    assert verdict["reason_code"] == code and regression.exit_status(verdict) == 1
    # Without a limit an API the candidate lacks is advisory. A bad result is not.
    uncalibrated = check(run, calibrated(make, runs=1))
    assert uncalibrated["reason_code"] == ("advisory_only" if status == "unsupported" else code)


def test_an_incomplete_candidate_is_not_a_pass(make):
    run = make()
    run["observations"] = [o for o in run["observations"] if (o["subject"], o["block"]) != ("new", 2)]
    assert check(run, calibrated(make))["reason_code"] == "unvalidated_workload"


def test_a_calibrated_workload_cannot_go_missing(make):
    runs = [read(make(started=i, workloads=("w", "x"))) for i in range(3)]
    calibration = regression.calibrate(runs, "base", "again", ["placed"])
    verdict = check(make(), calibration)
    assert verdict["reason_code"] == "missing_workloads"
    assert [p["where"] for p in verdict["problems"]] == ["equivalent/x"]


def test_a_calibrated_metric_cannot_go_missing(make):
    run = make()
    for o in run["observations"]:
        if o["subject"] == "new":
            o["samples"]["cpu_s"] = [0] * 2  # Too short for the clock, so there is no ratio to it.
    verdict = check(run, calibrated(make))
    assert verdict["reason_code"] == "missing_metrics"
    assert [p["where"] for p in verdict["problems"]] == ["equivalent/w/cpu_s"]


@pytest.mark.parametrize(
    "change, why",
    [
        (lambda run: run["host"].update(cpu_model="another"), "host.cpu_model"),
        (lambda run: run["host"].update(cpu_model=None), "host.cpu_model is not recorded"),
        (lambda run: run["plan"]["pin"].update(batch_size=1), "pinned batch_size"),
        (lambda run: [run["subjects"][s].update(wheel_sha256="d" * 64, extension_sha256="d" * 64) for s in ("base", "again")], "another build"),
    ],
    ids=["cpu", "unknown-cpu", "layout", "base"],
)
def test_limits_of_another_environment_judge_nothing(make, change, why):
    run = make(new=5.0)
    change(run)
    for o in run["observations"]:
        o["engine"]["batch_size"] = run["plan"]["pin"]["batch_size"]
    verdict = check(run, calibrated(make))
    assert (verdict["verdict"], verdict["reason_code"]) == ("invalid", "incompatible_inputs")
    assert verdict["cells"] == [] and why in verdict["problems"][0]["detail"]
    assert regression.exit_status(verdict) == 1


def leaves(value, path=()):
    """The place of every single value in a record."""
    if not isinstance(value, (dict, list)):
        return [path]
    return [leaf for name, inner in (value.items() if isinstance(value, dict) else enumerate(value)) for leaf in leaves(inner, (*path, name))]


def changed_at(run, path, unknown):
    """The run with another value at a place, or none there, or ``None`` if that is no run. Every subject changes alike."""
    run = copy.deepcopy(run)
    parents = [run["subjects"][label] for label in run["subjects"]] if path[0] == "subjects" else [run]
    *way, name = path[2:] if path[0] == "subjects" else path
    for parent in parents:
        for step in way:
            parent = parent[step]
        value = parent[name]
        parent[name] = (
            None if unknown or value is None
            else not value if isinstance(value, bool)
            else value + 1 if isinstance(value, (int, float))
            else "9" * len(value) if set(value) <= set("0123456789abcdef") and len(value) in (40, 64)
            else f"{value}x"
        )  # fmt: skip
    try:
        return read(run)
    except record.IncompatibleRun:
        return None


def test_limits_hold_between_the_runs_that_a_comparison_accepts_and_no_others(make):
    """Every value a run records, changed: where ``compare`` gives two runs no ratio, neither command uses a limit.

    So whatever a comparison comes to require, the calibration requires too, and no list here says what that is.
    """
    first, second, third, run = (make(started=i, again=1.02, placed=1.05) for i in range(4))
    base, calibration = read(first), calibrated(make)
    refused, without_peak = set(), set()
    places = [p for name in first if name != "observations" for p in leaves(first[name], (name,)) if name != "subjects" or p[1] == "base"]
    for path in places:
        for unknown in (False, True):
            changed = changed_at(run, path, unknown)
            if changed is None:
                continue
            try:
                [row] = compare.compare(base, "base", changed, "base")["lanes"]["equivalent"]
            except record.IncompatibleRun as error:  # One wheel with two contents.
                with pytest.raises(record.IncompatibleRun, match=str(error)[:40]):
                    regression.check(changed, "base", "again", "new", calibration, "f" * 64)
                with pytest.raises(record.IncompatibleRun, match=str(error)[:40]):
                    regression.calibrate([read(first), changed, read(second)], "base", "again", ["placed"])
                continue
            if row["ratios"] is not None and row["ratios"]["peak_rss_bytes"] is not None:
                continue
            verdict = regression.check(changed, "base", "again", "new", calibration, "f" * 64)
            if row["status"] == compare.INVALID_RECORD:  # Not another environment: the record contradicts itself.
                assert verdict["verdict"] in ("invalid", "fail"), path
                continue
            assert (verdict["verdict"], verdict["reason_code"]) == ("invalid", "incompatible_inputs"), path
            mixed = [read(r) for r in (second, third)]
            if row["ratios"] is None:
                refused.add(path)
                assert verdict["enforced"] == 0 and verdict["cells"] == [], path
                for runs in ([*mixed, changed], [changed, *mixed]):
                    with pytest.raises(subjects.InvalidInput, match="not alike"):
                        regression.calibrate(runs, "base", "again", ["placed"])
            else:
                without_peak.add(path)
                assert states(verdict) == {"wall_s": "ok", "cpu_s": "ok", "peak_rss_bytes": "incompatible_inputs"}, path
                for runs in ([*mixed, changed], [changed, *mixed]):
                    cells = regression.calibrate(runs, "base", "again", ["placed"])["cells"]["equivalent"]["w"]
                    assert [cells[m]["limit"] is None for m in regression.METRICS] == [False, False, True], path
                    assert "not alike: no peak RSS ratio: store" in cells["peak_rss_bytes"]["why"]
    names = {path[2:] if path[0] == "subjects" else path for path in refused}
    interpreter = [("interpreter", "python"), ("interpreter", "implementation"), *(p for p in names if p[:2] == ("interpreter", "dependencies"))]
    assert len(interpreter) > 2 and names >= {*interpreter, ("host", "kernel"), ("host", "cpu_model"), ("requirements_sha256",), ("plan", "trials")}
    assert without_peak == {("host", "storage", "store", name) for name in ("filesystem", "block_bytes")}


def test_a_peak_measured_on_an_unknown_store_is_advisory_and_the_timings_are_not(make):
    """The libraries can be on two filesystems, and a run from before storage was recorded knows none."""
    def unknown(run):
        run["host"]["storage"]["store"] = {"filesystem": None, "block_bytes": None}
        return run

    runs = [read(unknown(make(started=i, again=1.02, placed=1.05))) for i in range(3)]
    calibration = regression.calibrate(runs, "base", "again", ["placed"])
    for run in (make(), unknown(make())):
        verdict = check(run, calibration)
        assert (verdict["reason_code"], verdict["enforced"], states(verdict)["peak_rss_bytes"]) == ("no_regression", 2, "advisory")


def test_a_base_that_never_answered_is_an_invalid_baseline(make):
    """It has no interpreter to compare, and that is not what is wrong with the run."""
    run = make()
    for o in run["observations"]:
        if o["subject"] in ("base", "again"):
            settle(o, status="execution_failure", reason="died")
    for label in ("base", "again"):
        del run["subjects"][label]["interpreter"]
    assert check(run, calibrated(make))["reason_code"] == "invalid_baseline"


def test_limits_of_other_data_judge_nothing(make):
    verdict = check(other_data(make()), calibrated(make))
    assert (verdict["verdict"], verdict["reason_code"], verdict["cells"]) == ("invalid", "incompatible_inputs", [])
    assert [p["detail"].split(" differs")[0] for p in verdict["problems"]] == [f"w: dataset.{next(iter(make()['suite']['datasets']))}"]
    assert regression.exit_status(verdict) == 1


def test_a_workload_that_was_not_calibrated_is_advisory_whatever_it_reads(make):
    run = make(new=3.0, workloads=("w", "x"))
    suite = run["suite"]
    [name] = suite["datasets"]
    suite["datasets"]["more"] = {**suite["datasets"][name], "sha256": "9" * 64}
    suite["workloads"]["x"]["dataset"] = "more"
    for o in run["observations"]:
        if (o["subject"], o["workload"]) == ("new", "w"):
            o["samples"] = copy.deepcopy(next(b["samples"] for b in run["observations"] if b["subject"] == "base"))
    verdict = check(run, calibrated(make))
    assert (verdict["reason_code"], verdict["enforced"]) == ("no_regression", 3)
    new = [cell for cell in verdict["cells"] if cell["workload"] == "x"]
    assert {(cell["state"], cell["why"]) for cell in new} == {("advisory", "it was not calibrated")} and len(new) == 3


def test_the_worst_problem_decides(make):
    run = make(new=3.0, workloads=("w", "x"))
    for o in run["observations"]:
        if (o["subject"], o["workload"]) == ("new", "x"):
            settle(o, status="wrong_result", reason="other rows")
    runs = [read(make(started=i, workloads=("w", "x"))) for i in range(3)]
    verdict = check(run, regression.calibrate(runs, "base", "again", ["placed"]))
    assert verdict["reason_code"] == "correctness_failure"
    assert {p["reason_code"] for p in verdict["problems"]} == {"correctness_failure", "performance_regression"}


# --- Budgets ------------------------------------------------------------------

APPROVED = regression.read_policy()["budgets"]


def test_an_approved_budget_replaces_the_noise_limit_of_what_it_prices(make):
    calibration = calibrated(make)
    price = {"budgets": {"M4-rolling-sum": "w"}, "approved": APPROVED}
    within = check(make(new=[1.28] * BLOCKS), calibration, **price)
    # CPU time and memory have no budget, so their noise limits stay.
    assert states(within) == {"wall_s": "ok", "cpu_s": "performance_regression", "peak_rss_bytes": "ok"}
    beyond = check(make(new=1.35), calibration, **price)
    assert states(beyond)["wall_s"] == "budget_exceeded"
    assert beyond["budgets"]["M4-rolling-sum"]["ratio"] == 1.3


@pytest.mark.parametrize(
    "factors, of_medians, paired, state",
    [([1.0, 1.6, 1.1, 1.1], 1.35, 1.1, "budget_exceeded"), ([1.5, 1.0, 1.5, 1.5], 1.25, 1.5, "ok")],
    ids=["beyond", "within"],
)
def test_a_budget_is_held_against_the_ratio_of_the_median_times(make, factors, of_medians, paired, state):
    """As Deliverable U states them. The blocks differ in speed, so the median of their ratios is on the other side of 1.3."""
    base = [1.0, 2.0, 2.0, 4.0]
    run = make(base=base, again=base, new=[b * f for b, f in zip(base, factors, strict=True)])
    for o in run["observations"]:
        for name in ("wall_s", "cpu_s", "execute_s", "first_output_s"):
            o["samples"][name] = [o["samples"][name][0]] * 2
    verdict = check(run, calibrated(make), budgets={"M4-rolling-sum": "w"}, approved=APPROVED)
    wall, cpu = verdict["cells"][:2]
    assert (wall["state"], wall["statistic"]) == (state, "ratio of the median times")
    assert (wall["ratio"], wall["paired_ratio"]) == (pytest.approx(of_medians), pytest.approx(paired))
    assert (cpu["statistic"], cpu["ratio"]) == ("median of the block ratios", pytest.approx(paired))
    assert f"{of_medians:.3f} (ratio of the median times; median of the block ratios: {paired:.3f})" in regression.render(verdict)


def test_noise_above_a_budget_cannot_resolve_it(make):
    calibration = calibrated(make, again=1.02, placed=1.2)
    verdict = check(make(new=1.05), calibration, budgets={"M6-divide": "w"}, approved=APPROVED)
    assert states(verdict)["wall_s"] == "noisy_run"


@pytest.mark.parametrize("budgets, message", [({"20%": "w"}, "no approved budget"), ({"M5-integers": "other"}, "no workload")])
def test_only_approved_budgets_on_measured_workloads_are_taken(make, budgets, message):
    with pytest.raises(subjects.InvalidInput, match=message):
        check(make(), calibrated(make), budgets=budgets, approved=APPROVED)


def test_the_policy_is_one_the_job_can_run():
    policy = regression.read_policy()
    assert all(1 < b["ratio"] < 5 and b["source"].startswith("Deliverable U") for b in APPROVED.values())
    assert all(len(b["commit"]) == 40 and b["promoted"] and b["reason"] for b in policy["baselines"])
    assert policy["calibration_runs"] >= regression.RULE["min_runs"] and policy["placements"]


# --- The commands -------------------------------------------------------------


@pytest.fixture
def files(make, tmp_path):
    paths = {}
    for name, run in {**{f"aa-{i}": make(started=i, again=1.02, placed=1.05) for i in range(3)}, "run": make()}.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_bytes(json.dumps(run).encode())
    runs = [str(paths[f"aa-{i}"]) for i in range(3)]
    command = ["calibrate", *runs, "--base", "base", "--again", "again", "--placed", "placed", "--out", str(tmp_path)]
    assert cli.main(command) == 0
    return {**paths, "calibration": tmp_path / "calibration.json", "out": tmp_path / "out"}


def run_check(files, *more, candidate="new"):
    named = ["--base", "base", "--again", "again", "--candidate", candidate]
    given = ["--calibration", str(files["calibration"]), "--out", str(files["out"])]
    return cli.main(["check", str(files["run"]), *named, *given, *more])


def damage(files, name, change):
    files[name].write_bytes(change(files[name].read_bytes()))


@pytest.mark.parametrize(
    "spoil",
    [
        lambda files: files["run"].unlink(),
        lambda files: damage(files, "run", lambda data: data[: len(data) // 2]),
        lambda files: files["calibration"].unlink(),
        lambda files: damage(files, "calibration", lambda data: b"[]"),
        lambda files: damage(files, "calibration", lambda data: data.replace(b'"limit": 1.1', b'"limit": 9.1', 1)),
        lambda files: damage(files, "calibration", lambda data: data.replace(b'"power": 2', b'"power": 9')),
    ],
    ids=["no-run", "cut-run", "no-calibration", "not-a-calibration", "raised-limit", "another-rule"],
)
def test_no_earlier_success_outlives_an_input_that_cannot_be_read(files, spoil):
    assert run_check(files) == 0
    assert json.loads((files["out"] / "verdict.json").read_text())["verdict"] == "pass"
    spoil(files)
    assert run_check(files) == 2
    verdict = json.loads((files["out"] / "verdict.json").read_text())
    assert (verdict["verdict"], verdict["reason_code"]) == ("invalid", "unreadable_input")
    assert "unreadable_input" in (files["out"] / "verdict.md").read_text()


def test_a_calibration_that_lost_a_condition_enforces_no_limit_that_needs_it(files):
    whole = json.loads(files["calibration"].read_text())
    places = [path for path in leaves(whole["conditions"]) if path[0] != "dataset_cache"]
    assert len(places) > 20
    for *way, name in places:
        calibration = copy.deepcopy(whole)
        parent = calibration["conditions"]
        for step in way:
            parent = parent[step]
        parent[name] = None
        files["calibration"].write_text(json.dumps(calibration))
        assert run_check(files) != 0, (*way, name)
        problems = json.loads((files["out"] / "verdict.json").read_text())["problems"]
        assert {p["reason_code"] for p in problems} <= {"incompatible_inputs", "unreadable_input"} and problems


def test_bad_options_leave_no_success_either(files):
    assert run_check(files) == 0
    for more in (["--budget", "20%=w"], ["--budget", "M5-integers"], ["--diagnostics", str(files["run"])]):
        assert run_check(files, *more) == 2
        assert json.loads((files["out"] / "verdict.json").read_text())["reason_code"] == "unreadable_input"
    assert run_check(files, candidate="nobody") == 2


def test_a_verdict_names_what_it_was_made_from(files):
    assert run_check(files) == 0
    verdict = json.loads((files["out"] / "verdict.json").read_text())
    assert verdict["run_sha256"] == hashlib.sha256(files["run"].read_bytes()).hexdigest()
    assert verdict["calibration_sha256"] == hashlib.sha256(files["calibration"].read_bytes()).hexdigest()
    assert verdict["candidate"]["wheel_sha256"] == "c" * 64


def test_a_calibration_is_not_overwritten(files):
    before = files["calibration"].read_bytes()
    runs = [str(files[f"aa-{i}"]) for i in range(3)]
    assert cli.main(["calibrate", *runs, "--base", "base", "--again", "again", "--out", str(files["calibration"].parent)]) == 2
    assert files["calibration"].read_bytes() == before


# --- The builds of the controls -----------------------------------------------


@pytest.fixture
def control(monkeypatch):
    """Change this checkout's table class as the wheel of a control changes its own."""
    own = {name: getattr(seqframe.SeqFrame, name) for name in ("agg", "derive", "filter")}

    def change(name):
        for attribute, original in own.items():
            monkeypatch.setattr(seqframe.SeqFrame, attribute, original)  # Also what puts them back in the end.
        exec(faults.CONTROLS[name].decode(), {"SeqFrame": seqframe.SeqFrame})

    return change


EVENTS = {"id": [0, 1, 2], "value": [450, 501, 900], "category": ["A", "B", "A"]}


def test_each_control_changes_one_thing(control):
    def answers():
        t = seqframe.SeqFrame.from_dict(EVENTS)
        kept = t.filter(lambda r: r.value > 500).select("id", "value").to_dicts()
        total = t.agg(by=lambda r: r.category, total=lambda g: g.value.sum()).sort("category").to_dicts()
        return kept, total, t.assume_sorted("id").derive(previous=lambda r: r.value.shift(1)).to_dicts()

    def plan():
        t = seqframe.SeqFrame.from_dict(EVENTS).filter(lambda r: r.value > 500)
        return t._explain_pipeline()["physical_plan"]

    right, planned = answers(), plan()
    for name in ("clean", "slow", "memory", "plan"):
        control(name)
        assert answers() == right, name
        assert (plan() != planned) == (name == "plan")
    control("wrong")
    wrong = answers()
    assert wrong[0] != right[0] and wrong[1:] == right[1:]
    # The worker's first query is on a table without the suite's columns.
    for name in ("plan", "wrong"):
        control(name)
        assert len(seqframe.SeqFrame.from_dict({"x": [1, 2]}).filter(lambda r: r.x > 1)) == 1


def test_the_wheel_of_every_control_installs(tmp_path):
    good = make_wheel(tmp_path / WHEEL)
    paths = faults.controls(good, tmp_path / "controls")
    assert set(paths) | {"dependencies"} == set(regression_job.BUILDS)
    assert len({subjects.read_wheel(p)["wheel_sha256"] for p in (good, *paths.values())}) == len(paths) + 1
    with zipfile.ZipFile(paths["slow"]) as wheel:
        compile(wheel.read("seqframe/__init__.py"), "slow", "exec")


def test_a_control_that_is_judged_otherwise_is_noticed():
    slow = regression_job.BUILDS["slow"]

    def verdict(*places, code="performance_regression"):
        return {"reason_code": code, "problems": [{"reason_code": code, "where": f"equivalent/{p}"} for p in places], "plans": None}

    right = ("group_sum/wall_s", "group_sum/cpu_s", "group_sum_10k/wall_s", "group_sum_10k/cpu_s")
    assert regression_job.deviations(slow, 1, verdict(*right)) == []
    assert regression_job.deviations(slow, 0, verdict(code="no_regression"))
    assert regression_job.deviations(slow, 1, verdict(*right[1:])) == ["*/group_sum/wall_s is not named"]
    assert regression_job.deviations(slow, 1, verdict(*right, "sort_tail/wall_s")) == ["equivalent/sort_tail/wall_s regressed too"]
    plan = regression_job.BUILDS["plan"]
    for rows in ([], [("filter_project", "plan_changed"), ("sort_tail", "plan_changed")]):
        plans = [{"workload": w, "status": s} for w, s in rows]
        assert regression_job.deviations(plan, 0, {"reason_code": "no_regression", "problems": [], "plans": plans})


@pytest.fixture
def job(tmp_path, monkeypatch, capsys):
    """Run the job up to its first build, which is where hours of work would start."""

    def build(*args):
        raise subjects.InvalidInput("the builds have started")

    monkeypatch.setattr(subjects, "resolve_commit", build)

    def run(*options):
        status = regression_job.main(["--out", str(tmp_path / "out"), "--store", str(tmp_path / "store"), *options])
        assert not (tmp_path / "out").exists()
        return status, capsys.readouterr().err

    return run


@pytest.mark.parametrize(
    "workloads, missing",
    [(["pattern_count"], regression_job.JUDGED_ON), (["group_sum*", "window_lag*", "filter_project"], ["filter_project_10k"])],
    ids=["none", "all-but-one"],
)
def test_controls_without_their_workloads_are_refused_before_the_builds(job, workloads, missing):
    status, said = job("--controls", *(text for w in workloads for text in ("--workload", w)))
    assert status == 2 and "the builds have started" not in said
    assert f"--controls also needs the workloads {', '.join(missing)};" in said


@pytest.mark.parametrize(
    "options",
    [
        ["--controls"],
        ["--workload", "pattern_count"],
        ["--controls", "--workload", "group_sum*", "--workload", "window_lag*", "--workload", "filter_project*"],
    ],
    ids=["all-workloads", "no-controls", "enough"],
)
def test_other_selections_of_workloads_are_taken(job, options):
    assert job(*options) == (2, "error: the builds have started\n")


# --- The builds with another placement ----------------------------------------


def test_a_build_with_flags_never_passes_for_the_commits_own(tmp_path, monkeypatch):
    store, seen = subjects.Store(tmp_path / "store"), []
    source = tmp_path / "source"
    source.mkdir()
    (source / "Cargo.toml").write_text("[profile.release]\n")
    resolved = {"commit": "c" * 40, "tree": "d" * 40}

    def run(command, **options):
        if "maturin" in command:
            flags = options["env"].get("RUSTFLAGS")
            seen.append(flags)
            make_wheel(Path(command[-1]) / WHEEL, extensions=("seqframe_core.moved.so" if flags else "seqframe_core.abi3.so",))
        return "stated"

    monkeypatch.setattr(subjects, "run", run)
    monkeypatch.setenv("RUSTFLAGS", "-Ctarget-cpu=native")  # The caller's are dropped, as ever.
    monkeypatch.setenv("CARGO_HOME", str(tmp_path / "home"))
    builds = [subjects.build_export(store, source, tmp_path / f"out-{i}", resolved, print, f) for i, f in enumerate((None, "-C x=5", "-C x=5"))]
    assert seen == [None, "-C x=5"] and builds[1] == builds[2]
    assert store.build_of(builds[0]["wheel_sha256"])["commit"] == "c" * 40
    assert store.build_of(builds[1]["wheel_sha256"]) is None
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "config.toml").write_text('[build]\nrustflags = ["-Ctarget-cpu=native"]\n')
    with pytest.raises(subjects.InvalidInput, match="sets rustflags"):
        subjects.build_export(store, source, tmp_path / "out-3", resolved, print, "-C x=5")


# --- The workflow -------------------------------------------------------------


def test_no_pull_request_or_push_runs_the_timings():
    assert set(top_level_block(WORKFLOW, "on")) == {"schedule", "workflow_dispatch"}
    assert top_level_block(WORKFLOW, "permissions") == {"contents": "read"}
    assert top_level_block(WORKFLOW, "concurrency") == {"group": "benchmark-regression", "cancel-in-progress": "false"}


def test_the_noise_is_measured_by_the_job_that_uses_it():
    jobs = job_keys(WORKFLOW)
    assert list(jobs) == ["regression"] and 0 < int(jobs["regression"]["timeout-minutes"]) < 360
    steps = workflow_steps(WORKFLOW)["regression"]
    assert not any("continue-on-error" in step or "cache" in step.get("uses", "") for step in steps)
    [step] = [s for s in steps if "regression_job.py" in s.get("run", "")]
    assert "${{" not in step["run"]  # Inputs reach the shell as variables and never as code.


@pytest.mark.parametrize(
    "event, inputs, candidate, controls",
    [("schedule", {}, "HEAD", True), ("workflow_dispatch", {"candidate": "v1", "controls": False}, "v1", False)],
)
def test_a_scheduled_run_checks_the_latest_commit_with_controls(event, inputs, candidate, controls):
    [step] = [s for s in workflow_steps(WORKFLOW)["regression"] if "regression_job.py" in s.get("run", "")]
    context = {"github": {"event_name": event}, "inputs": inputs}
    values = {k: Expression(v.removeprefix("${{").removesuffix("}}"), context).evaluate() for k, v in step["env"].items()}
    assert values["CANDIDATE"] == candidate and values["CONTROLS"] is controls


def test_what_was_measured_is_kept_when_the_check_fails():
    steps = workflow_steps(WORKFLOW)["regression"]
    [upload] = [s for s in steps if s.get("uses", "").startswith("actions/upload-artifact")]
    assert upload["if"] == "${{ !cancelled() }}"
    assert upload["with"]["retention-days"] == "90"
    assert "github.run_attempt" in upload["with"]["name"]


# --- The committed evidence ---------------------------------------------------


@pytest.fixture(scope="module")
def evidence(tmp_path_factory):
    """One whole job with its controls, and the case of #677, as they were measured."""
    directory = tmp_path_factory.mktemp("evidence")
    with tarfile.open(EVIDENCE / "evidence.tar.xz") as files:
        files.extractall(directory, filter="data")
    return directory


@pytest.mark.parametrize("name, placed", [("job", ["placed-32", "placed-64"]), ("case-677", ["placed-32"])])
def test_the_committed_limits_and_verdict_follow_from_the_runs(evidence, name, placed):
    root = evidence / name
    runs = [record.Run((root / f"calibration-{i}" / "run.json").read_bytes()) for i in (1, 2, 3)]
    calibration, digest = regression.read_calibration(root / "calibration.json")
    assert json.loads(json.dumps(regression.calibrate(runs, "base", "base-again", placed))) == calibration
    found = root / "check" / "diagnostics.json"
    verdict = regression.check(
        record.Run((root / "check" / "run.json").read_bytes()), "base", "base-again", "candidate", calibration, digest,
        observed=diagnostics.read(found) if found.exists() else None,
    )  # fmt: skip
    assert json.loads(json.dumps(verdict)) == json.loads((root / "check" / "verdict.json").read_text())
    assert verdict["verdict"] == "pass" and verdict["enforced"] == 3 * len(runs[0]["plan"]["workloads"])
    for file, text in (("calibration.md", regression.render_calibration(calibration)), ("verdict.md", regression.render(verdict))):
        assert (EVIDENCE / name / file).read_text() == text


def test_the_committed_controls_were_judged_as_they_should_be(evidence):
    root = evidence / "job" / "controls"
    rows = json.loads((root / "controls.json").read_text())
    expected = {**regression_job.BUILDS, **regression_job.INPUTS}
    assert [row["control"] for row in rows] == list(expected)
    calibration, digest = regression.read_calibration(evidence / "job" / "calibration.json")
    run, observed = record.Run((root / "run" / "run.json").read_bytes()), diagnostics.read(root / "run" / "diagnostics.json")
    for row in rows:
        name = row["control"]
        verdict = json.loads((root / name / "verdict.json").read_text())
        assert regression_job.deviations(expected[name], row["exit"], verdict) == [] == row["deviations"]
        assert regression.exit_status(verdict) == row["exit"]
        if name in regression_job.BUILDS:
            again = regression.check(run, "base", "base-again", name, calibration, digest, observed=observed)
            assert json.loads(json.dumps(again)) == verdict
    assert (EVIDENCE / "job" / "controls.md").read_text() == regression_job.render_controls(rows)


def lose_workload(calibration):
    for workload in ("group_sum", "group_sum_10k"):
        del calibration["cells"]["equivalent"][workload]


def lose_lane(calibration):
    calibration["conditions"]["lanes"]["defaults"] = {}


def lose_declaration(calibration):
    del calibration["conditions"]["workloads"]["group_sum"]


def lose_interpreter(calibration):
    calibration["conditions"]["interpreter"] = None


def lose_block(calibration):
    """Not the one that the limit follows from, which would show in the limit."""
    blocks = calibration["cells"]["equivalent"]["group_sum"]["wall_s"]["same_build"][0]
    blocks.remove(min(blocks, key=lambda r: abs(r - 1)))


def lose_blocks_of_a_run(calibration):
    calibration["cells"]["equivalent"]["group_sum"]["wall_s"]["same_build"][0].clear()


def repeat_block(calibration):
    first, second, *_ = calibration["cells"]["equivalent"]["group_sum"]["wall_s"]["same_build"]
    first.append(second.pop())


@pytest.mark.parametrize("lose", [lose_workload, lose_lane, lose_declaration, lose_interpreter, lose_block, lose_blocks_of_a_run, repeat_block])
def test_a_damaged_calibration_cannot_pass_the_committed_slowdown(evidence, tmp_path, lose):
    run, given = evidence / "job" / "controls" / "run" / "run.json", tmp_path / "calibration.json"
    named = ["--base", "base", "--again", "base-again", "--candidate", "slow", "--calibration", str(given), "--out", str(tmp_path)]
    calibration = json.loads((evidence / "job" / "calibration.json").read_text())

    def reason_code():
        given.write_text(json.dumps(calibration))
        return cli.main(["check", str(run), *named]), json.loads((tmp_path / "verdict.json").read_text())["reason_code"]

    assert reason_code() == (1, "performance_regression")
    lose(calibration)
    assert reason_code() == (2, "unreadable_input")


@pytest.mark.parametrize("dataset, workloads", [("events-1m", 6), ("events-10k", 6)])
def test_the_committed_candidate_over_other_data_is_not_judged(evidence, dataset, workloads):
    calibration, digest = regression.read_calibration(evidence / "job" / "calibration.json")
    run = other_data(json.loads((evidence / "job" / "check" / "run.json").read_text()), dataset)
    verdict = regression.check(read(run), "base", "base-again", "candidate", calibration, digest)
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("invalid", "incompatible_inputs", 0)
    assert len(verdict["problems"]) == workloads and all(f"dataset.{dataset} differs" in p["detail"] for p in verdict["problems"])


def other_python(run):
    for subject in run["subjects"].values():
        subject["interpreter"]["python"] = "3.13.99"


def other_store(run):
    run["host"]["storage"]["store"] = {"filesystem": "ext4", "block_bytes": 4096}


def test_the_committed_candidate_on_another_python_or_store_does_not_pass(evidence):
    calibration, digest = regression.read_calibration(evidence / "job" / "calibration.json")
    for change, judged, where in ((other_python, 0, {None}), (other_store, 24, {"peak_rss_bytes"})):
        run = json.loads((evidence / "job" / "check" / "run.json").read_text())
        change(run)
        verdict = regression.check(read(run), "base", "base-again", "candidate", calibration, digest)
        assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("invalid", "incompatible_inputs", judged)
        assert {p["where"] and p["where"].split("/")[2] for p in verdict["problems"]} == where


def test_the_committed_calibration_runs_cannot_be_mixed_with_those_of_another_python_or_store(evidence):
    def calibrate(change):
        runs = [json.loads((evidence / "job" / f"calibration-{i}" / "run.json").read_text()) for i in (1, 2, 3)]
        change(runs[1])
        return regression.calibrate([read(r) for r in runs], "base", "base-again", ["placed-32", "placed-64"])

    with pytest.raises(subjects.InvalidInput, match="interpreter.python differs"):
        calibrate(other_python)
    cells = [cell for w in calibrate(other_store)["cells"]["equivalent"].values() for cell in w.items()]
    assert len(cells) == 36 and all((cell["limit"] is None) == (metric == "peak_rss_bytes") for metric, cell in cells)


def test_moving_the_same_source_slows_it_as_the_branch_of_677_was_slowed(evidence):
    """Why noise of one binary is not enough: the committed ratios of CPU time."""
    calibration, _ = regression.read_calibration(evidence / "case-677" / "calibration.json")
    cell = calibration["cells"]["equivalent"]["pattern_count"]["cpu_s"]
    same, placed = ([median(blocks) for blocks in cell[kind]] for kind in ("same_build", "placed"))
    assert max(abs(r - 1) for r in same) < 0.02 and min(placed) > 1.09
