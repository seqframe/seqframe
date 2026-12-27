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
