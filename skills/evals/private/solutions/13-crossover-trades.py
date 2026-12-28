"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

bars = SeqFrame.read_parquet("bars.parquet").sort("symbol", "date")
signals = (
    bars.derive(fast=lambda r: r.close.rolling(5, partition_by="symbol").mean(),
                slow=lambda r: r.close.rolling(20, partition_by="symbol").mean(),
                n=lambda r: r.close.rolling(20, partition_by="symbol").count())
    .derive(above=lambda r: if_else(r.n == 20, if_else(r.fast > r.slow, 1, 0), None))
    .derive(before=lambda r: r.above.shift(1, partition_by="symbol"))
    .derive(signal=lambda r: ((r.above == 1) & (r.before == 0)).fill_null(False))
    .derive(buy=lambda r: r.signal.shift(1, partition_by="symbol").fill_null(False))
)


def trade(state, row):
    """state = [buy price or 0, days held, return of the trade sold on this row or None]"""
    price, held, _ = state
    if price:
        if row.close <= 0.96 * price or held == 9:
            return [0.0, -1.0, row.close / price - 1]  # a signal on the day of the sale does not count
        return [price, held + 1, None]
    if row.buy and held != -1:
        return [row.close, 0.0, None]
    return [0.0, 0.0, None]


# The state holds three values, so take the return out of it before going on.
held = signals.fold(trade, init=[0.0, 0.0, None], into="state", partition_by="symbol")
sold = SeqFrame.from_arrow(held.select("symbol").to_arrow().append_column(
    "ret", [[s[2] for s in held.to_arrow()["state"].to_pylist()]]))
result = sold.group_by("symbol").agg(trades=lambda g: g.ret.count(), avg_return=lambda g: g.ret.mean())

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("symbol").to_dicts(), f)
