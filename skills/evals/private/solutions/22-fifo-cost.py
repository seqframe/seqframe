"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame

# Number each item's units from 0 in the order they arrive. The units leave in the same order, so
# an issue takes the units from `start` to `end`, whatever happens in between.
receipts = (
    SeqFrame.read_parquet("receipts.parquet").sort("item", "n")
    .derive(paid=lambda r: r.qty * r.unit_cost)
    .derive(end=lambda r: r.qty.cum_sum(partition_by="item"), paid_end=lambda r: r.paid.cum_sum(partition_by="item"))
    .derive(unit=lambda r: r.end - r.qty, paid_before=lambda r: r.paid_end - r.paid)
    .select("item", "unit", "paid_before", "unit_cost").sort("unit")
)
issues = (
    SeqFrame.read_parquet("issues.parquet").sort("item", "n")
    .derive(end=lambda r: r.qty.cum_sum(partition_by="item"))
    .derive(start=lambda r: r.end - r.qty, m=lambda r: r.date.dt.year() * 12 + r.date.dt.month() - 1)
    .select("item", "m", "qty", "start", "end")
)


def add_value(table, column, name):
    """Add what the item's first `column` units cost."""
    return (
        table.sort(column).asof_join(receipts, left_on=column, right_on="unit", by="item", strategy="backward")
        .derive(**{name: lambda r: r.paid_before + (getattr(r, column) - r.unit) * r.unit_cost})
        .drop("item_right", "unit", "paid_before", "unit_cost")
    )


result = (
    add_value(add_value(issues, "start", "v0"), "end", "v1")
    .derive(cost=lambda r: r.v1 - r.v0)
    .sort("item", "m")
    .derive(key=lambda r: r.item.str.concat("|", r.m.cast("string")))
    .group_by("key").agg(item=lambda g: g.item.min(), m=lambda g: g.m.min(), units=lambda g: g.qty.sum(),
                         cost=lambda g: g.cost.sum())
    .sort("item", "m")
)
rows = [{"item": r["item"], "month": f"{r['m'] // 12}-{r['m'] % 12 + 1:02d}", "units": r["units"], "cost": r["cost"]}
        for r in result.to_dicts()]

with open(os.environ["RESULT"], "w") as f:
    json.dump(rows, f)
