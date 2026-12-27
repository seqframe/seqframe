import json
import os

from seqframe import SeqFrame, if_else, row_number

out = (
    SeqFrame.read_parquet("sensors.parquet").sort("sensor", "tick")
    .derive(hot=lambda r: (r.temp > 75).fill_null(False))
    .derive(new=lambda r: if_else(
        ((r.sensor != r.sensor.shift(1)) | (r.hot != r.hot.shift(1))).fill_null(True), 1, 0))
    .derive(run=lambda r: r.new.cum_sum())
    .filter(lambda r: r.hot)
    .group_ordered(lambda r: r.run)
    .agg(lambda g: {"sensor": g.first().sensor, "longest": g.count(), "start_tick": g.first().tick})
    .sort("sensor", "longest", "start_tick", desc=[False, True, False])
    .derive(rn=lambda r: row_number().over(partition_by="sensor"))
    .filter(lambda r: r.rn == 1)
    .drop("rn")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
