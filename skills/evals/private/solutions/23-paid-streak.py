"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

JUNE = 2026 * 12 + 5
runs = (
    SeqFrame.read_parquet("charges.parquet")
    .derive(m=lambda r: r.date.dt.year() * 12 + r.date.dt.month() - 1)
    .derive(key=lambda r: r.member.str.concat("|", r.m.cast("string")))
    .group_by("key").agg(member=lambda g: g.member.min(), m=lambda g: g.m.min(), total=lambda g: g.amount.sum())
    .filter(lambda r: r.total > 0)
    .sort("member", "m")
    .derive(before=lambda r: r.m.shift(1, partition_by="member"))
    .derive(new=lambda r: if_else(r.before.is_null() | (r.m - r.before > 1), 1, 0))
    .derive(run=lambda r: r.new.cum_sum())
    .group_by("run").agg(member=lambda g: g.member.min(), start=lambda g: g.m.min(), end=lambda g: g.m.max(),
                         length=lambda g: g.count())
    .derive(now=lambda r: if_else((r.start <= JUNE) & (r.end >= JUNE), r.length, 0))
)
longest = runs.group_by("member").agg(longest=lambda g: g.length.max(), current=lambda g: g.now.max())
result = (
    runs.join(longest, on="member", suffix="_all").filter(lambda r: r.length == r.longest)
    .group_by("member").agg(longest=lambda g: g.longest.max(), start=lambda g: g.start.min(),
                            current=lambda g: g.current.max())
    .sort("member")
)
rows = [{"member": r["member"], "longest": r["longest"], "longest_from": f"{r['start'] // 12}-{r['start'] % 12 + 1:02d}",
         "current": r["current"]} for r in result.to_dicts()]

with open(os.environ["RESULT"], "w") as f:
    json.dump(rows, f)
