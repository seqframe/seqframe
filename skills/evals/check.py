"""Compare results with the answers: python check.py ANSWERS.json RESULTS_DIR [--json]

RESULTS_DIR holds one <task id>.json per task, as written through run.py. Prints one line per task.
A wrong result that equals the outcome of a known mistake is reported by that mistake's name.
"""
import json
import math
import pathlib
import sys

FLOAT = 1e-6  # absolute and relative; no answer depends on more digits


def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool) or isinstance(a, str) or isinstance(b, str) or None in (a, b):
        return a == b
    return math.isclose(a, b, rel_tol=FLOAT, abs_tol=FLOAT)


def problem(task, got, want):
    """Say how two results differ, or return None. Row order and extra columns do not matter."""
    if not isinstance(got, list) or not all(isinstance(row, dict) for row in got):
        return "not a list of row objects"
    missing = [c for c in task["columns"] if any(c not in row for row in got)]
    if missing:
        return f"missing columns {missing}"
    if len(got) != len(want):
        return f"{len(got)} rows, expected {len(want)}"
    order = lambda row: [str(row[c])[:10] if c in ("day", "bottom") else str(row[c]) for c in task["key"]]
    for mine, right in zip(sorted(got, key=order), sorted(want, key=order)):
        for column in task["columns"]:
            a, b = mine[column], right[column]
            if column in ("day", "bottom"):  # a date may be written with a time part
                a, b = str(a)[:10], str(b)[:10]
            if not same(a, b):
                return f"{column} = {a}, expected {b}, at {order(right)}"
    return None


def main():
    answers = json.loads(pathlib.Path(sys.argv[1]).read_text())
    results = pathlib.Path(sys.argv[2])
    report = []
    for task in json.loads((pathlib.Path(__file__).parent / "tasks.json").read_text()):
        path, stats = results / f"{task['id']}.json", results / f"{task['id']}.json.stats.json"
        line = {"task": task["id"], "status": "pass", "detail": ""}
        line.update(json.loads(stats.read_text()) if stats.exists() else {})
        if line.get("error"):
            line.update(status="error", detail=line["error"])
        elif not path.exists():
            line.update(status="missing")
        else:
            got, answer = json.loads(path.read_text()), answers[task["id"]]
            why = problem(task, got, answer["right"])
            if why:
                known = [name for name, wrong in answer["wrong"].items() if not problem(task, got, wrong)]
                line.update(status="wrong", detail=f"{known[0]}: {task['traps'][known[0]]}" if known else why)
        report.append(line)
    if "--json" in sys.argv:
        print(json.dumps(report, indent=1))
    else:
        for line in report:
            print(f"{line['task']:20} {line['status']:8} executions={line.get('executions', '-')} {line['detail'][:150]}")
        print(f"{sum(line['status'] == 'pass' for line in report)} of {len(report)} pass")
    sys.exit(any(line["status"] != "pass" for line in report))


if __name__ == "__main__":
    main()
