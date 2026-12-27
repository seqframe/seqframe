"""Run one solution in a fresh process and count what it executes.

    python run.py solution.py DATA_DIR RESULT.json

The solution is a Python script. It runs with DATA_DIR as its working directory and writes its
answer, a list of row dicts, to the path in the environment variable RESULT. This wrapper counts
the calls that execute a query (nested calls count once; `fold` counts, because it exports the table, but steps that
execute inside the Rust core, such as `asof_join`, do not) and writes them to RESULT.stats.json.
"""
import functools
import json
import os
import pathlib
import runpy
import sys
import time
import traceback

TERMINALS = ["count", "__len__", "show", "collect", "to_arrow", "to_pandas", "to_dicts", "write_csv",
             "write_parquet", "__iter__", "__arrow_c_stream__", "__repr__", "_repr_html_"]

script, data, result = (str(pathlib.Path(a).resolve()) for a in sys.argv[1:4])
stats = {"executions": 0, "displays": 0, "error": None}
depth = 0


def counted(name, method):
    @functools.wraps(method)
    def call(*args, **kwargs):
        global depth
        if depth == 0:
            stats["displays" if name in ("__repr__", "_repr_html_") else "executions"] += 1
        depth += 1
        try:
            return method(*args, **kwargs)
        finally:
            depth -= 1
    return call


import seqframe  # noqa: E402  (after the arguments are read)

for terminal in TERMINALS:
    if hasattr(seqframe.SeqFrame, terminal):
        setattr(seqframe.SeqFrame, terminal, counted(terminal, getattr(seqframe.SeqFrame, terminal)))

pathlib.Path(result).parent.mkdir(parents=True, exist_ok=True)
os.environ["RESULT"] = result
sys.argv = [script]
os.chdir(data)
start = time.perf_counter()
try:
    runpy.run_path(script, run_name="__main__")
except SystemExit as error:
    if error.code not in (None, 0):
        stats["error"] = f"SystemExit: {error.code}"
except Exception as error:  # a failed solution is a result, not a crash of the runner
    stats["error"] = f"{type(error).__name__}: {error}"
    traceback.print_exc()
stats["seconds"] = round(time.perf_counter() - start, 2)
stats["version"] = seqframe.__version__
pathlib.Path(result + ".stats.json").write_text(json.dumps(stats))
sys.exit(stats["error"] is not None)
