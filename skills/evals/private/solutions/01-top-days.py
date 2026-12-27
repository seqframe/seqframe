import json
import os

from seqframe import SeqFrame, rank

out = (
    SeqFrame.read_parquet("store_sales.parquet")
    .derive(rk=lambda r: rank().over(partition_by="store", order_by="revenue", descending=True))
    .filter(lambda r: r.rk <= 3)
    .sort("store", "day")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
