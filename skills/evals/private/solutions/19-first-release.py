"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

releases = (
    SeqFrame.read_parquet("releases.parquet")
    .derive(m=lambda r: r.month.dt.year() * 12 + r.month.dt.month())
    .select("series", "m", "published", "value").sort("series", "m", "published")
    .derive(run_before=lambda r: r.m.shift(1, partition_by="series"),
            run_after=lambda r: r.m.shift(-1, partition_by="series"))
)
first = releases.filter(lambda r: r.run_before.is_null() | (r.run_before != r.m)).select("series", "m", "published", "value")
last = releases.filter(lambda r: r.run_after.is_null() | (r.run_after != r.m)).select("series", "m", "value")
# Move a month's values to the month after it, to find them as "the month before".
known = releases.derive(m=lambda r: r.m + 1).select("series", "m", "published", "value").rename({"value": "base"})
final_base = last.derive(m=lambda r: r.m + 1).rename({"value": "final_base"})
pairs = (
    first.sort("published")
    .asof_join(known.sort("published"), on="published", by=["series", "m"], strategy="backward")
    .filter(lambda r: r.base.is_not_null())
    .select("series", "m", "value", "base")
    .join(last.rename({"value": "final"}), on=["series", "m"]).join(final_base, on=["series", "m"])
    .derive(then=lambda r: r.value / r.base - 1, now=lambda r: r.final / r.final_base - 1)
    .derive(revision=lambda r: r.now - r.then,
            changed=lambda r: if_else(if_else(r.then > 0, 1, 0) != if_else(r.now > 0, 1, 0), 1, 0))
)
result = pairs.group_by("series").agg(
    months=lambda g: g.count(), sign_changes=lambda g: g.changed.sum(), avg_revision=lambda g: g.revision.mean())

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("series").to_dicts(), f)
