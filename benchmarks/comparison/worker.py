"""One measured process: check the SeqFrame build, warm up, time one cell, report raw samples.

    <environment>/bin/python -I worker.py REQUEST.json RESPONSE.json

``-I`` keeps ``PYTHONPATH``, the working directory and the user's packages off
``sys.path``, so that the checkout's own ``seqframe`` cannot be imported.
"""

from __future__ import annotations

import gc
import importlib.metadata
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from comparison import cells  # noqa: E402  (path set above)
from crossver.worker import busy_jiffies, peak_rss, reset_peak, sha256_file, status_field  # noqa: E402


def build_problems(version: str) -> list[str]:
    """Why the installed ``seqframe`` is not the pinned, published wheel, if it is not.

    The environment is installed with ``--require-hashes``, so the wheel is
    the published one, which is a release build. This checks that nothing
    replaced it since: a checkout's build (editable or from a path) leaves a
    ``direct_url.json``, and a changed file no longer matches the RECORD.
    """
    dist = importlib.metadata.distribution("seqframe")
    found = []
    if dist.version != version:
        found.append(f"seqframe {dist.version} is installed, not {version}")
    if dist.read_text("direct_url.json") is not None:
        found.append("seqframe was not installed from the package index")
    for file in dist.files or []:
        if file.hash is None:
            continue
        path = Path(str(dist.locate_file(file)))
        if not path.is_file():
            found.append(f"{file} is missing")
        elif bytes.fromhex(sha256_file(path)) != unpadded(file.hash.value):
            found.append(f"{file} differs from the wheel's")
    return found


def unpadded(value: str) -> bytes:
    import base64

    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def io_bytes() -> int | None:
    """Bytes this process made the storage layer fetch, where the kernel counts them."""
    try:
        lines = Path("/proc/self/io").read_text().splitlines()
    except OSError:
        return None
    return next((int(line.split()[1]) for line in lines if line.startswith("read_bytes")), None)


def measure(request: dict[str, Any]) -> dict[str, Any]:
    """Time the cell's trials. The first answer that is not ``expected``, where given, ends them.

    A later trial could raise or be stopped, and the wrong answer would be lost with it.
    """
    cell = cells.CELLS[request["cell"]]
    start = time.perf_counter()
    state = cell.setup(request["path"], request["threads"], request["memory"])
    setup_s = time.perf_counter() - start
    for _ in range(request["warmups"]):
        cell.run(state)

    trials = []
    for index in range(request["trials"]):
        result = None  # The last result must not count towards this trial's peak.
        gc.collect()
        was_reset = reset_peak()
        busy, read, cpu = busy_jiffies(), io_bytes(), time.process_time()
        start = time.perf_counter()
        result = cell.run(state)
        wall = time.perf_counter() - start
        cpu = time.process_time() - cpu
        trial: dict[str, Any] = {"wall_s": wall, "cpu_s": cpu, "peak_rss_bytes": peak_rss(was_reset, index == 0)}
        if busy is not None and (now := busy_jiffies()) is not None:
            trial["other_cpu_s"] = max((now - busy) / request["ticks"] - cpu, 0.0)
        if read is not None and (now := io_bytes()) is not None:
            trial["read_bytes"] = now - read
        trial["answer"] = cells.answer(cell.workload, result)
        trials.append(trial)
        if "expected" in request and trial["answer"] != request["expected"]:
            return {"status": "wrong", "reason": f"trial {index + 1} returned another answer", "trials": trials}
        if cell.workload == "features":
            trial["in_key_order"] = cells.in_key_order(result)
    return {
        "status": "measured",
        "setup_s": setup_s,
        "trials": trials,
        "engine_threads": status_field("Threads"),
    }


def main(argv: list[str]) -> int:
    request = json.loads(Path(argv[0]).read_text())
    response: dict[str, Any]
    try:
        problems = build_problems(request["seqframe"])
        versions = {name: importlib.metadata.version(name) for name in ("seqframe", *cells.ENGINES[1:], "pyarrow", "numpy")}
        response = {"status": "refused", "reason": "; ".join(problems[:5])} if problems else measure(request)
        response["versions"] = versions
    except cells.InvalidResult as error:
        response = {"status": "invalid", "reason": str(error)}
    except Exception as error:
        response = {
            "status": "error",
            "reason": f"{type(error).__name__}: {error}"[:1000],
            "traceback": traceback.format_exc()[-3000:],
        }
    # Whole or not there: the controller may stop this process while it writes.
    partial = Path(argv[1] + ".tmp")
    partial.write_text(json.dumps(response))
    partial.replace(argv[1])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
