"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, row_number

market = SeqFrame.read_parquet("market.parquet").sort("date").derive(i=lambda r: row_number().over(order_by="date"))
news = (
    SeqFrame.read_parquet("news.parquet").sort("date")
    .asof_join(market.select("date", "i"), on="date", strategy="forward")
    .derive(start=lambda r: r.i - 1, end=lambda r: r.i + 5)
    .select("news_id", "stock", "kind", "start", "end")
)
closes = SeqFrame.read_parquet("stocks.parquet").join(market, on="date").select("stock", "i", "close")
used = news
for at in ("start", "end"):
    side = closes.rename({"i": f"{at}_i", "close": f"{at}_close"}).sort(f"{at}_i")
    level = market.select("i", "level").rename({"i": at, "level": f"{at}_level"})
    used = (
        used.filter(lambda r, at=at: getattr(r, at).is_not_null()).join(level, on=at)
        .sort(at).asof_join(side, left_on=at, right_on=f"{at}_i", by="stock", strategy="backward")
        .filter(lambda r, at=at: getattr(r, at) - getattr(r, f"{at}_i") <= 3)
        .drop("stock_right")
    )
used = used.derive(excess=lambda r: r.end_close / r.start_close - r.end_level / r.start_level)
result = (
    news.group_by("kind").agg(events=lambda g: g.count())
    .join(used.group_by("kind").agg(used=lambda g: g.count(), avg_excess=lambda g: g.excess.mean()), on="kind")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("kind").to_dicts(), f)
