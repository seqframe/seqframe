"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

result = (
    SeqFrame.read_parquet("trades.parquet")
    .derive(sec=lambda r: r.ts.dt.hour() * 3600 + r.ts.dt.minute() * 60 + r.ts.dt.second(), day=lambda r: r.ts.cast("date32"))
    .filter(lambda r: r.sec.between(34200, 41400) | r.sec.between(46800, 54000))
    .derive(slot=lambda r: if_else((r.sec == 41400) | (r.sec == 54000), r.sec - 1, r.sec) // 900 * 15)
    .sort("symbol", "ts", "seq")
    .derive(new=lambda r: if_else(
        ((r.symbol != r.symbol.shift(1)) | (r.day != r.day.shift(1)) | (r.slot != r.slot.shift(1))).fill_null(True), 1, 0))
    .derive(bar=lambda r: r.new.cum_sum())
    .group_ordered(lambda r: r.bar)
    .agg(lambda g: {
        "symbol": g.first().symbol, "day": g.first().day, "start": g.first().slot, "open": g.first().price,
        "high": g.max("price"), "low": g.min("price"), "close": g.last().price, "volume": g.sum("qty")})
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
