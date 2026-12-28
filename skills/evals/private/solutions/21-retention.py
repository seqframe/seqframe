"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame

JUNE = 2026 * 12 + 5
active = (
    SeqFrame.read_parquet("orders.parquet")
    .derive(m=lambda r: r.date.dt.year() * 12 + r.date.dt.month() - 1)
    .distinct("customer", "m").select("customer", "m")
)
first = active.group_by("customer").agg(cohort=lambda g: g.m.min())
sizes = first.group_by("cohort").agg(customers=lambda g: g.count())
later = (
    active.join(first, on="customer")
    .derive(key=lambda r: r.cohort * 100 + r.m - r.cohort)
    .group_by("key").agg(active=lambda g: g.count())
)
steps = [sizes.derive(months_later=lambda r, k=k: r.cohort * 0 + k) for k in (1, 2, 3)]
result = (
    steps[0].concat(steps[1]).concat(steps[2])
    .filter(lambda r: r.cohort + r.months_later < JUNE)
    .derive(key=lambda r: r.cohort * 100 + r.months_later)
    .join(later, on="key", how="left")
    .derive(active=lambda r: r.active.fill_null(0))
    .sort("cohort", "months_later")
)
rows = [{"cohort": f"{r['cohort'] // 12}-{r['cohort'] % 12 + 1:02d}", "months_later": r["months_later"],
         "customers": r["customers"], "active": r["active"]} for r in result.to_dicts()]

with open(os.environ["RESULT"], "w") as f:
    json.dump(rows, f)
