import json
import os

from seqframe import SeqFrame, if_else

out = (
    SeqFrame.read_parquet("clicks.parquet").sort("visitor", "at")
    .derive(before=lambda r: r.at.shift(1, partition_by="visitor"),
            left=lambda r: r.kind.shift(1, partition_by="visitor") == "logout")
    .derive(gap=lambda r: r.at.dt.diff(r.before, unit="second"))
    .derive(new=lambda r: if_else(
        r.gap.is_null() | (r.gap > 1200) | (r.left & (r.gap > 300)), 1, 0))
    .derive(sid=lambda r: r.new.cum_sum())
    .group_ordered(lambda r: r.sid)
    .agg(lambda g: {"visitor": g.first().visitor, "start": g.first().at, "end": g.last().at})
    .derive(seconds=lambda r: r.end.dt.diff(r.start, unit="second"))
    .group_by("visitor").agg(sessions=lambda g: g.count(), longest_s=lambda g: g.seconds.max())
    .sort("visitor")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
