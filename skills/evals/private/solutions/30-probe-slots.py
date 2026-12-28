"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

slots = (
    SeqFrame.read_parquet("probes.parquet")
    .derive(slot=lambda r: r.sec // 600)
    .sort("probe", "slot")
    .derive(new=lambda r: if_else(
        ((r.probe != r.probe.shift(1)) | (r.slot != r.slot.shift(1))).fill_null(True), 1, 0))
    .derive(run=lambda r: r.new.cum_sum())
    .group_by("run").agg(probe=lambda g: g.probe.min(), slot=lambda g: g.slot.min(), mean=lambda g: g.temp.mean())
    .sort("probe", "slot")
    .derive(gap=lambda r: (r.slot.shift(-1, partition_by="probe") - r.slot - 1).fill_null(0),
            after=lambda r: r.mean.shift(-1, partition_by="probe"))
    # The points of a line between two slots average to the middle of its ends.
    .derive(added=lambda r: if_else(r.gap.between(1, 3), r.gap, 0))
    .derive(extra=lambda r: if_else(r.added > 0, r.added * (r.mean + r.after) / 2, 0.0))
)
result = (
    slots.group_by("probe")
    .agg(measured=lambda g: g.count(), filled=lambda g: g.added.sum(), total=lambda g: g.mean.sum(),
         more=lambda g: g.extra.sum(), longest_gap=lambda g: g.gap.max())
    .derive(avg_temp=lambda r: (r.total + r.more) / (r.measured + r.filled))
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
