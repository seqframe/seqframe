"""The tables of a run, and the check that a report shows them unchanged.

    python benchmarks/comparison/report.py RUN.json              # print them
    python benchmarks/comparison/report.py RUN.json --into REPORT.md

``--into`` replaces what stands between the two marker lines of the report, so
that no number of a table is typed by hand. A report that does not exist yet is
begun with those lines and the notice that its formulations are unreviewed.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from comparison import cells  # noqa: E402  (path set above)

BEGIN = "<!-- tables of run.json: begin (report.py --into writes them) -->"
END = "<!-- tables of run.json: end -->"
# Stands in every report until REVIEW.md beside it documents the review.
UNREVIEWED = (
    "**Not for publication.** Nobody outside the project has reviewed the engines' formulations, "
    "which #331 requires before a comparative claim is published. The tables are measurements for "
    "that review. Do not quote them as a comparison of the engines."
)
NEW = f"# TITLE\n\n{UNREVIEWED}\n\n{BEGIN}\n{END}\n"
NAMES = {"seqframe": "SeqFrame", "duckdb": "DuckDB", "polars": "Polars", "pandas": "pandas"}
OUTCOMES = {"memory_limit": "stopped: over the memory limit", "timeout": "stopped: over the time limit", "error": "failed"}


def summarize(processes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """One cell's numbers over all its processes; None when it did not finish."""
    if not processes or any(p["status"] != "measured" for p in processes):
        return None
    trials = [t for p in processes for t in p["trials"]]
    walls = [t["wall_s"] for t in trials]
    anonymous = [p["peak_anonymous_bytes"] for p in processes if p["peak_anonymous_bytes"]]
    resident = [t["peak_rss_bytes"] for t in trials if t["peak_rss_bytes"]]
    return {
        "median_s": statistics.median(walls),
        "min_s": min(walls),
        "max_s": max(walls),
        "process_medians_s": [statistics.median(t["wall_s"] for t in p["trials"]) for p in processes],
        "cpu_s": statistics.median(t["cpu_s"] for t in trials),
        "peak_rss_bytes": statistics.median(resident) if resident else None,
        "peak_anonymous_bytes": statistics.median(anonymous) if anonymous else None,
        "trials": len(trials),
        "contended": sum(p["contended"] for p in processes),
        "remeasured": sum(len(p["contended_attempts"]) for p in processes),
    }


def gib(value: float | None) -> str:
    return "n/a" if value is None else f"{value / 2**30:.2f}"


def tables(record: dict[str, Any]) -> str:
    """Markdown: a table per workload, its cells in the order of ``cells.py``. It ranks nothing."""
    if record["status"] != "complete":
        raise SystemExit(f"the run is {record['status']}, so its times mean nothing: {record.get('reason')}")
    lines = []
    if record["smoke"]:
        lines += ["**A smoke run of the harness. Its times are no evidence.**", ""]
    for workload in cells.WORKLOADS:
        found = {c: p for c, p in record["cells"].items() if c.split("/")[0] == workload.name}
        if not found:
            continue
        rows = record["datasets"][workload.dataset]["rows"]
        lines += [f"### {workload.title}", "", f"{workload.question} {rows:,} rows.", ""]
        lines += ["| Engine | Formulation | Median (s) | Min–max (s) | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |"]
        lines += ["|---|---|--:|--:|--:|--:|--:|"]
        numbers = {c: summarize(p) for c, p in found.items()}
        for cell, n in numbers.items():
            _, engine, variant = cell.split("/")
            if n is None:
                last = found[cell][-1]
                lines.append(f"| {NAMES[engine]} | {variant} | {OUTCOMES[last['status']]} | | | | {gib(last['peak_anonymous_bytes'])} |")
                continue
            mark = " †" if n["contended"] else ""
            lines.append(
                f"| {NAMES[engine]} | {variant}{mark} | {n['median_s']:.3f} | {n['min_s']:.3f}–{n['max_s']:.3f} "
                f"| {n['cpu_s']:.2f} | {gib(n['peak_rss_bytes'])} | {gib(n['peak_anonymous_bytes'])} |"
            )
        lines.append("")
        if any(n and n["contended"] for n in numbers.values()):
            lines += ["† Other processes were busy in every attempt of at least one of its processes.", ""]
    return "\n".join(lines)


def shown(report: str) -> str:
    """What a report holds between its markers."""
    if report.count(BEGIN) != 1 or report.count(END) != 1:
        raise SystemExit("the report needs each marker line once")
    return report.split(BEGIN)[1].split(END)[0].strip()


def insert(report: str, text: str) -> str:
    shown(report)
    return f"{report.split(BEGIN)[0]}{BEGIN}\n\n{text.strip()}\n\n{END}{report.split(END)[1]}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("--into", type=Path, metavar="REPORT.md")
    args = parser.parse_args(argv)
    text = tables(json.loads(args.run.read_text()))
    if args.into is None:
        print(text)
    else:
        args.into.write_text(insert(args.into.read_text() if args.into.exists() else NEW, text))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
