import json
import os

from seqframe import SeqFrame

events = SeqFrame.read_parquet("funnel.parquet").filter(lambda r: r.event != "help").sort("uid", "n")
hits = events.search_pattern(
    lambda r: r.event == "view", lambda r: r.event == "cart", lambda r: r.event == "order",
    partition_by="uid",
)
row = {
    "viewers": events.filter(lambda r: r.event == "view").distinct("uid").count(),
    "converted": hits.distinct("uid").count(),
}
with open(os.environ["RESULT"], "w") as f:
    json.dump([row], f)
