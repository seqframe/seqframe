"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else

requests = (
    SeqFrame.read_parquet("requests.parquet").sort("client", "n")
    .derive(gained=lambda r: r.sec.diff(partition_by="client").fill_null(0))
)


def bucket(state, row):
    """state = 2 * tenths of a token left + 1 if the request was accepted; a token takes 10 s."""
    level = min(50, state // 2 + row.gained)
    return 2 * (level - 10 * row.cost) + 1 if level >= 10 * row.cost else 2 * level


handled = (
    requests.fold(bucket, init=100, into="state", partition_by="client")
    .derive(ok=lambda r: r.state % 2)
    .derive(no=lambda r: 1 - r.ok, run=lambda r: r.ok.cum_sum(partition_by="client"))
)
# All rejections after the same number of accepted requests are one run.
runs = (
    handled.derive(key=lambda r: r.client.str.concat("|", r.run.cast("string")))
    .group_by("key").agg(client=lambda g: g.client.min(), length=lambda g: g.no.sum())
    .group_by("client").agg(worst_run=lambda g: g.length.max())
)
result = (
    handled.group_by("client").agg(accepted=lambda g: g.ok.sum(), rejected=lambda g: g.no.sum())
    .join(runs, on="client").sort("client")
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f)
