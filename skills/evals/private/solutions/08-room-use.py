import json
import os

from seqframe import SeqFrame, if_else

out = (
    SeqFrame.read_parquet("bookings.parquet").sort("room", "begin", "finish")
    .derive(so_far=lambda r: r.finish.cum_max(partition_by="room"))
    .derive(before=lambda r: r.so_far.shift(1, partition_by="room"))
    .derive(new=lambda r: if_else(r.before.is_null() | (r.begin > r.before), 1, 0))
    .derive(block=lambda r: r.new.cum_sum())
    .group_ordered(lambda r: r.block)
    .agg(lambda g: {"room": g.first().room, "a": g.first().begin, "b": g.max("finish")})
    .derive(length=lambda r: r.b - r.a)
    .group_by("room").agg(blocks=lambda g: g.count(), minutes=lambda g: g.length.sum())
    .sort("room")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
