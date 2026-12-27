import json
import os

from seqframe import SeqFrame, if_else

out = (
    SeqFrame.read_parquet("prices.parquet").sort("symbol", "date")
    .derive(ma=lambda r: r.close.rolling(20, partition_by="symbol").mean(),
            n=lambda r: r.close.rolling(20, partition_by="symbol").count())
    .derive(above=lambda r: if_else((r.n == 20) & (r.close > 1.01 * r.ma), 1, 0))
    .group_by("symbol").agg(days=lambda g: g.above.sum()).sort("symbol")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
