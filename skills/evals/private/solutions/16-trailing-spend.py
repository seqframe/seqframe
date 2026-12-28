"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame

payments = SeqFrame.read_parquet("payments.parquet").sort("customer", "date")
days = (
    payments.derive(total=lambda r: r.amount.cum_sum(partition_by="customer"),
                    following=lambda r: r.date.shift(-1, partition_by="customer"))
    # The last row of a day holds the total up to the end of that day.
    .filter(lambda r: r.following.is_null() | (r.following != r.date))
    .derive(before=lambda r: r.date.dt.add(days=-30))
    .select("customer", "date", "before", "total")
)
earlier = days.select("customer", "date", "total").rename({"date": "until", "total": "old"}).sort("until")
spend = (
    days.sort("before").asof_join(earlier, left_on="before", right_on="until", by="customer", strategy="backward")
    .derive(spend=lambda r: r.total - r.old.fill_null(0))
    .select("customer", "date", "spend")
)
top = spend.group_by("customer").agg(highest=lambda g: g.spend.max())
result = (
    spend.join(top, on="customer").filter(lambda r: r.spend == r.highest)
    .group_by("customer").agg(highest=lambda g: g.highest.max(), first_day=lambda g: g.date.min())
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("customer").to_dicts(), f, default=str)
