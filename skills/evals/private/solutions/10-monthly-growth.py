import json
import os

from seqframe import SeqFrame, if_else

out = (
    SeqFrame.read_parquet("monthly.parquet")
    .derive(idx=lambda r: r.year * 12 + r.month)
    .sort("product", "idx")
    .derive(prev=lambda r: r.units.shift(1, partition_by="product"),
            step=lambda r: r.idx.diff(1, partition_by="product"))
    .derive(growth=lambda r: if_else(r.step == 1, r.units / r.prev - 1, None))
    .group_by("product").agg(months=lambda g: g.growth.count(), best_growth=lambda g: g.growth.max())
    .sort("product")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
