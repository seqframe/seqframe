"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

raw = SeqFrame.read_parquet("raw_prices.parquet").derive(next_day=lambda r: r.date.dt.add(days=1))
splits = (
    SeqFrame.read_parquet("splits.parquet").sort("symbol", "date", desc=[False, True])
    .fold(lambda product, r: product * r.ratio, init=1, into="factor", partition_by="symbol")
    .select("symbol", "date", "factor").rename({"date": "split"}).sort("split")
)
prices = (
    raw.sort("next_day").asof_join(splits, left_on="next_day", right_on="split", by="symbol", strategy="forward")
    .derive(price=lambda r: r.close / r.factor.fill_null(1))
    .sort("symbol", "date")
    .derive(high=lambda r: r.price.cum_max(partition_by="symbol"))
    .derive(fall=lambda r: r.price / r.high - 1, high_day=lambda r: if_else(r.price == r.high, r.date, None))
    .derive(peak_day=lambda r: r.high_day.cum_max(partition_by="symbol"))
    .select("symbol", "date", "price", "high", "fall", "peak_day")
)
worst = prices.group_by("symbol").agg(max_drawdown=lambda g: g.fall.min())
low = (
    prices.join(worst, on="symbol").filter(lambda r: r.fall == r.max_drawdown)
    .sort("symbol", "date").derive(again=lambda r: r.date.shift(1, partition_by="symbol"))
    .filter(lambda r: r.again.is_null())
    .select("symbol", "max_drawdown", "peak_day", "date", "high").rename({"date": "low_day", "high": "target"})
)
recovered = (
    prices.select("symbol", "date", "price").join(low.select("symbol", "low_day", "target"), on="symbol")
    .filter(lambda r: (r.date > r.low_day) & (r.price >= r.target))
    .group_by("symbol").agg(recovered=lambda g: g.date.min())
)
result = low.drop("target").join(recovered, on="symbol", how="left").sort("symbol")

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
