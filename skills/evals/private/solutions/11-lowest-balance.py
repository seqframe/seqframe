import json
import os

from seqframe import SeqFrame, count_if

out = (
    SeqFrame.read_parquet("ledger.parquet").sort("account", "ts", "seq")
    .derive(balance=lambda r: r.amount.cum_sum(partition_by="account"))
    .group_by("account")
    .agg(lowest=lambda g: g.balance.min(), postings_below=lambda g: count_if(g.balance < 0))
    .sort("account")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
