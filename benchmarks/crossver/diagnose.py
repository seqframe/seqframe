"""One observed process: what a build ran for one adapter, in trials next to unobserved ones.

    <subject env>/bin/python -I .../crossver/diagnose.py REQUEST.json RESPONSE.json

It is ``worker.py`` with another ``measure``: the wheel is verified, the engine
used once, the adapter chosen and the layout pinned by the same code as in the
run it explains. That file stays as it is, because its digest is part of every
saved run: a change there would make each of them incomparable.
"""

from __future__ import annotations

import gc
import importlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[1]))

from crossver import worker  # noqa: E402  (path set above)
from crossver.api import STREAM  # noqa: E402


def execution_capture(package: Any) -> Callable[[], Any] | None:
    """The build's hook that says what it executed (#671), if it has one."""
    try:
        return importlib.import_module(f"{package.__name__}._testing").capture_execution
    except (ImportError, AttributeError):
        return None


def explained(table: Any) -> dict[str, Any] | None:
    """The plan a build without that hook makes for ``table``, which executes nothing."""
    if hasattr(table, "_explain_pipeline"):
        plan = table._explain_pipeline()
        return {"hook": "_explain_pipeline", "physical_plan": plan["physical_plan"]}
    if hasattr(table, "explain_plan"):
        return {"hook": "explain_plan", "physical_plan": table.explain_plan()[1]}
    return None


def observe(package: Any, workload: Any, adapter: Any, request: dict[str, Any]) -> dict[str, Any]:
    """Alternate trials with and without the capture, and keep every distinct result of both kinds.

    Their times are read against each other, so the results of each kind are
    kept apart and judged on their own. A build without the hook runs only the
    plain trials.
    """
    import pyarrow as pa

    capture = execution_capture(package)
    state = adapter.setup(package, request["dataset"])
    for _ in range(request["warmups"]):
        worker.run_once(adapter, state, pa)
    timings: dict[str, list[dict[str, Any]]] = {"plain": [], "captured": []}
    captures = []
    for index in range(request["trials"]):
        # Which of the two goes first alternates, so that neither always follows the other.
        for kind in ("plain", "captured") if index % 2 == 0 else ("captured", "plain"):
            if kind == "captured" and capture is None:
                continue
            gc.collect()
            if kind == "captured" and capture is not None:
                with capture() as seen:
                    result, times = worker.run_once(adapter, state, pa)
                captures.append(seen)
            else:
                result, times = worker.run_once(adapter, state, pa)
            timings[kind].append(times)
            worker.write_result(result, worker.export_path(request["exports"][kind], index), pa)
            result = None
    plan = explained(adapter.plan(state)) if capture is None and adapter.terminal == STREAM else None
    with worker.scratch("the results of the trials"):
        results = {
            kind: worker.distinct_results({**request, "export": request["exports"][kind]}, workload.ordered, pa)
            for kind, times in timings.items()
            if times
        }
    return {
        "status": "measured",
        "terminal": adapter.terminal,
        "timings": timings,
        "captures": captures,
        "explained": plan,
        "results": results,
    }


if __name__ == "__main__":
    worker.measure = observe
    sys.exit(worker.main(sys.argv[1:]))
