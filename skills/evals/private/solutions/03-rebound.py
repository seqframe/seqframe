import json
import os

from seqframe import SeqFrame, if_else

out = (
    SeqFrame.read_parquet("prices.parquet").sort("symbol", "date")
    .derive(down=lambda r: (r.close < r.close.shift(1, partition_by="symbol")).fill_null(False),
            fwd=lambda r: r.close.shift(-5, partition_by="symbol") / r.close - 1)
    .derive(new=lambda r: if_else(
        ((r.symbol != r.symbol.shift(1)) | (r.down != r.down.shift(1))).fill_null(True), 1, 0),
        one=lambda r: if_else(r.down, 1, 0))
    .derive(run=lambda r: r.new.cum_sum())
    .derive(length=lambda r: r.one.cum_sum(partition_by="run"))
    .filter(lambda r: r.length == 4)
    .agg(signals=lambda g: g.fwd.count(), avg_return=lambda g: g.fwd.mean())
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
