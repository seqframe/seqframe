"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, rank, when

customers = (
    SeqFrame.read_parquet("purchases.parquet").filter(lambda r: r.status != "cancelled")
    .group_by("customer")
    .agg(last=lambda g: g.date.max(), orders=lambda g: g.date.count(), amount=lambda g: g.amount.sum())
    .collect()
)
n = customers.count()
# rank() - 1 is the number of customers with a strictly smaller value.
result = (
    customers
    .derive(
        worse_r=lambda r: rank().over(order_by="last"), worse_f=lambda r: rank().over(order_by="orders"),
        worse_m=lambda r: rank().over(order_by="amount"))
    .derive(r=lambda r: (r.worse_r - 1) * 4 // n + 1, f=lambda r: (r.worse_f - 1) * 4 // n + 1,
            m=lambda r: (r.worse_m - 1) * 4 // n + 1)
    .derive(segment=lambda r: when((r.r >= 3) & (r.f >= 3) & (r.m >= 3), "champion")
            .when((r.r >= 3) & (r.f == 1), "new").when((r.r <= 2) & (r.m >= 3), "at risk").otherwise("other"))
    .group_by("segment").agg(customers=lambda g: g.count(), revenue=lambda g: g.amount.sum())
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
