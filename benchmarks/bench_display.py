#!/usr/bin/env python3
"""
Cost of displaying a table (issue #643).

Displaying a table used to run its query: ``repr`` counted the rows and then
fetched a preview, and a notebook did that twice, once for the text form and
once for the HTML form. It now only describes the table. This times one display
of a table that is already built, on two checkouts:

- ``repr``: ``repr(t)``, what a plain Python prompt evaluates.
- ``cell``: every form IPython asks for when a notebook cell ends in ``t``,
  through IPython's own ``DisplayFormatter``.
- ``show``: ``t.show()``, which prints rows. #643 leaves it alone, so it is the
  control, and it is what seeing rows costs now that a display has none.

The tables, over a Parquet file of ``--rows`` rows:

- ``scan``: the file as it is read.
- ``window``: sorted, with one ``shift`` column.
- ``group_first``: ``group_ordered(...).first()`` of the sorted file, a wrapper
  that describes itself.

Each table is measured in a fresh process per checkout: the median of ``--reps``
samples after one warm-up. A sample repeats a call faster than 10 ms often
enough to be timed, and reports the time of one call.

Both checkouts need a built extension; build with ``--release``. If the two
differ only in Python code, copy one build into both, so that the kernel cannot
account for a difference; the report says whether the two are the same file.

    uv run --no-sync python benchmarks/bench_display.py --baseline ../seqframe-main
    uv run --no-sync python benchmarks/bench_display.py    # this checkout only

The defaults take about a minute with a baseline; ``--rows 20000000``, the
size #643 reports, takes about two on eight CPUs.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES = ["scan", "window", "group_first"]
# show first: a display that executes would warm the engine for it on one side only.
ACTIONS = ["show", "repr", "cell"]
MIN_SAMPLE_S = 0.01


def write_input(path: Path, rows: int) -> None:
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq

    rng = np.random.default_rng(0)
    ids = np.arange(rows, dtype=np.int64)
    table = pa.table(
        {
            "id": ids,
            "g": ids // 10,
            "x": rng.random(rows),
            "s": pa.array([f"s{j}" for j in range(1000)]).take(
                pa.array(rng.integers(0, 1000, rows))
            ),
        }
    )
    pq.write_table(table, path)


def build(name: str, path: Path):
    from seqframe import SeqFrame

    t = SeqFrame.read_parquet(str(path))
    if name == "scan":
        return t
    if name == "window":
        return t.sort("id").derive(prev=lambda r: r.x.shift(1))
    if name == "group_first":
        return t.sort("id").group_ordered(lambda r: r.g).first()
    raise ValueError(name)


def action(name: str, t):
    if name == "repr":
        return lambda: repr(t)
    if name == "cell":
        from IPython.core.formatters import DisplayFormatter

        formatter = DisplayFormatter()
        return lambda: formatter.format(t)
    if name == "show":

        def run():
            with contextlib.redirect_stdout(io.StringIO()):
                t.show()

        return run
    raise ValueError(name)


def sample(run, calls: int) -> float:
    start = time.perf_counter()
    for _ in range(calls):
        run()
    return (time.perf_counter() - start) / calls


def run_worker(args: argparse.Namespace) -> dict:
    sys.path.insert(0, str(Path(args.checkout) / "py-seqframe"))
    import seqframe
    from seqframe import seqframe_core

    package = Path(seqframe.__file__).resolve()
    if not package.is_relative_to(Path(args.checkout).resolve()):
        sys.exit(f"imported {package}, which is not in {args.checkout}")

    t = build(args.table, Path(args.data))
    times = {}
    for name in ACTIONS:
        run = action(name, t)
        warm_up = sample(run, 1)
        calls = max(1, round(MIN_SAMPLE_S / warm_up))
        times[name] = [sample(run, calls) for _ in range(args.reps)]
    kernel = hashlib.sha256(Path(seqframe_core.__file__).read_bytes()).hexdigest()
    return {"times_s": times, "kernel": kernel}


def measure(checkout: Path, table: str, data: Path, reps: int) -> dict:
    cmd = [sys.executable, __file__, "--worker", "--checkout", str(checkout)]
    cmd += ["--table", table, "--data", str(data), "--reps", str(reps)]
    out = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, text=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def fmt(seconds: float) -> str:
    if seconds >= 1:
        return f"{seconds:.2f} s"
    if seconds >= 1e-3:
        return f"{seconds * 1e3:.1f} ms"
    return f"{seconds * 1e6:.1f} µs"


def run_parent(args: argparse.Namespace) -> None:
    sides = {"this checkout": ROOT}
    if args.baseline:
        sides = {"baseline": Path(args.baseline).resolve(), **sides}

    records = []
    kernels: dict[str, str] = {}
    print("| rows | table | display | " + " | ".join(sides) + " |")
    print("|---:|---|---|" + "---:|" * len(sides))
    with tempfile.TemporaryDirectory(dir=args.tmp) as tmp:
        for rows in args.rows:
            data = Path(tmp) / f"{rows}.parquet"
            write_input(data, rows)
            for table in args.tables:
                results = {}
                for side, checkout in sides.items():
                    results[side] = measure(checkout, table, data, args.reps)
                    kernels[side] = results[side]["kernel"]
                for name in ACTIONS:
                    times = {side: r["times_s"][name] for side, r in results.items()}
                    records.append(
                        {"rows": rows, "table": table, "display": name, "times_s": times}
                    )
                    cells = [fmt(statistics.median(t)) for t in times.values()]
                    row = [f"{rows:,}", table, name, *cells]
                    print("| " + " | ".join(row) + " |", flush=True)

    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    print(f"\n{cpus} CPUs, Python {sys.version.split()[0]}, median of {args.reps} samples")
    if args.baseline:
        same = len(set(kernels.values())) == 1
        print("kernel: " + ("the same file in both" if same else "DIFFERENT files"))
    if args.out:
        report = {"cpus": cpus, "reps": args.reps, "kernels": kernels, "results": records}
        Path(args.out).write_text(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--rows", type=int, nargs="+", default=[1_000_000, 5_000_000])
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--tables", nargs="+", default=TABLES, choices=TABLES)
    parser.add_argument("--baseline", help="another checkout to measure beside this one")
    parser.add_argument("--tmp", help="directory for the input files (default: the system's)")
    parser.add_argument("--out", help="write every sample as JSON")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--checkout", help=argparse.SUPPRESS)
    parser.add_argument("--table", help=argparse.SUPPRESS)
    parser.add_argument("--data", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(run_worker(args)))
    else:
        run_parent(args)


if __name__ == "__main__":
    main()
