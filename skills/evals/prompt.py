"""Print the full prompt of one task: python prompt.py 03-rebound"""
import json
import pathlib
import sys

RULES = """

Write a Python script, solution.py, that answers this with SeqFrame (installed as `seqframe`). The input files are in the script's working directory. Use SeqFrame for the computation, not pandas, Polars, DuckDB or plain Python loops over the rows. Write the answer as JSON, a list with one object per row, to the path in the environment variable RESULT, with these fields: {columns}. Do not round.
"""

tasks = {t["id"]: t for t in json.loads((pathlib.Path(__file__).parent / "tasks.json").read_text())}
task = tasks[sys.argv[1]]
print(task["prompt"] + RULES.format(columns=", ".join(task["columns"])), end="")
