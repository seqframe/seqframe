# Execution and performance

## What executes

Nothing runs until a terminal: `count`, `len`, `show`, `collect`, `to_arrow`, `to_pandas`, `to_dicts`, `write_parquet`, `write_csv`, iteration. Each terminal runs the whole plan again from the source.

Displaying a table also executes. In IPython and Jupyter a cell that ends with a table runs the plan four times: the text and the HTML form each count the rows and fetch the first ones. On a 20-million-row Parquet file with one window, display took 4.2 s where `t.head(5).to_dicts()` took 0.4 s.

Some steps read their input when they are called, not at the terminal: `fold`, `rvs`, `step`, `distinct` with keys, `partition`, `asof_join`, `pivot`, `search_pattern`, `insert`, `modify`, `delete(position)`, and `assume_sorted` on anything but a table read straight from Parquet.

## Habits

- Check a plan for free with `t.schema`, `t.columns` and `t.sort_keys`. A misspelled column already fails at `derive` or `filter`.
- Develop on a slice, then remove it: `t.filter(lambda r: r.symbol == "A")` keeps every window of that symbol intact. `head(n)` on a grouped table shows only its first groups.
- Filter rows and select columns early, but not before a window that needs the removed rows: a filter before `shift` changes which row is the previous one.
- Compute all aggregates you need in one `agg`, not one terminal each.
- `collect()` an intermediate result that several later steps read, if it fits in memory. It keeps the declared order.
- Several windows over the same order belong in one `derive`.
- Prefer expressions to `fold`: `fold` calls a Python function for every row.

```python
from seqframe import SeqFrame

t = SeqFrame.from_dict({"i": [1, 2, 3, 4], "x": [4.0, 2.0, 6.0, 1.0]}).sort("i")
base = t.derive(prev=lambda r: r.x.shift(1), peak=lambda r: r.x.cum_max()).collect()
summary = base.agg(n=lambda g: g.count(), worst=lambda g: g.x.min(), top=lambda g: g.peak.max())
print(base.sort_keys, summary.to_dicts())
```

```text
[('i', False)] [{'n': 4, 'worst': 1.0, 'top': 6.0}]
```

## A running query cannot be interrupted

In 0.3.0, Ctrl-C and "Interrupt kernel" take effect only when the query has finished ([seqframe#625](https://github.com/seqframe/seqframe/issues/625)). So:

- Time the query on a small slice before you run it on everything, and scale the estimate.
- Give a tool call that runs the full query a timeout above that estimate.
- If a query must be stopped, restart the kernel or kill the process. Save intermediate results with `write_parquet` before a long step.

## Other limits worth knowing

- Integer `sum`, `cum_sum`, `+` and `*` wrap on overflow without an error.
- With two integer operands, division by zero raises with `/`, `//` and `%` and fails the whole query. For floats only `//` raises: `/` gives an infinity, or NaN for `0.0 / 0.0`, and `%` gives NaN.
- A `rolling` mean, sum or standard deviation loses precision after a much larger value has passed through the window.
