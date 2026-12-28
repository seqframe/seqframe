"""Exercise the evaluation report with solution output supplied on disk."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


def report(tmp_path, answers, results):
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(answers))
    for task, text in results.items():
        (tmp_path / f"{task}.json").write_text(text)
    checker = Path(__file__).with_name("check.py")
    run = subprocess.run(
        [sys.executable, checker, path, tmp_path, "--json"],
        check=False,  # A completed report with wrong or missing tasks exits 1.
        capture_output=True,
        text=True,
    )
    assert run.returncode == 1, run.stderr
    return {row["task"]: row for row in json.loads(run.stdout)}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[" * 2000,
        *[
            json.dumps([{"signals": value, "avg_return": 0.5}])
            for value in (True, [], {}, 10**400)
        ],
    ],
    ids=["empty", "deep", "bool", "list", "object", "large-int"],
)
def test_bad_output_does_not_stop_grading(tmp_path, text):
    later = [{"viewers": 2, "converted": 1}]
    rows = report(
        tmp_path,
        {
            "03-rebound": {"right": [{"signals": 1, "avg_return": 0.5}], "wrong": {}},
            "05-funnel": {"right": later, "wrong": {}},
        },
        {"03-rebound": text, "05-funnel": json.dumps(later)},
    )
    assert rows["03-rebound"]["status"] == "wrong"
    assert rows["05-funnel"]["status"] == "pass"


@pytest.mark.parametrize(
    "indices,cut_ties",
    [
        ([0, 1, 2], True),
        ([3, 1, 0], True),
        ([1, 2, 3], False),
        ([0, 1, 1], False),
    ],
)
def test_only_tied_days_can_be_cut(tmp_path, indices, cut_ties):
    days = [
        {"store": "A", "day": f"2026-03-0{i}", "revenue": revenue}
        for i, revenue in enumerate([90, 80, 70, 70], 1)
    ]
    task = "01-top-days"
    wrong = {"exactly-three": {"rows_per": "store", "rows": 3}}
    row = report(
        tmp_path,
        {task: {"right": days, "wrong": wrong}},
        {task: json.dumps([days[i] for i in indices])},
    )[task]
    assert row["status"] == "wrong"
    assert row["detail"].startswith("exactly-three:") == cut_ties


@pytest.mark.parametrize(
    ("recovered", "status"),
    [
        (["2026-03-02", None], "pass"),
        (["2026-03-02T00:00:00", None], "pass"),
        (["2026-03-02", "None"], "wrong"),
        ([None, None], "wrong"),
    ],
)
def test_dates_may_have_a_time_part_but_null_stays_null(tmp_path, recovered, status):
    task = "17-split-drawdown"
    row = {"max_drawdown": -0.5, "peak_day": "2026-01-02", "low_day": "2026-02-02"}
    want = [
        {"symbol": "A", **row, "recovered": "2026-03-02"},
        {"symbol": "B", **row, "recovered": None},
    ]
    got = [{**right, "recovered": day} for right, day in zip(want, recovered)]
    graded = report(tmp_path, {task: {"right": want, "wrong": {}}}, {task: json.dumps(got)})
    assert graded[task]["status"] == status
