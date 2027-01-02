"""The calibrated regression check of the cross-version benchmarks (``benchmarks/crossver``, #600).

Runs are made by hand, so that each rule is tried on the numbers it is about.
What the check says of real builds with known faults is in the committed
evidence, which the last tests read again.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import shutil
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


def noisy(make, runs=3, **walls):
    """Calibration runs whose largest deviation is 1.05, so that the limit of each timing is 1.1025."""
    walls = walls or {"again": 1.02, "placed": 1.05}
    return [read(make(started=i + 1, peaks={"placed": 1010}, **walls)) for i in range(runs)]


def limits(runs, placed=("placed",)):
    return regression.calibrate(runs, "base", "again", placed)


def check(run, calibration, candidate="new", placed=("placed",), **options):
    return regression.check(read(run), "base", "again", candidate, calibration, placed, **options)


def states(verdict):
    return {cell["metric"]: cell["state"] for cell in verdict["cells"]}


# --- Calibration --------------------------------------------------------------


def test_a_limit_covers_noise_and_placement_in_both_directions(make):
    cell = limits(noisy(make))["cells"]["equivalent"]["w"]["wall_s"]
    assert cell["limit"] == pytest.approx(1.05**2)
    assert [len(blocks) for blocks in (*cell["same_build"], *cell["placed"])] == [BLOCKS] * 6
    # A build that was faster by chance shows as much noise as one that was slower.
    faster = limits(noisy(make, again=1 / 1.2, placed=1.05))["cells"]["equivalent"]["w"]["wall_s"]
    assert faster["limit"] == pytest.approx(1.2**2)


def test_noise_of_one_binary_alone_gives_no_limit(make):
    """It cannot show what the addresses of the code do to a timing, which was up to 12% on #677."""
    runs = [read(make(started=i)) for i in range(3)]
    for cell in limits(runs, [])["cells"]["equivalent"]["w"].values():
        assert cell["limit"] is None and "placement" in cell["why"]
    verdict = check(make(new=3.0), runs, placed=[])
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("advisory", "advisory_only", 0)
    assert regression.exit_status(verdict) == 0
    assert verdict["cells"][0]["ratio"] == pytest.approx(3)  # Shown all the same.


def test_too_few_runs_give_no_limit(make):
    cells = limits(noisy(make, runs=2))["cells"]["equivalent"]["w"]
    assert {cell["limit"] for cell in cells.values()} == {None}


def test_a_metric_without_a_ratio_in_one_run_has_no_limit(make):
    runs = [make(started=i) for i in range(3)]
    for o in runs[1]["observations"]:
        if o["subject"] == "again":
            settle(o, status="wrong_result", reason="other rows")
    cells = limits([read(r) for r in runs])["cells"]["equivalent"]["w"]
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
        limits([read(r) for r in runs])


def other_data(run, dataset=None):
    """The same suite over other bytes, which its digest does not show."""
    datasets = run["suite"]["datasets"]
    datasets[dataset or next(iter(datasets))]["sha256"] = "9" * 64
    return run


def test_runs_over_other_data_are_no_calibration(make):
    runs = [make(started=i) for i in range(3)]
    other_data(runs[2])
    with pytest.raises(subjects.InvalidInput, match=r"not alike: dataset\.\w+ differs"):
        limits([read(r) for r in runs])


def test_the_base_is_not_a_placement_of_itself(make):
    with pytest.raises(subjects.InvalidInput, match="no placement of its own"):
        limits([read(make(started=i)) for i in range(3)], ["again"])


@pytest.mark.parametrize("label", LABELS)
def test_a_calibration_run_that_lost_an_observation_is_refused_and_not_just_without_a_limit(make, label):
    runs = [make(started=i) for i in range(3)]
    runs[1]["observations"] = [o for o in runs[1]["observations"] if (o["subject"], o["block"]) != (label, 2)]
    for refused in (limits, lambda runs: check(make(started=9), runs)):
        with pytest.raises(subjects.InvalidInput, match=f"calibration run 2: .*{label}, equivalent, w: block 2 was not observed"):
            refused([read(r) for r in runs])


def test_a_run_is_not_judged_by_its_own_noise(make):
    runs = [make(started=i) for i in range(3)]
    with pytest.raises(subjects.InvalidInput, match="one of the calibration runs"):
        check(runs[2], [read(r) for r in runs])


# --- The check ----------------------------------------------------------------


def test_a_neutral_run_passes_without_getting_faster(make):
    verdict = check(make(again=1.01, new=1.01), noisy(make))
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("pass", "no_regression", 3)
    assert set(states(verdict).values()) == {"ok"} and verdict["problems"] == []
    assert states(check(make(new=0.5), noisy(make)))["wall_s"] == "improved"


def test_a_slowdown_beyond_the_limit_fails_and_one_within_it_does_not(make):
    calibration = noisy(make)
    verdict = check(make(new=1.2), calibration)
    assert (verdict["verdict"], verdict["reason_code"]) == ("fail", "performance_regression")
    assert states(verdict) == {"wall_s": "performance_regression", "cpu_s": "performance_regression", "peak_rss_bytes": "ok"}
    assert regression.exit_status(verdict) == 1
    # 8% would fail the pilot's 5%. Here it is what placement alone can do.
    assert check(make(new=1.08), calibration)["verdict"] == "pass"


def test_a_larger_peak_fails_without_a_slowdown(make):
    verdict = check(make(peaks={"new": 2000}), noisy(make))
    assert verdict["reason_code"] == "performance_regression"
    assert states(verdict) == {"wall_s": "ok", "cpu_s": "ok", "peak_rss_bytes": "performance_regression"}
    assert [p["where"] for p in verdict["problems"]] == ["equivalent/w/peak_rss_bytes"]


def test_a_run_that_disagrees_with_itself_cannot_tell(make):
    """Neither a pass nor a regression: an idle machine has to decide."""
    calibration = noisy(make)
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
    verdict = check(run, noisy(make))
    assert verdict["reason_code"] == code and regression.exit_status(verdict) == 1
    # Without a limit an API the candidate lacks is advisory. A bad result is not.
    uncalibrated = check(run, noisy(make, runs=1))
    assert uncalibrated["reason_code"] == ("advisory_only" if status == "unsupported" else code)


def test_an_incomplete_candidate_is_not_a_pass(make):
    run = make()
    run["observations"] = [o for o in run["observations"] if (o["subject"], o["block"]) != ("new", 2)]
    assert check(run, noisy(make))["reason_code"] == "unvalidated_workload"


def test_a_calibrated_workload_cannot_go_missing(make):
    runs = [read(make(started=i, workloads=("w", "x"))) for i in range(3)]
    verdict = check(make(), runs)
    assert verdict["reason_code"] == "missing_workloads"
    assert [p["where"] for p in verdict["problems"]] == ["equivalent/x"]


@pytest.mark.parametrize("unmeasured", [range(1), range(1, BLOCKS), range(BLOCKS)], ids=["one", "all-but-one", "all"])
@pytest.mark.parametrize(
    "label, missing",
    [("new", ["the candidate"]), ("again", ["the base against itself"]), ("base", ["the candidate", "the base against itself"])],
)
@pytest.mark.parametrize("wall", [1.0, 1.5], ids=["neutral", "slow"])
def test_a_calibrated_metric_needs_every_block(make, label, missing, unmeasured, wall):
    """Too short for the clock in some blocks. What the others say is neither a pass nor a regression."""
    run = make(new=wall)
    for o in run["observations"]:
        if o["subject"] == label and o["block"] in unmeasured:
            o["samples"]["cpu_s"] = [0] * 2
    verdict = check(run, noisy(make))
    assert (verdict["verdict"], verdict["reason_code"], regression.exit_status(verdict)) == ("fail", "missing_metrics", 1)
    assert states(verdict)["cpu_s"] == "missing_metrics"
    [problem] = [p for p in verdict["problems"] if p["reason_code"] == "missing_metrics"]
    have = f"has a ratio in {BLOCKS - len(unmeasured)} of {BLOCKS} blocks"
    assert (problem["where"], problem["detail"]) == ("equivalent/w/cpu_s", "; ".join(f"{who} {have}" for who in missing))
    # The metrics that were measured are still judged, and one without a limit fails nothing.
    assert states(verdict)["wall_s"] == ("ok" if wall == 1 else "performance_regression")
    advisory = check(run, noisy(make, runs=1))
    assert (advisory["reason_code"], states(advisory)["cpu_s"]) == ("advisory_only", "advisory")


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
    verdict = check(run, noisy(make))
    assert (verdict["verdict"], verdict["reason_code"]) == ("invalid", "incompatible_inputs")
    assert verdict["cells"] == [] and why in verdict["problems"][0]["detail"]
    assert regression.exit_status(verdict) == 1


def leaves(value, path=()):
    """The place of every single value in a record."""
    if not isinstance(value, (dict, list)):
        return [path]
    return [leaf for name, inner in (value.items() if isinstance(value, dict) else enumerate(value)) for leaf in leaves(inner, (*path, name))]


def changed_at(run, path, unknown):
    """The run with another value at a place, or none there, or ``None`` if that is no run.

    Every subject changes alike, and every observation.
    """
    run = copy.deepcopy(run)
    parents = {"subjects": list(run["subjects"].values()), "observations": run["observations"]}.get(path[0], [run])
    *way, name = path if parents == [run] else path[1:]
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
    """Every value a run records, its answers included, changed in one run: a limit is used where ``compare`` gives a ratio, and only there.

    So whatever a comparison comes to require, both commands require too, and no list here says what that is.
    """
    first, second, third, run = (make(started=i, again=1.02, placed=1.05) for i in range(4))
    base, calibration = read(first), noisy(make)
    refused, without_peak, accepted = set(), set(), set()
    one_of_many = {"subjects": first["subjects"]["base"], "observations": first["observations"][0]}
    places = [(name, *rest) for name in first for rest in leaves(one_of_many.get(name, first[name]))]
    for path in places:
        for unknown in (False, True):
            changed = changed_at(run, path, unknown)
            if changed is None:
                continue
            others = [read(r) for r in (second, third)]
            mixed = ([*others, changed], [changed, *others])
            try:
                [row] = compare.compare(base, "base", changed, "base")["lanes"]["equivalent"]
            except record.IncompatibleRun as error:  # One wheel with two contents.
                with pytest.raises(record.IncompatibleRun, match=str(error)[:40]):
                    regression.check(changed, "base", "again", "new", calibration, ["placed"])
                for runs in mixed:
                    with pytest.raises(record.IncompatibleRun, match=str(error)[:40]):
                        limits(runs)
                continue
            verdict = regression.check(changed, "base", "again", "new", calibration, ["placed"])
            if row["candidate"]["status"] == compare.INVALID_RECORD:  # Not another run: its own record is not whole.
                assert verdict["verdict"] in ("invalid", "fail"), path
                for runs in mixed:
                    with pytest.raises(subjects.InvalidInput, match="calibration run [13]: "):
                        limits(runs)
            elif row["ratios"] is None:
                refused.add(path)
                assert (verdict["reason_code"], verdict["enforced"], verdict["cells"]) == ("incompatible_inputs", 0, []), path
                for runs in mixed:
                    with pytest.raises(subjects.InvalidInput, match="not alike"):
                        limits(runs)
            elif row["ratios"]["peak_rss_bytes"] is None:
                without_peak.add(path)
                assert verdict["reason_code"] == "incompatible_inputs", path
                assert states(verdict) == {"wall_s": "ok", "cpu_s": "ok", "peak_rss_bytes": "incompatible_inputs"}, path
                for runs in mixed:
                    cells = limits(runs)["cells"]["equivalent"]["w"]
                    assert [cells[m]["limit"] is None for m in regression.METRICS] == [False, False, True], path
                    assert "not alike: no peak RSS ratio: store" in cells["peak_rss_bytes"]["why"]
            else:
                accepted.add(path)
                assert (verdict["reason_code"], verdict["enforced"]) == ("no_regression", 3), path
                for runs in mixed:
                    assert all(cell["limit"] for cell in limits(runs)["cells"]["equivalent"]["w"].values()), path
    dependencies = {p for p in refused if p[:3] == ("subjects", "interpreter", "dependencies")}
    assert dependencies and refused >= {
        ("subjects", "interpreter", "python"), ("subjects", "interpreter", "implementation"), ("host", "kernel"), ("host", "cpu_model"),
        ("requirements_sha256",), ("suite", "datasets", "d", "sha256"), ("observations", "results", 0, "sha256"),
    }  # fmt: skip
    assert without_peak == {("host", "storage", "store", name) for name in ("filesystem", "block_bytes")}
    assert ("controller", "python") in accepted


def other_answer(run, workload="w"):
    """Every build gives another result, and the reference agrees with it, so the run does not contradict itself."""
    for o in run["observations"]:
        if o["workload"] == workload:
            for result in o.get("results", ()):
                result["sha256"] = "9" * 64
    return run


def other_rows(run):
    for o in other_answer(run)["observations"]:
        o["samples"]["rows"] = [n + 1 for n in o["samples"]["rows"]]
    return run


def other_verdict(run):
    """The very result that was right is now wrong."""
    for o in run["observations"]:
        o.update(status="wrong_result", reason="other rows")
        o["results"] = [{**r, "status": "wrong_result", "reason": "other rows"} for r in o["results"]]
    return run


@pytest.mark.parametrize(
    "tolerance, change, contradicts",
    [
        (None, other_answer, True),
        (None, other_rows, True),
        (None, other_verdict, True),
        # Results that differ within a tolerance can both be right, but never with another number of rows.
        (1e-9, other_answer, False),
        (1e-9, other_rows, True),
        (1e-9, other_verdict, True),
    ],
)
def test_answers_that_contradict_those_of_another_run_give_no_limit_and_meet_none(make, tolerance, change, contradicts):
    def made(started, changed=lambda run: run, **walls):
        run = make(started=started, **walls)
        run["suite"]["workloads"]["w"]["float_rel_tol"] = tolerance
        return read(changed(run))

    noise = {"again": 1.02, "placed": 1.05}
    runs = [made(i, **noise) for i in range(3)]
    changed = made(3, change)
    verdict = regression.check(changed, "base", "again", "new", runs, ["placed"])
    if not contradicts:
        assert (verdict["reason_code"], verdict["enforced"]) == ("no_regression", 3)
        assert limits([*runs[:2], made(4, change, **noise)])["cells"] == limits(runs)["cells"]
        return
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("invalid", "incompatible_inputs", 0)
    assert any("contradict each other" in p["detail"] for p in verdict["problems"]) and regression.exit_status(verdict) == 1
    for position in range(3):
        mixed = [*runs[:position], made(4, change, **noise), *runs[position + 1 :]]
        for refused in (limits, lambda runs: check(make(started=9), runs)):
            with pytest.raises(subjects.InvalidInput, match="not alike: they contradict each other"):
                refused(mixed)


def test_a_result_that_only_a_later_calibration_run_judged_counts_too(make):
    """Within a tolerance each run can have a result of its own, so the first one does not speak for all."""
    *runs, run = (make(started=i, again=1.02, placed=1.05) for i in range(4))
    for each in (*runs, run):
        each["suite"]["workloads"]["w"]["float_rel_tol"] = 1e-9
    other_answer(runs[2])
    other_verdict(other_answer(run))  # The last calibration run found this very result right.
    assert check(run, [read(r) for r in runs])["reason_code"] == "incompatible_inputs"


def test_a_peak_measured_on_an_unknown_store_is_advisory_and_the_timings_are_not(make):
    """The libraries can be on two filesystems, and a run from before storage was recorded knows none."""
    def unknown(run):
        run["host"]["storage"]["store"] = {"filesystem": None, "block_bytes": None}
        return run

    runs = [read(unknown(make(started=i, again=1.02, placed=1.05))) for i in range(3)]
    for run in (make(), unknown(make())):
        verdict = check(run, runs)
        assert (verdict["reason_code"], verdict["enforced"], states(verdict)["peak_rss_bytes"]) == ("no_regression", 2, "advisory")


def test_a_base_that_never_answered_is_an_invalid_baseline(make):
    """It has no interpreter to compare, and that is not what is wrong with the run."""
    run = make()
    for o in run["observations"]:
        if o["subject"] in ("base", "again"):
            settle(o, status="execution_failure", reason="died")
    for label in ("base", "again"):
        del run["subjects"][label]["interpreter"]
    assert check(run, noisy(make))["reason_code"] == "invalid_baseline"


def test_limits_of_other_data_judge_nothing(make):
    verdict = check(other_data(make()), noisy(make))
    assert (verdict["verdict"], verdict["reason_code"], verdict["cells"]) == ("invalid", "incompatible_inputs", [])
    assert [p["detail"].split(" differs")[0] for p in verdict["problems"]] == [f"dataset.{next(iter(make()['suite']['datasets']))}"]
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
    verdict = check(run, noisy(make))
    assert (verdict["reason_code"], verdict["enforced"]) == ("no_regression", 3)
    new = [cell for cell in verdict["cells"] if cell["workload"] == "x"]
    assert {(cell["state"], cell["why"]) for cell in new} == {("advisory", "it was not calibrated")} and len(new) == 3


def test_the_worst_problem_decides(make):
    run = make(new=3.0, workloads=("w", "x"))
    for o in run["observations"]:
        if (o["subject"], o["workload"]) == ("new", "x"):
            settle(o, status="wrong_result", reason="other rows")
    runs = [read(make(started=i, workloads=("w", "x"))) for i in range(3)]
    verdict = check(run, runs)
    assert verdict["reason_code"] == "correctness_failure"
    assert {p["reason_code"] for p in verdict["problems"]} == {"correctness_failure", "performance_regression"}


# --- Budgets ------------------------------------------------------------------

APPROVED = regression.read_policy()["budgets"]


def test_an_approved_budget_replaces_the_noise_limit_of_what_it_prices(make):
    calibration = noisy(make)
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
    verdict = check(run, noisy(make), budgets={"M4-rolling-sum": "w"}, approved=APPROVED)
    wall, cpu = verdict["cells"][:2]
    assert (wall["state"], wall["statistic"]) == (state, "ratio of the median times")
    assert (wall["ratio"], wall["paired_ratio"]) == (pytest.approx(of_medians), pytest.approx(paired))
    assert (cpu["statistic"], cpu["ratio"]) == ("median of the block ratios", pytest.approx(paired))
    assert f"{of_medians:.3f} (ratio of the median times; median of the block ratios: {paired:.3f})" in regression.render(verdict)


def test_noise_above_a_budget_cannot_resolve_it(make):
    calibration = noisy(make, again=1.02, placed=1.2)
    verdict = check(make(new=1.05), calibration, budgets={"M6-divide": "w"}, approved=APPROVED)
    assert states(verdict)["wall_s"] == "noisy_run"


@pytest.mark.parametrize("budgets, message", [({"20%": "w"}, "no approved budget"), ({"M5-integers": "other"}, "no workload")])
def test_only_approved_budgets_on_measured_workloads_are_taken(make, budgets, message):
    with pytest.raises(subjects.InvalidInput, match=message):
        check(make(), noisy(make), budgets=budgets, approved=APPROVED)


def test_the_policy_is_one_the_job_can_run():
    policy = regression.read_policy()
    assert all(1 < b["ratio"] < 5 and b["source"].startswith("Deliverable U") for b in APPROVED.values())
    assert all(len(b["commit"]) == 40 and b["promoted"] and b["reason"] for b in policy["baselines"])
    assert policy["calibration_runs"] >= regression.RULE["min_runs"] and policy["placements"]


# --- The commands -------------------------------------------------------------


@pytest.fixture
def files(make, tmp_path):
    paths = {}
    for name, run in {**{f"aa-{i}": make(started=i, again=1.02, placed=1.05) for i in range(3)}, "run": make(started=3)}.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_bytes(json.dumps(run).encode())
    return {**paths, "out": tmp_path / "out"}


NOISE = ["aa-0", "aa-1", "aa-2"]


def run_check(files, *more, candidate="new"):
    named = ["--base", "base", "--again", "again", "--candidate", candidate]
    given = ["--calibration", *(str(files[name]) for name in NOISE), "--placed", "placed", "--out", str(files["out"])]
    return cli.main(["check", str(files["run"]), *named, *given, *more])


def damage(files, name, change):
    files[name].write_bytes(change(files[name].read_bytes()))


def lose_an_observation(data):
    run = json.loads(data)
    return json.dumps({**run, "observations": run["observations"][1:]}).encode()


@pytest.mark.parametrize(
    "spoil",
    [
        lambda files: files["run"].unlink(),
        lambda files: damage(files, "run", lambda data: data[: len(data) // 2]),
        lambda files: files["aa-1"].unlink(),
        lambda files: damage(files, "aa-1", lambda data: data[: len(data) // 2]),
        lambda files: damage(files, "aa-1", lambda data: b"[]"),
        lambda files: damage(files, "aa-1", lose_an_observation),
        lambda files: files["aa-1"].write_bytes(files["aa-0"].read_bytes()),
        lambda files: files["run"].write_bytes(files["aa-0"].read_bytes()),
    ],
    ids=["no-run", "cut-run", "no-calibration", "cut-calibration", "not-a-run", "incomplete-calibration", "one-run-twice", "its-own-noise"],
)
def test_no_earlier_success_outlives_an_input_that_cannot_be_read(files, spoil):
    assert run_check(files) == 0
    assert json.loads((files["out"] / "verdict.json").read_text())["verdict"] == "pass"
    spoil(files)
    assert run_check(files) == 2
    verdict = json.loads((files["out"] / "verdict.json").read_text())
    assert (verdict["verdict"], verdict["reason_code"]) == ("invalid", "unreadable_input")
    assert "unreadable_input" in (files["out"] / "verdict.md").read_text()


def report_noise(files):
    runs = [str(files[name]) for name in NOISE]
    return cli.main(["calibrate", *runs, "--base", "base", "--again", "again", "--placed", "placed", "--out", str(files["run"].parent)])


def test_what_calibrate_wrote_is_a_report_that_no_verdict_reads(files):
    assert report_noise(files) == 0 and run_check(files) == 0
    verdict = (files["out"] / "verdict.json").read_bytes()
    report = files["run"].parent / "calibration.json"
    limits = {m: c["limit"] for m, c in json.loads(report.read_text())["cells"]["equivalent"]["w"].items()}
    assert {c["metric"]: c["limit"] for c in json.loads(verdict)["cells"]} == limits
    report.write_text("{}")
    assert run_check(files) == 0 and (files["out"] / "verdict.json").read_bytes() == verdict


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
    assert verdict["calibration"]["runs"] == [hashlib.sha256(files[name].read_bytes()).hexdigest() for name in NOISE]
    assert verdict["calibration"]["placed"] == [{"label": "placed", "wheel_sha256": "b" * 64}]
    assert verdict["candidate"]["wheel_sha256"] == "c" * 64


def test_a_calibration_is_not_overwritten(files):
    assert report_noise(files) == 0
    report = files["run"].parent / "calibration.json"
    before = report.read_bytes()
    assert report_noise(files) == 2
    assert report.read_bytes() == before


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


@pytest.mark.parametrize(
    "status, verdict",
    [
        (1, {"reason_code": "incompatible_inputs", "problems": [{"reason_code": "incompatible_inputs", "where": None}], "plans": None}),
        (2, regression.unreadable(ValueError("cut short"))),
    ],
    ids=["incompatible", "unreadable"],
)
def test_a_plan_control_without_plans_is_a_deviation_and_no_crash(status, verdict):
    found = regression_job.deviations(regression_job.BUILDS["plan"], status, verdict)
    assert found == [f"exit {status} with {verdict['reason_code']}", "no plans were compared"]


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


def test_every_wheel_that_is_measured_is_kept(tmp_path, monkeypatch):
    """The controls' too, which no build record names. The job's own steps run here, without building or measuring."""
    steps = workflow_steps(WORKFLOW)["regression"]
    [step] = [s for s in steps if "regression_job.py" in s.get("run", "")]
    [upload] = [s for s in steps if s.get("uses", "").startswith("actions/upload-artifact")]
    store, out = (tmp_path / re.search(rf'--{option} "\$RUNNER_TEMP/([^"]+)"', step["run"])[1] for option in ("store", "out"))
    built = {}

    def build(store, repo, resolved, log, rustflags=None):
        name = re.sub(r"\W+", "", f"{resolved['commit'][:8]}{rustflags or ''}")
        if name not in built:  # As the build records have it: a second build could give another wheel.
            built[name] = store.add_wheel(make_wheel(tmp_path / name / WHEEL, extensions=(f"seqframe_core.{name}.so",)))["wheel_sha256"]
        return {"commit": resolved["commit"], "wheel_sha256": built[name]}

    def command(arguments):
        """Of the commands of the job, only ``run``, up to where it would measure."""
        if "run" in arguments:
            given = [text for option, text in zip(arguments, arguments[1:], strict=False) if option == "--subject"]
            found = subjects.resolve_all(subjects.Store(store), tmp_path, given, print)
            path = Path(arguments[arguments.index("--out") + 1], "run.json")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"subjects": {s["label"]: s for s in found}}))
        return 0

    monkeypatch.setattr(subjects, "resolve_commit", lambda repo, kind, value: {"commit": "c" * 40 if value == "HEAD" else value})
    monkeypatch.setattr(subjects, "build", build)
    monkeypatch.setattr(cli, "main", command)
    monkeypatch.setattr(regression_job.Job, "check", lambda *_: (0, {}))
    monkeypatch.setattr(regression_job.Job, "judge_controls", lambda *_: [])
    options = {"candidate": "commit:HEAD", "base": None, "workload": None, "cpus": None}
    job = regression_job.Job(argparse.Namespace(out=out, store=store, repo=tmp_path, **options))
    job.build()
    runs = job.calibrate()
    job.judge(runs)
    job.controls(runs)

    # Pairs, since ``clean`` is the base in the run of another layout.
    measured = {(label, s["wheel_sha256"]) for path in out.rglob("run.json") for label, s in saved(path)["subjects"].items()}
    digests = {digest for _, digest in measured}
    assert {label for label, _ in measured} == {"base", "base-again", *job.placements, "candidate", *regression_job.BUILDS}
    assert len(digests) == 2 + len(job.placements) + len(regression_job.BUILDS)
    kept = [Path(path.replace("${{ runner.temp }}", str(tmp_path))) for path in upload["with"]["path"].splitlines()]
    wheels = [wheel for path in kept for wheel in path.rglob("*.whl")]
    assert {hashlib.sha256(wheel.read_bytes()).hexdigest() for wheel in wheels} == digests
    # And where ``run --like`` finds them, with the artifact's directory as the store.
    assert {wheel.parent for wheel in wheels} == {store / "wheels" / digest for digest in digests}


# --- The committed evidence ---------------------------------------------------


@pytest.fixture(scope="module")
def evidence(tmp_path_factory):
    """One whole job with its controls, and the case of #677, as they were measured."""
    directory = tmp_path_factory.mktemp("evidence")
    with tarfile.open(EVIDENCE / "evidence.tar.xz") as files:
        files.extractall(directory, filter="data")
    return directory


PLACED = {"job": ["placed-32", "placed-64"], "case-677": ["placed-32"]}


def saved(path):
    return json.loads(path.read_text())


def calibration_runs(evidence, name="job", change=None):
    """The three archived runs. ``change`` is made to the second."""
    runs = [saved(evidence / name / f"calibration-{i}" / "run.json") for i in (1, 2, 3)]
    if change:
        change(runs[1])
    return [read(run) for run in runs] if change else [record.Run((evidence / name / f"calibration-{i}" / "run.json").read_bytes()) for i in (1, 2, 3)]


def judged(evidence, change=lambda run: None, *, calibration=None, run="check", candidate="candidate"):
    """The archived check of the job with a change made to its run."""
    checked = saved(evidence / "job" / run / "run.json")
    change(checked)
    return regression.check(read(checked), "base", "base-again", candidate, calibration or calibration_runs(evidence), PLACED["job"])


@pytest.mark.parametrize("name", PLACED)
def test_the_committed_limits_and_verdict_follow_from_the_runs(evidence, name):
    root, runs = evidence / name, calibration_runs(evidence, name)
    calibration = regression.calibrate(runs, "base", "base-again", PLACED[name])
    assert json.loads(json.dumps(calibration)) == saved(root / "calibration.json")
    found = root / "check" / "diagnostics.json"
    verdict = regression.check(
        record.Run((root / "check" / "run.json").read_bytes()), "base", "base-again", "candidate", runs, PLACED[name],
        observed=diagnostics.read(found) if found.exists() else None,
    )  # fmt: skip
    assert json.loads(json.dumps(verdict)) == saved(root / "check" / "verdict.json")
    assert verdict["verdict"] == "pass" and verdict["enforced"] == 3 * len(runs[0]["plan"]["workloads"])
    for file, text in (("calibration.md", regression.render_calibration(calibration)), ("verdict.md", regression.render(verdict))):
        assert (EVIDENCE / name / file).read_text() == text


def test_the_committed_controls_are_judged_again_as_they_should_be(evidence, tmp_path):
    """By the job's own code, which makes the inputs of the controls and judges all of them, from the archived runs."""
    archived, out = evidence / "job" / "controls", tmp_path / "job"
    for name in ("run", "incompatible"):
        shutil.copytree(archived / name, out / "controls" / name)
    job = regression_job.Job(argparse.Namespace(out=out, store=tmp_path / "store", repo=tmp_path))
    job.policy = {**job.policy, "placements": [5, 6]}
    runs = [evidence / "job" / f"calibration-{i}" / "run.json" for i in (1, 2, 3)]
    rows = job.judge_controls(out / "controls" / "run" / "run.json", out / "controls" / "incompatible" / "run.json", runs)
    assert [row["control"] for row in rows] == [*regression_job.BUILDS, *regression_job.INPUTS]
    assert all(row["deviations"] == [] for row in rows)
    for row in rows:
        again, before = (saved(root / row["control"] / "verdict.json") for root in (out / "controls", archived))
        if row["reason_code"] == regression.UNREADABLE:  # It names a file by its path.
            del again["problems"], before["problems"]
        assert again == before
    for file in ("controls.json", "controls.md"):
        assert (out / "controls" / file).read_bytes() == (archived / file).read_bytes()
    assert (EVIDENCE / "job" / "controls.md").read_bytes() == (archived / "controls.md").read_bytes()


def another_kernel(run):
    run["host"]["kernel"] = "Linux 0.0"


def slow_crashes(run):
    """Every process of the slow build on ``group_sum`` failed, so none has samples."""
    for o in run["observations"]:
        if (o["subject"], o["workload"]) == ("slow", "group_sum"):
            for key in record.MEASURED.keys() - record.PLACE.keys():
                o.pop(key, None)
            o.update(status="execution_failure", reason="it crashed")


def clean_cannot_be_installed(run):
    clean, broken = (run["subjects"][label] for label in ("clean", "dependencies"))
    for key in clean.keys() - broken.keys():
        del clean[key]
    clean.update(status=broken["status"], reason=broken["reason"])
    run["observations"] = [o for o in run["observations"] if o["subject"] != "clean"]


@pytest.mark.parametrize(
    "change, observed, unexpected",
    [
        (another_kernel, True, {"plan": "exit 1 with incompatible_inputs; no plans were compared"}),
        (another_kernel, False, {"plan": "exit 2 with unreadable_input; no plans were compared"}),
        (slow_crashes, True, {"slow": "exit 1 with infra_failure", "unmeasured-blocks": "exit 1 with infra_failure"}),
        (clean_cannot_be_installed, True, {"clean": "exit 1 with infra_failure", "incomplete-run": "exit 1 with infra_failure"}),
    ],
    ids=["incompatible", "unreadable", "crashed", "not-installed"],
)
def test_controls_that_cannot_be_judged_still_end_in_a_report(evidence, tmp_path, monkeypatch, change, observed, unexpected):
    """The whole job on the archived runs, with a change to that of the controls. Only what builds and measures is left out."""
    archived, out = evidence / "job", tmp_path / "job"
    runs = [archived / f"calibration-{i}" / "run.json" for i in (1, 2, 3)]

    def controls(job, calibration):
        for name in ("run", "incompatible"):
            shutil.copytree(archived / "controls" / name, out / "controls" / name)
        path = out / "controls" / "run" / "run.json"
        run = saved(path)
        change(run)
        path.write_text(json.dumps(run))
        if observed:  # The diagnostics are of the changed run. Otherwise they are of another, which ``check`` cannot use.
            found = saved(path.with_name("diagnostics.json"))
            found["run_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            path.with_name("diagnostics.json").write_text(json.dumps(found))
        return job.judge_controls(path, out / "controls" / "incompatible" / "run.json", calibration)

    def judge(job, calibration):
        shutil.copytree(archived / "check", out / "check")
        shutil.copy(EVIDENCE / "job" / "verdict.md", out / "check")
        shutil.copy(EVIDENCE / "job" / "calibration.md", out)
        return 0

    for name, step in {"build": lambda job: out.mkdir(), "calibrate": lambda job: runs, "judge": judge, "controls": controls}.items():
        monkeypatch.setattr(regression_job.Job, name, step)
    assert regression_job.main(["--controls", "--out", str(out), "--store", str(tmp_path / "store")]) == 2

    rows = {row["control"]: row for row in saved(out / "controls" / "controls.json")}
    assert list(rows) == [*regression_job.BUILDS, *regression_job.INPUTS]
    summary = (out / "summary.md").read_text()
    assert summary.startswith("**Do not use this verdict.**") and (out / "controls" / "controls.md").read_text() in summary
    for name, why in unexpected.items():
        assert "; ".join(rows[name]["deviations"]).startswith(why)
        assert f"**no**: {why}" in summary and name in summary.splitlines()[0]


def lose_observations(run):
    run["observations"] = [o for o in run["observations"] if o["workload"] not in ("group_sum", "group_sum_10k")]


def lose_block(run):
    """Of a build that is compared with the base, and not of the base itself."""
    run["observations"] = [o for o in run["observations"] if (o["subject"], o["workload"], o["block"]) != ("placed-64", "group_sum", 3)]


def lose_workload(run):
    """A whole run of fewer workloads."""
    lose_observations(run)
    run["plan"]["workloads"] = [w for w in run["plan"]["workloads"] if not w.startswith("group_sum")]


@pytest.mark.parametrize(
    "lose, message",
    [(lose_observations, "calibration run 2: the run is not whole"), (lose_block, "block 3 was not observed"), (lose_workload, "different workloads")],
)
def test_a_damaged_calibration_cannot_pass_the_committed_slowdown(evidence, lose, message):
    def check(calibration):
        return judged(evidence, calibration=calibration, run="controls/run", candidate="slow")

    assert check(calibration_runs(evidence))["reason_code"] == "performance_regression"
    with pytest.raises(subjects.InvalidInput, match=message):
        check(calibration_runs(evidence, change=lose))


def other_python(run):
    for subject in run["subjects"].values():
        subject["interpreter"]["python"] = "3.13.99"


def other_store(run):
    run["host"]["storage"]["store"] = {"filesystem": "ext4", "block_bytes": 4096}


@pytest.mark.parametrize(
    "change, why, workloads",
    [
        (lambda run: other_data(run, "events-1m"), "dataset.events-1m differs", 6),
        (lambda run: other_data(run, "events-10k"), "dataset.events-10k differs", 6),
        (other_python, "interpreter.python differs", 0),
        (lambda run: other_answer(run, "filter_project"), "they contradict each other on the right answer", 1),
    ],
    ids=["large-data", "small-data", "python", "answer"],
)
def test_archived_runs_that_may_not_be_compared_give_no_limit_and_meet_none(evidence, change, why, workloads):
    """What each round of the review changed in one run. ``workloads`` says how many are named, if it is not all."""
    verdict = judged(evidence, change)
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("invalid", "incompatible_inputs", 0)
    [problem] = verdict["problems"]
    assert why in problem["detail"] and problem["detail"].count("equivalent/") == workloads
    mixed = calibration_runs(evidence, change=change)
    for refused in (lambda: regression.calibrate(mixed, "base", "base-again", PLACED["job"]), lambda: judged(evidence, calibration=mixed)):
        with pytest.raises(subjects.InvalidInput, match=f"not alike: .*{why}"):
            refused()


def test_another_store_costs_the_archived_runs_the_limits_of_peak_rss_alone(evidence):
    verdict = judged(evidence, other_store)
    assert (verdict["verdict"], verdict["reason_code"], verdict["enforced"]) == ("invalid", "incompatible_inputs", 24)
    assert {p["where"].split("/")[2] for p in verdict["problems"]} == {"peak_rss_bytes"}
    mixed = regression.calibrate(calibration_runs(evidence, change=other_store), "base", "base-again", PLACED["job"])
    cells = [cell for w in mixed["cells"]["equivalent"].values() for cell in w.items()]
    assert len(cells) == 36 and all((cell["limit"] is None) == (metric == "peak_rss_bytes") for metric, cell in cells)


@pytest.mark.parametrize("label, who", [("candidate", "the candidate"), ("base-again", "the base against itself")])
def test_the_archived_candidate_does_not_pass_on_one_block(evidence, label, who):
    def unmeasured(run):
        for o in run["observations"]:
            if (o["subject"], o["workload"]) == (label, "filter_project") and o["block"] > 0:
                o["samples"]["cpu_s"] = [0.0] * len(o["samples"]["cpu_s"])

    verdict = judged(evidence, unmeasured)
    assert (verdict["verdict"], verdict["reason_code"]) == ("fail", "missing_metrics")
    assert [(p["where"], p["detail"]) for p in verdict["problems"]] == [("equivalent/filter_project/cpu_s", f"{who} has a ratio in 1 of 4 blocks")]


def test_moving_the_same_source_slows_it_as_the_branch_of_677_was_slowed(evidence):
    """Why noise of one binary is not enough: the committed ratios of CPU time."""
    cell = saved(evidence / "case-677" / "calibration.json")["cells"]["equivalent"]["pattern_count"]["cpu_s"]
    same, placed = ([median(blocks) for blocks in cell[kind]] for kind in ("same_build", "placed"))
    assert max(abs(r - 1) for r in same) < 0.02 and min(placed) > 1.09
