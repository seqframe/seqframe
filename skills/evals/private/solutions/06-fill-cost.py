import json
import os

from seqframe import SeqFrame, if_else

quotes = SeqFrame.read_parquet("quotes.parquet").sort("ms")
out = (
    SeqFrame.read_parquet("fills.parquet").sort("ms")
    .asof_join(quotes, on="ms", by="sym", strategy="backward")
    .derive(cost=lambda r: if_else(r.ms - r.ms_right <= 10_000, r.px - (r.bid + r.ask) / 2, None))
    .derive(no=lambda r: if_else(r.cost.is_null(), 1, 0))
    .group_by("sym")
    .agg(fills=lambda g: g.count(), unpriced=lambda g: g.no.sum(), avg_cost=lambda g: g.cost.mean())
    .sort("sym")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
