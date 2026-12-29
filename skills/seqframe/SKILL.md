---
name: seqframe
description: Write and debug SeqFrame (Python, `from seqframe import SeqFrame`) queries over ordered data - lags and leads, rolling and cumulative windows, streaks and runs, sessions, event sequences, as-of joins, interval merging, drawdowns. Use when code imports seqframe, when the user names SeqFrame, or when a SeqFrame query fails, is slow, or returns doubtful numbers. Not for pandas or Polars code that does not use SeqFrame.
---

# SeqFrame

SeqFrame is a lazy table library in which row order is part of the query. It looks like Polars and pandas but is neither: do not guess method names from them. This Skill was checked against **SeqFrame 0.3.0**; 0.2.1 has the same code. If `python -c "import seqframe; print(seqframe.__version__)"` prints a version other than these two, trust the installed package over this text.

## The shape of a query

```python
from seqframe import SeqFrame, coalesce, count_if, if_else, row_number, when

prices = SeqFrame.from_dict({
    "symbol": ["A", "A", "A", "A", "B", "B", "B"],
    "day": [1, 2, 3, 4, 1, 2, 3],
    "close": [10.0, 9.0, 8.0, 12.0, 50.0, 55.0, 44.0],
})
out = (
    prices.sort("symbol", "day")                                          # 1. declare the order
    .derive(prev=lambda r: r.close.shift(1, partition_by="symbol"))       # 2. windows, per group
    .derive(ret=lambda r: r.close / r.prev - 1)                           # 3. use them in the next derive
    .filter(lambda r: r.ret < 0)                                          # 4. filter on derived columns
)
print(out.select("symbol", "day", "ret").to_dicts())                      # 5. only this line executes
```

```text
[{'symbol': 'A', 'day': 2, 'ret': -0.09999999999999998}, {'symbol': 'A', 'day': 3, 'ret': -0.11111111111111116}, {'symbol': 'B', 'day': 3, 'ret': -0.19999999999999996}]
```

Read files with `SeqFrame.read_parquet(path)` and `SeqFrame.read_csv(path)`. They are class methods; there is no `seqframe.read_parquet`. Convert with `from_arrow`, `from_pandas`, `from_dict`, `from_rows`, and back with `to_arrow`, `to_pandas`, `to_dicts`, `write_parquet`, `write_csv`.

## Mistakes that return wrong numbers without an error

Check every query against this list before you report a result.

1. **A window without `partition_by` runs across groups.** `r.close.shift(1)` gives symbol B's first row the last close of symbol A. Pass `partition_by="symbol"` to every `shift`, `diff`, `rolling`, `cum_sum`, `cum_max` and `cum_min` on grouped data.
2. **`rolling(n)` starts at one row, not at `n`.** The first `n - 1` rows of each group hold partial windows (pandas gives NaN). When the task needs full windows, compute `r.x.rolling(n, partition_by=g).count()` too and keep rows where it equals `n`. It counts non-NULL values.
3. **`group_ordered` starts a group when its key changes, and at nothing else.** `group_ordered(lambda r: r.up)` joins the last run of A to the first run of B. Build a run number that also changes with the group: see "Runs" below.
4. **`shift(1)` is the previous row, not the previous day or month.** With missing dates, compare the dates before you use the value.
5. **Conditioning on how a run ends looks into the future.** "After four falling days" is known on day four. Choosing the last day of each falling run uses the next day's rise. Mark the row where the count reaches four.
6. **A lambda in a loop sees the loop variable's last value.** `{f"lag{k}": lambda r: r.x.shift(k) for k in (1, 2)}` makes two equal columns. Bind it: `lambda r, k=k: r.x.shift(k)`.
7. **Ties on the sort key have no fixed order in most later steps.** Add a tie-breaking column to `sort` when the order of tied rows changes the answer.
8. **NULL conditions are neither true nor false.** `filter` drops them, `~` keeps them NULL, `if_else` takes the false branch. The first row's `shift` is NULL. Use `.fill_null(False)` when a missing neighbour should count as false.

## Names that differ from pandas and Polars

| You may expect | SeqFrame 0.3.0 |
|---|---|
| `r.close[-1]`, `df["close"]`, `r["close"]` | `r.close.shift(1, partition_by=...)`; columns are attributes; `getattr(r, "a b")` for odd names |
| `and`, `or`, `not`, `1 < r.x < 5` | `&`, `\|`, `~` with parentheses; `r.x.between(1, 5)` |
| `-r.x`, `r.x ** 2`, `math.log(r.x)` | `0 - r.x`, `power(r.x, 2)`, `log(r.x)` from `seqframe` |
| `(r.a * r.b).shift(1)`, `(g.a * g.b).sum()` | derive the product as a column first |
| a window inside `filter`, or a new column used in the same `derive` | derive it, then filter or derive again |
| `lambda r: 1`, `lit(1)` | `lambda r: LiteralExpr(1)`, with `from seqframe.expr import LiteralExpr`; v0.5 replaces it with `lit` |
| `rename(new="old")` | `rename(old="new")` or `rename({"old": "new"})`: the current name comes first |
| a window inside `coalesce`, `log`, `power`, `sqrt` or `is_in` | derive the window first, then apply the function in the next `derive`. For a default, `r.x.shift(1, partition_by="g").fill_null(0)` works in one step |
| `r.x.mean().over(...)` | `group_by(...).agg(...)`, then `join` back; only windows and rankings take `.over` |
| `group_by(["a", "b"])` | one key only: for string columns derive `k=lambda r: r.a.fill_null("<null>").str.concat("\|", r.b.fill_null("<null>"))` and carry `a` and `b` with `g.a.min()` and `g.b.min()`. Use this only if neither column contains the separator `\|` or equals the NULL marker `"<null>"`, or different groups merge |
| `r.x.n_unique()`, `g.x.n_unique()` | `t.distinct("x").count()`; per group `t.distinct("g", "x").group_by("g").agg(n=lambda g: g.x.count())`. `distinct` keeps NULL as a value, and `g.x.count()` skips it |
| `.agg((r.x > 0).sum())` | `n=lambda g: count_if(g.x > 0)` |
| `.aggregate`, `.describe()`, `.assign`, `.with_column` | `.agg`, no equivalent, `.derive`, `.derive` |
| `.over(partition_by=["a", "b"], order_by=["x", "y"])` | one column each. For several order columns, `t.sort("a", "x", "y")` and leave `order_by` out: the window follows the declared order |
| `concat_ws` from `seqframe` | `from seqframe.expr import concat_ws`, then `concat_ws("-", r.a, r.b)`. It skips NULLs |
| `cast(int)`, `cast(float)`, `cast("int")`, `cast("float")` | a type name in quotes: `cast("int64")`, `cast("float64")`, `cast("string")`, `cast("bool")`, `cast("date")`. There is no cast to a timestamp |
| `is None` or `is not None` in a `def` function that a lambda calls or that you pass to `derive` or `filter`, even on a plain Python value | `r.x.is_null()` for a column. Test a Python value before you write the lambda, see below |
| `pct_change(partition_by=...)` | `r.x / r.x.shift(1, partition_by=...) - 1` |

SeqFrame inspects these functions and refuses both tests wherever they stand in them. When a function takes an optional argument, let it return the lambda, and test the argument outside:

```python
from seqframe.expr import concat_ws

def above(floor=None):
    if floor is None:
        return lambda r: r.close.is_not_null()
    return lambda r: r.close > floor

labels = prices.filter(above(50)).derive(
    label=lambda r: concat_ws("-", r.symbol, r.day),
    whole=lambda r: r.close.cast("int64"),
)
print(prices.filter(above()).count(), labels.select("label", "whole").to_dicts())
```

```text
7 [{'label': 'B-2', 'whole': 55}]
```

An unknown method name is accepted when written and refused when the plan is built, sometimes with advice that does not apply. If an error mentions a name you guessed, look it up in [references/api.md](references/api.md) instead of trying variants.

## Core recipes

**First or top rows per group.** `row_number` gives exactly `n`; `rank` keeps ties.

```python
top = (
    prices.derive(rn=lambda r: row_number().over(partition_by="symbol", order_by="close", descending=True))
    .filter(lambda r: r.rn <= 1)
    .sort("symbol")
)
print(top.select("symbol", "close").to_dicts())
```

```text
[{'symbol': 'A', 'close': 12.0}, {'symbol': 'B', 'close': 55.0}]
```

**Aggregation.** The result has no row order, so sort it.

```python
stats = prices.group_by("symbol").agg(
    n=lambda g: g.count(),
    avg=lambda g: g.close.mean(),
).sort("symbol")
print(stats.to_dicts())
```

```text
[{'symbol': 'A', 'n': 4, 'avg': 9.75}, {'symbol': 'B', 'n': 3, 'avg': 49.666666666666664}]
```

To summarize the whole table, call `agg` on the table itself. It takes the same keyword lambdas and returns one row, also when no row is left.

```python
print(prices.agg(n=lambda g: g.count(), high=lambda g: g.close.max(), above_20=lambda g: count_if(g.close > 20)).to_dicts())
```

```text
[{'n': 7, 'high': 55.0, 'above_20': 3}]
```

**Joins.** After an `inner` or `left` join the key named in `on` appears once. After a `right` or `full` join it appears twice, and a row found only in the right table has its key in `<key>_right` and NULL in `<key>`. Any other column that both tables have arrives a second time as `<name>_right`, and `asof_join` keeps the right table's `by` and `on` columns that way too. A later join that would create the same name again raises "Join suffix collision". So take only the columns you need from the right table, rename those that clash, and drop the `_right` copies before the next join.

```python
trades = SeqFrame.from_dict({"id": [1, 2], "symbol": ["A", "B"], "day": [3, 2]})
names = SeqFrame.from_dict({"symbol": ["A", "B"], "name": ["Alpha", "Beta"], "day": [0, 0]})
priced = trades.sort("day").asof_join(prices.sort("day"), on="day", by="symbol", strategy="backward")
print(priced.columns)
full = (
    priced.drop("symbol_right", "day_right")
    .join(names.select("symbol", "name"), on="symbol", how="left")
    .sort("id")
)
print(full.to_dicts())
```

```text
['id', 'symbol', 'day', 'symbol_right', 'day_right', 'close']
[{'id': 1, 'symbol': 'A', 'day': 3, 'close': 8.0, 'name': 'Alpha'}, {'id': 2, 'symbol': 'B', 'day': 2, 'close': 55.0, 'name': 'Beta'}]
```

After a `full` join, build one key from the two before you drop the copy:

```python
sectors = SeqFrame.from_dict({"symbol": ["B", "C"], "sector": ["Tech", "Energy"]})
both = (
    names.select("symbol", "name")
    .join(sectors, on="symbol", how="full")
    .derive(key=lambda r: coalesce(r.symbol, r.symbol_right))
    .drop("symbol", "symbol_right")
    .sort("key")
)
print(both.to_dicts())
```

```text
[{'name': 'Alpha', 'sector': None, 'key': 'A'}, {'name': 'Beta', 'sector': 'Tech', 'key': 'B'}, {'name': None, 'sector': 'Energy', 'key': 'C'}]
```

**Runs.** Number the runs with a flag and a running sum, then aggregate each one.

```python
runs = (
    prices.sort("symbol", "day")
    .derive(up=lambda r: (r.close > r.close.shift(1, partition_by="symbol")).fill_null(False))
    .derive(new=lambda r: if_else(
        ((r.symbol != r.symbol.shift(1)) | (r.up != r.up.shift(1))).fill_null(True), 1, 0))
    .derive(run=lambda r: r.new.cum_sum())
    .group_ordered(lambda r: r.run)
    .agg(lambda g: {"symbol": g.first().symbol, "up": g.first().up, "start": g.first().day, "days": g.count()})
    .sort("symbol", "start")
)
print([tuple(row.values()) for row in runs.to_dicts()])
```

```text
[('A', False, 1, 3), ('A', True, 4, 1), ('B', False, 1, 1), ('B', True, 2, 1), ('B', False, 3, 1)]
```

Aggregates on `group_ordered(...)` take one lambda that returns a dict, with `g.count()`, `g.first().col`, `g.last().col` and `g.sum("col")`. `group_by(...).agg` takes keyword lambdas with `g.col.sum()`. The two forms do not mix, and neither accepts arithmetic between aggregates: derive it afterwards.

More patterns, each runnable: sessions, streak entry points, funnels, as-of joins with a staleness limit, interval merging, drawdown, gaps in dates and stateful rules are in [references/sequence-patterns.md](references/sequence-patterns.md).

## Execution

Transforms build a plan. `count`, `len`, `show`, `to_*`, `write_*`, iteration, and **displaying a table in a notebook or REPL** execute it, each time from the source.

- Look at `t.schema` and `t.sort_keys` first. They execute nothing.
- To see data, use `t.head(5).to_dicts()`. Do not end a notebook cell with a table: displaying it runs the whole query four times.
- When several later steps read one intermediate result and it fits in memory, call `.collect()` on it once.
- A running query cannot be interrupted in 0.3.0. Test on a small slice or one symbol first. See [references/performance.md](references/performance.md).

## Before you report a result

1. The row count and the date range are what the task implies.
2. For one group, print the input rows with every derived column and check two or three by hand, including the group's first row.
3. For a headline number, recompute it on a small slice in plain Python or pandas.
4. State the choices that change the number: full or partial windows, ties, NULLs, how missing dates are treated.

## References

- [api.md](references/api.md): every public name with its signature. Names marked † go away in v0.5; prefer unmarked ones.
- [ordering.md](references/ordering.md): what keeps, drops or needs the declared order; ties; NULL placement. Read it on a `SortRequiredError`.
- [sequence-patterns.md](references/sequence-patterns.md): runnable patterns for ordered data.
- [performance.md](references/performance.md): what executes when, and large inputs.
- [notebook.md](references/notebook.md): working in Jupyter or through a notebook tool.
- [application.md](references/application.md): SeqFrame in a package, service or scheduled job: functions, tests, processes, upgrades. Read it before you add a query to a code base.
