import json
import os

from seqframe import SeqFrame, row_number

out = (
    SeqFrame.read_parquet("nav.parquet").sort("fund", "date")
    .derive(peak=lambda r: r.nav.cum_max(partition_by="fund"))
    .derive(max_drawdown=lambda r: r.nav / r.peak - 1, bottom=lambda r: r.date)
    .sort("fund", "max_drawdown", "date")
    .derive(rn=lambda r: row_number().over(partition_by="fund"))
    .filter(lambda r: r.rn == 1)
    .select("fund", "max_drawdown", "bottom")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
