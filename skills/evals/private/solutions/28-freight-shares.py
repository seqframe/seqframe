"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else, row_number

parcels = SeqFrame.read_parquet("parcels.parquet")
weights = parcels.group_by("shipment").agg(total=lambda g: g.weight.sum())
result = (
    parcels.join(weights, on="shipment").join(SeqFrame.read_parquet("freight.parquet"), on="shipment")
    .derive(w=lambda r: if_else(r.total == 0, 1, r.weight))
    .sort("shipment", "line")
    .drop("total")
)
whole = result.group_by("shipment").agg(whole=lambda g: g.w.sum())
result = (
    result.join(whole, on="shipment")
    .derive(share=lambda r: r.cents * r.w // r.whole, cut=lambda r: r.cents * r.w % r.whole)
)
given = result.group_by("shipment").agg(given=lambda g: g.share.sum())
result = (
    result.join(given, on="shipment")
    .sort("shipment", "cut", "line", desc=[False, True, False])
    .derive(place=lambda r: row_number().over(partition_by="shipment"))
    .derive(carried=lambda r: r.share + if_else(r.place <= r.cents - r.given, 1, 0))
    .group_by("product").agg(lines=lambda g: g.count(), cents=lambda g: g.carried.sum())
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
