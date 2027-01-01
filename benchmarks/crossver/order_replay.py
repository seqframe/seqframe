"""Measure again what docs/BENCHMARK_ORDERING.md reports, or judge a change against it (#669).

    python benchmarks/crossver/order_replay.py RUN... --subject main=commit:SHA --subject candidate=commit:SHA --out DIR
    python benchmarks/crossver/order_replay.py --issue 646 --subject ... --out DIR

``ordering_runs.json`` holds the exact workloads, pins and repetitions of every run of that page, the issues
each one is evidence for, and the digests of the files it gave. For each run this makes ``DIR/RUN`` with the run,
its diagnostics and the first subject's matrix. The plan is fixed; only ``--cpus`` can be another host's, or ``none``.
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
    from crossver import cli, order_matrix
else:
    from . import cli, order_matrix

RECORDED: dict[str, Any] = json.loads(Path(__file__).with_name("ordering_runs.json").read_text())


def options(name: str, cpus: str) -> list[str]:
    """The options of ``cli.py run`` that make the plan of a recorded run, on ``cpus`` unless they are ``none``."""
    run = RECORDED["runs"][name]
    counts = ("target_partitions", "batch_size", "blocks", "warmups", "trials")
    return [
        *("--suite", "ordering", "--lane", RECORDED["lane"]),
        *(() if cpus == "none" else ("--cpus", cpus)),
        *(text for key in counts for text in (f"--{key.replace('_', '-')}", str(run[key]))),
        *(text for workload in run["workloads"] for text in ("--workload", workload)),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="*", metavar="RUN", help=", ".join(RECORDED["runs"]))
    parser.add_argument("--issue", type=int, help="every run that is evidence for this issue")
    parser.add_argument("--subject", action="append", required=True, metavar="LABEL=KIND:VALUE")
    parser.add_argument("--cpus", default=RECORDED["cpus"], help="'none' pins no CPU (default: those of the recorded runs)")
    parser.add_argument("--out", type=Path, required=True, help="a directory without one of the runs")
    parser.add_argument("--store", type=Path, default=cli.default_store(), help="as for cli.py")
    parser.add_argument("--repo", type=Path, default=cli.REPO, help="as for cli.py")
    cli.data_arguments(parser)
    parser.set_defaults(timeout=RECORDED["timeout_s"])
    args = parser.parse_args(argv)
    args.out = args.out.expanduser()  # As cli.py does, or the run and its matrix would be in two places.
    names = list(dict.fromkeys(args.runs)) or [n for n, run in RECORDED["runs"].items() if args.issue in run["issues"]]
    if (args.runs and args.issue) or not names or not set(names) <= set(RECORDED["runs"]):
        parser.error("name recorded runs, or give an --issue that has some")
    if taken := [name for name in names if (args.out / name).exists()]:  # Before the first run, not after it.
        parser.error(f"{args.out} already has {', '.join(taken)}")
    before = ["--store", str(args.store), "--repo", str(args.repo)]
    data = ["--dataset-cache", str(args.dataset_cache), "--timeout", str(args.timeout)]
    data += [*(("--catalog", str(args.catalog)) if args.catalog else ()), *(("--offline",) if args.offline else ())]
    for name in names:
        out = args.out / name
        subjects = [text for subject in args.subject for text in ("--subject", subject)]
        status = (
            cli.main([*before, "run", *options(name, args.cpus), *subjects, *data, "--out", str(out)])
            or cli.main([*before, "diagnose", str(out / "run.json"), *data, "--out", str(out)])
            or order_matrix.main([str(out), "--out", str(out / "matrix.md")])
        )
        if status:
            return status
    return 0


if __name__ == "__main__":
    sys.exit(main())
