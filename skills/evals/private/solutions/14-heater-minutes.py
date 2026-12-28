"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

tanks = SeqFrame.read_parquet("tanks.parquet").sort("tank", "minute")


def heater(on, row):
    if row.temp is None or 18 <= row.temp <= 21:
        return on
    return int(row.temp < 18)


result = (
    tanks.fold(heater, init=0, into="on", partition_by="tank")
    .derive(before=lambda r: r.on.shift(1, default=0, partition_by="tank"),
            until=lambda r: r.minute.shift(-1, partition_by="tank"))
    .derive(length=lambda r: (r.until - r.minute).fill_null(0))
    .derive(counted=lambda r: if_else(r.on == 1, if_else(r.length > 15, 15, r.length), 0),
            start=lambda r: if_else((r.on == 1) & (r.before == 0), 1, 0))
    .group_by("tank").agg(starts=lambda g: g.start.sum(), minutes_on=lambda g: g.counted.sum())
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("tank").to_dicts(), f)
