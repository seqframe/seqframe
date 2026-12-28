# Order in SeqFrame

A table has a declared order after `sort(...)` or `assume_sorted(...)`. `t.sort_keys` shows it as `(column, descending)` pairs, or `None`, without executing anything.

## What needs it

These raise `SortRequiredError` without a declared order: `shift`, `diff`, `rolling`, `pct_change`, `cum_*`, a ranking or window without its own `order_by`, `group_ordered`, `fold`, `search_pattern`, and `first()` or `last()` in an aggregation.

`head`, `slice` and `search_first` do not raise, but without a declared order they can return any rows, and different ones on each run. Sort first.

## What keeps it and what drops it

| Step | Declared order afterwards |
|---|---|
| `filter`, `head`, `slice`, `tail` | kept |
| `derive` | kept; overwriting a sort key drops that key and every key after it |
| `rename`, `collect` | kept; a renamed sort key keeps its place under the new name |
| `select`, `drop` | removing a sort key drops that key and every key after it |
| `group_by().agg()`, `group_ordered().agg()`, `join`, `asof_join`, `step` | dropped: sort the result |
| `semi_join`, `anti_join` | the left table's order is kept |

Losing a later key raises no error. After `sort("symbol", "date")`, dropping `date` leaves `[('symbol', False)]`, so `shift(1, partition_by="symbol")` still runs, but the rows within a symbol have no defined order. Compute windows before you drop or overwrite a sort key.

```python
from seqframe import SeqFrame, row_number

t = SeqFrame.from_dict({"g": ["a", "a", "b"], "i": [1, 2, 1], "x": [5, 7, 9]}).sort("g", "i")
print(t.derive(y=lambda r: r.x + 1).filter(lambda r: r.x > 5).sort_keys)
print(t.select("i", "x").sort_keys)
print(t.drop("i").sort_keys)
print(t.group_by("g").agg(s=lambda g: g.x.sum()).sort_keys)
```

```text
[('g', False), ('i', False)]
None
[('g', False)]
None
```

## Sort keys

- `sort("symbol", "day")` ascending; `sort("amount", desc=True)`; `sort("symbol", "amount", desc=[False, True])`.
- NULL sorts last in both directions unless `nulls_last=False`.
- `sort(lambda r: r.x * 2)` sorts the rows but declares no order. Derive the key as a column and sort by its name.
- `assume_sorted(...)` is not checked. A wrong claim gives wrong results. Use it only when the producer guarantees the order, for example a Parquet file written from a sorted table.

## Ties

Rows equal on every sort key have no fixed order in most later steps, above all in a window with `partition_by`. If the order of tied rows changes the answer (running balances, `shift`, `first`), add a column that breaks the tie:

```python
ledger = SeqFrame.from_dict({
    "account": ["x", "x", "x"], "ts": [1, 1, 2], "seq": [2, 1, 3], "delta": [-50, 80, 10],
})
balance = ledger.sort("account", "ts", "seq").derive(b=lambda r: r.delta.cum_sum(partition_by="account"))
print([row["b"] for row in balance.to_dicts()])
```

```text
[80, 30, 40]
```

If the data has no such column, say in the result that the order of tied rows is undefined.

## A window with its own order

`.over(partition_by=..., order_by=...)` gives one window its own order without sorting the table. It works for `row_number`, `rank`, `dense_rank`, `ntile`, `shift`, `rolling`, `diff` and `cum_*`, not for `mean`, `sum` and other aggregates.

`partition_by` and `order_by` each take one column or expression, not a list. To order a window by several columns, sort the table by the group and then by those columns, and leave `order_by` out. `sort` takes a direction per column:

```python
scores = SeqFrame.from_dict({
    "team": ["x", "x", "x", "y"], "points": [7, 9, 9, 4], "day": [1, 3, 2, 1],
})
best = (
    scores.sort("team", "points", "day", desc=[False, True, False])
    .derive(rn=lambda r: row_number().over(partition_by="team"))
    .filter(lambda r: r.rn == 1)
)
print(best.select("team", "points", "day").to_dicts())
```

```text
[{'team': 'x', 'points': 9, 'day': 2}, {'team': 'y', 'points': 4, 'day': 1}]
```
