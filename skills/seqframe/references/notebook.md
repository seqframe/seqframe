# SeqFrame in a notebook

This applies to Jupyter, to any tool that runs cells in a kernel for you, and to a Python REPL. A plain script works as well: use one when the task is a single question and nothing needs to stay in memory.

- Put the source and the slowly changing steps in early cells, and `collect()` the result that later cells reuse if it fits in memory.
- End a cell with `t.head(5).to_dicts()`, `t.schema` or a small aggregate. A bare table name runs the whole query four times.
- Print few rows. For an overview, aggregate: count, minimum and maximum date, number of NULLs.
- For a chart, reduce first and convert last: `daily.group_by("day").agg(...).sort("day").to_pandas()`, then plot.
- Interrupting does not stop a SeqFrame query. See [performance.md](performance.md).
- Tables are immutable. Rebinding a name in a cell (`t = t.filter(...)`) makes the cell give another result when it runs twice; use a new name.
- Before you hand over the notebook, restart the kernel and run all cells in order. A result that depends on a deleted cell is not reproducible.
- If `import seqframe` fails, the notebook runs in another environment than the project. Check `sys.executable` and pick the project's kernel; do not install packages into an unknown one.
