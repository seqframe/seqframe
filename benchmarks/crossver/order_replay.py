"""Measure again what docs/BENCHMARK_ORDERING.md or docs/BENCHMARK_BOUNDARIES.md reports, or judge a change against it.

    python benchmarks/crossver/order_replay.py RUN... --subject main=commit:SHA --subject candidate=commit:SHA --out DIR
    python benchmarks/crossver/order_replay.py --issue 646 --subject ... --out DIR
    python benchmarks/crossver/order_replay.py --suite boundaries --issue 557 --subject ... --out DIR

``ordering_runs.json`` (#669) and ``boundary_runs.json`` (#602) hold the exact workloads, pins and repetitions of every
run of those pages, the issues each one is evidence for, and the digests of the files it gave. For each run this makes
``DIR/RUN`` with the run, its diagnostics and the first subject's matrix or report. The plan is fixed; only ``--cpus`` can be another host's, or ``none``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [entry for entry in sys.path if entry != here]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from crossver import boundary_report, cli, order_matrix
else:
    from . import boundary_report, cli, order_matrix

RECORDED: dict[str, Any] = json.loads(Path(__file__).with_name("ordering_runs.json").read_text())
BOUNDARIES: dict[str, Any] = json.loads(Path(__file__).with_name("boundary_runs.json").read_text())
# What each suite's runs are recorded in, what reads a run and its diagnostics, and the name of the file that gives.
SUITES: dict[str, tuple[dict[str, Any], Any, str]] = {
    "ordering": (RECORDED, order_matrix, "matrix.md"),
    "boundaries": (BOUNDARIES, boundary_report, "report.md"),
}


def options(suite: str, name: str, cpus: str) -> list[str]:
    """The options of ``cli.py run`` that make the plan of a recorded run, on ``cpus`` unless they are ``none``."""
    recorded = SUITES[suite][0]
    run = recorded["runs"][name]
    counts = ("target_partitions", "batch_size", "blocks", "warmups", "trials")
    return [
        *("--suite", suite, "--lane", recorded["lane"]),
        *(() if cpus == "none" else ("--cpus", cpus)),
        *(text for key in counts for text in (f"--{key.replace('_', '-')}", str(run[key]))),
        *(text for workload in run["workloads"] for text in ("--workload", workload)),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="*", metavar="RUN", help="; ".join(f"{n}: {', '.join(s[0]['runs'])}" for n, s in SUITES.items()))
    parser.add_argument("--suite", choices=SUITES, default="ordering")
    parser.add_argument("--issue", type=int, help="every run that is evidence for this issue")
    parser.add_argument("--subject", action="append", required=True, metavar="LABEL=KIND:VALUE")
    parser.add_argument("--cpus", help="'none' pins no CPU (default: those of the recorded runs)")
    parser.add_argument("--out", type=Path, required=True, help="a directory without one of the runs")
    parser.add_argument("--store", type=Path, default=cli.default_store(), help="as for cli.py")
    parser.add_argument("--repo", type=Path, default=cli.REPO, help="as for cli.py")
    cli.data_arguments(parser)
    parser.set_defaults(timeout=None)
    args = parser.parse_args(argv)
    recorded, reader, written = SUITES[args.suite]
    cpus, seconds = args.cpus or recorded["cpus"], args.timeout or recorded["timeout_s"]
    args.out = args.out.expanduser()  # As cli.py does, or the run and its matrix would be in two places.
    names = list(dict.fromkeys(args.runs)) or [n for n, run in recorded["runs"].items() if args.issue in run["issues"]]
    if (args.runs and args.issue) or not names or not set(names) <= set(recorded["runs"]):
        parser.error("name recorded runs, or give an --issue that has some")
    if taken := [name for name in names if (args.out / name).exists()]:  # Before the first run, not after it.
        parser.error(f"{args.out} already has {', '.join(taken)}")
    before = ["--store", str(args.store), "--repo", str(args.repo)]
    data = ["--dataset-cache", str(args.dataset_cache), "--timeout", str(seconds)]
    data += [*(("--catalog", str(args.catalog)) if args.catalog else ()), *(("--offline",) if args.offline else ())]
    for name in names:
        out = args.out / name
        subjects = [text for subject in args.subject for text in ("--subject", subject)]
        status = (
            cli.main([*before, "run", *options(args.suite, name, cpus), *subjects, *data, "--out", str(out)])
            or cli.main([*before, "diagnose", str(out / "run.json"), *data, "--out", str(out)])
            or reader.main([str(out), "--out", str(out / written)])
        )
        if status:
            return status
    return 0


if __name__ == "__main__":
    sys.exit(main())
