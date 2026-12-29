#!/usr/bin/env python3
"""Compare the published SeqFrame wheel with DuckDB, pandas and Polars (#331).

    python benchmarks/comparison/run.py --out DIRECTORY

One command: it makes the pinned environment and the synthetic series, checks
both inputs' order, gets DuckDB's answer to every workload, measures every cell
in fresh processes, and writes ``run.json`` and its tables, ``tables.md``. It
needs Linux, uv and ``benchmarks/data/hits_sorted.parquet``, which
``prepare_data.py`` makes. See ``benchmarks/comparison/README.md``.

Exit status: 0 when every cell that finished returned DuckDB's answer, 1 when
one did not or the SeqFrame build is not the pinned wheel, 2 for unusable input
or a system on which a run cannot be measured.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]

from comparison import cells, report  # noqa: E402  (path set above)
from crossver import host  # noqa: E402
from crossver.worker import busy_jiffies  # noqa: E402

REQUIREMENTS = HERE / "requirements.txt"
PYTHON = "3.13"
SCHEMA = "seqframe-comparison/1"
# The commit the published 0.3.0 wheels were built from, as PyPI's provenance
# attestation of each file states it. A new pin in requirements.in needs its own.
SEQFRAME_COMMIT = "0d6b493bcdad0be8f235480887fbe2f6964999cc"
MIN_TRIALS = 5
# More than this many cores used by other processes during a cell's trials
# makes it contended, and it is measured again.
CONTENDED_CORES = 0.5
ATTEMPTS = 3
# What a worker says of a result that is not the right one. It fails the run,
# whatever happens to the process afterwards.
INCORRECT = ("wrong", "invalid")


class Unusable(Exception):
    """The inputs or the environment cannot give a comparison."""


# --- Environment --------------------------------------------------------------


def make_environment(root: Path) -> Path:
    """The interpreter of an environment with exactly the pinned wheels, made once per pin."""
    digest = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()[:16]
    environment = root / f"env-{digest}"
    python = environment / "bin" / "python"
    done = environment / "complete"
    if not done.exists():
        say(f"making the environment {environment}")
        call(["uv", "venv", "--clear", "--python", PYTHON, str(environment)])
        call([
            "uv", "pip", "install", "--python", str(python),
            "--require-hashes", "--only-binary", ":all:", "-r", str(REQUIREMENTS),
        ])  # fmt: skip
        done.touch()
    return python


def pinned_version(package: str) -> str:
    match = re.search(rf"^{package}==(\S+)", REQUIREMENTS.read_text(), re.MULTILINE)
    if match is None:
        raise Unusable(f"{REQUIREMENTS.name} does not pin {package}")
    return match.group(1)


def call(command: list[str]) -> str:
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    if done.returncode:
        raise Unusable(f"{' '.join(command[:4])} failed:\n{(done.stderr or done.stdout).strip()[-2000:]}")
    return done.stdout


def usable_memory() -> int:
    """The machine's memory, or less where a container may use less.

    ``sysconf`` gives the host's. LXC states the container's in
    ``/proc/meminfo``, Docker in the cgroup.
    """
    sizes = [os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")]
    for path, pattern, unit in (
        ("/proc/meminfo", r"MemTotal:\s+(\d+) kB", 1024),
        ("/sys/fs/cgroup/memory.max", r"(\d+)", 1),
    ):
        try:
            found = re.match(pattern, Path(path).read_text())
        except OSError:
            continue
        if found:
            sizes.append(int(found.group(1)) * unit)
    return min(sizes)


def harness_source() -> dict[str, Any]:
    """The checkout this harness ran from. SeqFrame itself is the wheel, not the checkout."""
    git = ["git", "-C", str(HERE)]
    try:
        return {
            "commit": call([*git, "rev-parse", "HEAD"]).strip(),
            "dirty": bool(call([*git, "status", "--porcelain", "--untracked-files=all", "--", str(HERE), str(HERE.parent / "crossver")]).strip()),
        }
    except (Unusable, OSError):
        return {"commit": None, "dirty": None}


def storage(path: Path) -> dict[str, Any]:
    """The file system the data is on, which decides what 'cached' means."""
    best = ("", "unknown")
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            _, mount, kind, *_ = line.split()
            if path.is_relative_to(mount) and len(mount) >= len(best[0]):
                best = (mount, kind)
    except OSError:
        pass
    return {"file_system": best[1]}


# --- One measured process -----------------------------------------------------


def anonymous_bytes(pid: int) -> int | None:
    """Memory the process holds that is not a cached file, swapped out or not; None where the kernel does not say.

    An exiting process has given its memory back, and Linux then leaves every
    memory field out of its status. That is 0, not None.
    """
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return None
    kib = {name: int(size) for name, size in re.findall(r"^(VmRSS|RssAnon|VmSwap):\s+(\d+) kB", status, re.MULTILINE)}
    if "RssAnon" in kib:
        return (kib["RssAnon"] + kib.get("VmSwap", 0)) * 1024
    return None if kib else 0


def require_accounting() -> None:
    """Refuse a system that does not state what the memory limit and the check for other processes need."""
    missing = []
    # This process is running, so 0 is no answer either.
    if not anonymous_bytes(os.getpid()):
        missing.append("a process's anonymous memory (RssAnon in /proc/PID/status), so --memory-limit-gib would stop nothing")
    try:
        busy = busy_jiffies()
    except OSError:
        busy = None
    if busy is None:
        missing.append("the machine's CPU time (/proc/stat), so a run disturbed by other processes would look quiet")
    if missing:
        raise Unusable(f"the comparison runs on Linux only; this system ({sys.platform}) does not state {'; nor '.join(missing)}")


def run_worker(python: Path, request: dict[str, Any], limit: int, timeout: float) -> dict[str, Any]:
    """Run one worker; stop it when it holds more than ``limit`` bytes or runs past ``timeout``.

    A worker whose memory cannot be read is stopped too, and the run with it: the limit would not hold.
    """
    with tempfile.TemporaryDirectory() as scratch:
        asked, answered = Path(scratch, "request.json"), Path(scratch, "response.json")
        asked.write_text(json.dumps(request))
        environment = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "POLARS_", "DUCKDB_", "RAYON_"))}
        # Polars' pool, and rayon's, which SeqFrame's Parquet kernels run on.
        environment["POLARS_MAX_THREADS"] = environment["RAYON_NUM_THREADS"] = str(request["threads"])
        with Path(scratch, "stderr").open("w+") as stderr:
            deadline = time.monotonic() + timeout
            process = subprocess.Popen(
                [str(python), "-I", str(HERE / "worker.py"), str(asked), str(answered)],
                cwd=scratch, env=environment, stdout=stderr, stderr=stderr,
            )  # fmt: skip
            peak = 0
            stopped: dict[str, Any] | None = None
            while process.poll() is None:
                held = anonymous_bytes(process.pid)
                if held is None:
                    if process.poll() is not None:
                        break  # It ended between the two looks.
                    process.kill()
                    process.wait()
                    raise Unusable(f"the memory of {request.get('cell', 'a worker')} can no longer be read, so its limit cannot be enforced")
                peak = max(peak, held)
                if peak > limit:
                    stopped = {"status": "memory_limit", "reason": f"held more than {limit / 2**30:.0f} GiB"}
                elif time.monotonic() > deadline:
                    stopped = {"status": "timeout", "reason": f"ran longer than {timeout:.0f} s"}
                if stopped:
                    process.kill()
                    process.wait()
                    break
                time.sleep(0.02)
            if stopped is None and not answered.exists():
                stderr.seek(0)
                stopped = {"status": "error", "reason": f"exit {process.returncode}: {stderr.read()[-1000:]}"}
        response: dict[str, Any] = json.loads(answered.read_text()) if answered.exists() else {}
        if stopped and response.get("status") not in INCORRECT:
            response = stopped
        # Sampled every 20 ms over the whole process, its warm-up included.
        response["peak_anonymous_bytes"] = peak or None
        return response


def other_cores(response: dict[str, Any]) -> float | None:
    trials = response.get("trials", [])
    if not trials or any("other_cpu_s" not in t for t in trials):
        return None
    return sum(t["other_cpu_s"] for t in trials) / sum(t["wall_s"] for t in trials)


def wait_until_quiet(patience: float) -> float:
    """Wait until the machine is idle for three seconds, or ``patience`` is over; the seconds waited."""
    start = time.monotonic()
    while (before := busy_jiffies()) is not None:
        time.sleep(3)
        used = ((busy_jiffies() or before) - before) / os.sysconf("SC_CLK_TCK") / 3
        if used <= CONTENDED_CORES or time.monotonic() - start > patience:
            break
    return time.monotonic() - start


def measure(
    python: Path, request: dict[str, Any], limit: int, timeout: float, patience: float, attempts: int
) -> dict[str, Any]:
    """Measure a cell on a quiet machine, again if others were busy meanwhile. Every attempt is kept."""
    discarded: list[dict[str, Any]] = []
    while True:
        if attempts > 1:
            wait_until_quiet(patience)
        response = run_worker(python, request, limit, timeout)
        others = other_cores(response)
        response["other_cores"] = others
        response["contended"] = others is not None and others > CONTENDED_CORES
        if response["status"] in INCORRECT or not response["contended"] or len(discarded) + 1 >= attempts:
            return {**response, "contended_attempts": discarded}
        discarded.append(response)


def wrong_answers(response: dict[str, Any], expected: Any) -> list[int]:
    return [i for i, trial in enumerate(response.get("trials", [])) if trial["answer"] != expected]


# --- The run ------------------------------------------------------------------


def rotated(items: list[str], round_index: int, rounds: int) -> list[str]:
    """Another starting point each round, so that no cell always follows the same warm machine."""
    start = round_index * len(items) // rounds
    return items[start:] + items[:start]


def say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def datasets(python: Path, args: argparse.Namespace, wanted: set[str]) -> dict[str, dict[str, Any]]:
    paths = {"hits": args.data, "series": args.data.parent / f"comparison_series_{args.series_rows}.parquet"}
    keys = {"hits": cells.HITS_KEYS, "series": cells.SERIES_KEYS}
    described = {}
    for name in sorted(wanted):
        path = paths[name]
        if name == "series" and not path.exists():
            say(f"making {path.name}")
            call([str(python), str(HERE / "data.py"), "series", str(path), str(args.series_rows)])
        if not path.is_file():
            raise Unusable(f"{path} does not exist; benchmarks/prepare_data.py makes it")
        say(f"checking {path.name}: digest and order")
        about = json.loads(call([str(python), str(HERE / "data.py"), "describe", str(path), *keys[name]]))
        if not about["order_checked"]:
            raise Unusable(f"{path} is not sorted by {', '.join(keys[name])}: {about['order_breaks']} breaks, {about['order_unchecked']}")
        described[name] = {**about, **storage(path.resolve())}
        described[name]["path"] = path
    return described


def compare(args: argparse.Namespace) -> int:
    require_accounting()
    started = datetime.datetime.now(datetime.UTC)
    python = make_environment(args.cache)
    chosen = [c for c in cells.CELLS if args.only is None or re.search(args.only, c)]
    if not chosen:
        raise Unusable(f"--only {args.only} names no cell of: {', '.join(cells.CELLS)}")
    workloads = [w for w in cells.WORKLOADS if any(cells.CELLS[c].workload == w.name for c in chosen)]
    data = datasets(python, args, {w.dataset for w in workloads})
    limit = int(args.memory_limit_gib * 2**30)
    # DuckDB spills at its own limit; 80 % is the share of memory it takes by default.
    duckdb_memory = f"{limit * 8 // 10 // 2**20}MiB"
    base = {
        "seqframe": pinned_version("seqframe"),
        "threads": args.threads,
        "memory": duckdb_memory,
        "ticks": os.sysconf("SC_CLK_TCK"),
    }

    def request(cell: str, warmups: int, trials: int) -> dict[str, Any]:
        dataset = next(w.dataset for w in cells.WORKLOADS if w.name == cells.CELLS[cell].workload)
        return {**base, "cell": cell, "path": str(data[dataset]["path"].resolve()), "warmups": warmups, "trials": trials}

    record: dict[str, Any] = {
        "schema": SCHEMA,
        "started": started.isoformat(timespec="seconds"),
        "status": "running",
        "smoke": args.smoke,
        "harness": harness_source(),
        "seqframe": {"version": base["seqframe"], "commit": SEQFRAME_COMMIT, "source": "the wheel on PyPI, by its SHA-256"},
        "requirements_sha256": hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest(),
        "host": {**host.describe(None), "usable_memory_bytes": usable_memory()},
        "settings": {
            "threads": args.threads,
            "rounds": args.rounds,
            "warmups": args.warmups,
            "trials": args.trials,
            "memory_limit_bytes": limit,
            "duckdb_memory_limit": duckdb_memory,
            "contended_cores": CONTENDED_CORES,
        },
        "datasets": {name: {k: v for k, v in about.items() if k != "path"} for name, about in data.items()},
        "references": {},
        "cells": {c: [] for c in chosen},
    }

    def finish(status: str, reason: str | None = None) -> int:
        record["status"] = status
        if reason:
            record["reason"] = reason
            say(f"FAILED: {reason}")
        record["finished"] = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
        save(args.out, record)
        return 0 if status == "complete" else 1

    for workload in workloads:
        cell = cells.REFERENCE[workload.name]
        response = run_worker(python, request(cell, 0, 1), limit, args.timeout)
        if response["status"] != "measured":
            return finish("failed", f"no reference answer to {workload.name}: {response['reason']}")
        record["references"][workload.name] = {"cell": cell, "answer": response["trials"][0]["answer"]}
        record["versions"] = {"python": call([str(python), "-V"]).split()[1], **response["versions"]}
        say(f"reference {workload.name}: {json.dumps(response['trials'][0]['answer'])[:120]}")

    for round_index in range(args.rounds):
        for cell in rotated(chosen, round_index, args.rounds):
            earlier = record["cells"][cell]
            if earlier and earlier[-1]["status"] != "measured":
                continue  # It failed for a reason of its own; it would again.
            expected = record["references"][cells.CELLS[cell].workload]["answer"]
            asked = {**request(cell, args.warmups, args.trials), "expected": expected}
            response = measure(python, asked, limit, args.timeout, args.patience, 1 if args.smoke else ATTEMPTS)
            earlier.append(response)
            attempts = [*response["contended_attempts"], response]
            if response["status"] == "wrong" or any(wrong_answers(attempt, expected) for attempt in attempts):
                return finish("failed", f"{cell} did not return DuckDB's answer")
            if response["status"] == "invalid":
                return finish("failed", f"{cell} returned an invalid result: {response['reason']}")
            if response["status"] == "refused":
                return finish("failed", f"the SeqFrame build was refused: {response['reason']}")
            times = " ".join(f"{t['wall_s']:.3f}" for t in response.get("trials", []))
            again = f" ({len(response['contended_attempts'])} contended attempts before)" if response["contended_attempts"] else ""
            say(f"round {round_index + 1} {cell}: {times or response['status'] + ': ' + response['reason'][:200]}{again}")
        save(args.out, record)
    return finish("complete")


def save(directory: Path, record: dict[str, Any]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    partial = directory / "run.json.tmp"
    partial.write_text(json.dumps(record, indent=1) + "\n")
    partial.replace(directory / "run.json")
    if record["status"] == "complete":
        (directory / "tables.md").write_text(report.tables(record))


def parse(argv: list[str]) -> argparse.Namespace:
    usable = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="directory for run.json and tables.md; must not hold a run")
    parser.add_argument("--data", type=Path, default=HERE.parent / "data" / "hits_sorted.parquet", help="the sorted ClickBench file")
    parser.add_argument("--series-rows", type=int, default=20_000_000, help="rows of the synthetic series (default: 20,000,000)")
    parser.add_argument("--threads", type=int, default=usable, help="threads for every engine (default: the usable CPUs)")
    parser.add_argument("--rounds", type=int, default=3, help="processes per cell (default: 3)")
    parser.add_argument("--warmups", type=int, default=1, help="untimed runs at the start of each process (default: 1)")
    parser.add_argument("--trials", type=int, default=MIN_TRIALS, help=f"timed runs per process, at least {MIN_TRIALS} without --smoke")
    parser.add_argument("--memory-limit-gib", type=float, default=round(usable_memory() * 2 / 3 / 2**30, 1), help="stop a process that holds more anonymous memory than this (default: two thirds of the memory)")
    parser.add_argument("--timeout", type=float, default=900, help="seconds one process may take (default: 900)")
    parser.add_argument("--patience", type=float, default=1800, help="seconds to wait before each process for other processes to finish (default: 1800)")
    parser.add_argument("--only", metavar="REGEX", help="measure only the cells whose workload/engine/variant matches")
    parser.add_argument("--smoke", action="store_true", help="allow fewer trials, ignore other processes and mark the run as no evidence")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "seqframe-comparison", help="where the environment is kept")
    args = parser.parse_args(argv)
    if min(args.rounds, args.trials, args.threads, args.series_rows) < 1 or args.warmups < 0:
        parser.error("--rounds, --trials, --threads and --series-rows must be positive")
    if not args.smoke and (args.trials < MIN_TRIALS or args.warmups < 1):
        parser.error(f"a comparison needs a warm-up and {MIN_TRIALS} trials; use --smoke to try the harness")
    if (args.out / "run.json").exists():
        parser.error(f"{args.out} already holds a run")
    return args


def main(argv: list[str]) -> int:
    args = parse(argv)
    try:
        return compare(args)
    except Unusable as error:
        say(f"error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
