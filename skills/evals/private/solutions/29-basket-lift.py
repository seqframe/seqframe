"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame

bought = (
    SeqFrame.read_parquet("receipt_lines.parquet").sort("receipt", "product")
    .derive(key=lambda r: r.receipt.cast("string").s.concat("|", r.product))
    .group_by("key").agg(receipt=lambda g: g.receipt.min(), product=lambda g: g.product.min(), qty=lambda g: g.qty.sum())
    .filter(lambda r: r.qty > 0).select("receipt", "product").collect()
)
n = bought.distinct("receipt").count()
alone = bought.group_by("product").agg(times=lambda g: g.count())
result = (
    bought.join(bought, on="receipt", suffix="_b").filter(lambda r: r.product < r.product_b)
    .derive(pair=lambda r: r.product.s.concat("|", r.product_b))
    .group_by("pair").agg(a=lambda g: g.product.min(), b=lambda g: g.product_b.min(), both=lambda g: g.count())
    .filter(lambda r: r.both >= 25)
    .join(alone.rename(product="a", times="times_a"), on="a").join(alone.rename(product="b", times="times_b"), on="b")
    .derive(lift=lambda r: r.both * n / (r.times_a * r.times_b))
    .select("a", "b", "both", "lift")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
