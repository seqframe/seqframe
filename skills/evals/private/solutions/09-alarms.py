import json
import os

from seqframe import SeqFrame, count_if

out = (
    SeqFrame.read_parquet("alarms.parquet").sort("rule", "sec")
    .fold(lambda last, r: r["sec"] if last is None or r["sec"] - last > 600 else last,
          init=None, into="last", partition_by="rule")
    .group_by("rule").agg(sent=lambda g: count_if(g.last == g.sec)).sort("rule")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(out.to_dicts(), f, default=str)
