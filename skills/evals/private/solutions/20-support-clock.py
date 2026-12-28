"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, count_if, if_else, when

REPORT = 40000


def add_worked(table, column, name):
    """Add the working minutes between minute 0 and `column`."""
    return (
        table.derive(d_=lambda r: (getattr(r, column) / 1440.0).floor())
        .derive(w_=lambda r: (r.d_ / 7.0).floor(), t_=lambda r: getattr(r, column) - 1440 * r.d_ - 540)
        .derive(wd_=lambda r: r.d_ - 7 * r.w_)
        .derive(today_=lambda r: when(r.wd_ >= 5, 0).when(r.t_ < 0, 0).when(r.t_ > 480, 480).otherwise(r.t_),
                full_=lambda r: if_else(r.wd_ >= 5, 5, r.wd_))
        .derive(**{name: lambda r: r.w_ * 2400 + r.full_ * 480 + r.today_})
        .drop("d_", "w_", "t_", "wd_", "today_", "full_")
    )


changes = (
    SeqFrame.read_parquet("tickets.parquet").sort("ticket", "at", "seq")
    .derive(end=lambda r: r.at.shift(-1, partition_by="ticket"))
    .derive(end=lambda r: r.end.fill_null(REPORT))
)
changes = add_worked(add_worked(changes, "at", "from_"), "end", "to_")
clocks = (
    changes.derive(clock=lambda r: if_else(r.status == "open", r.to_ - r.from_, 0))
    .group_by("ticket").agg(team=lambda g: g.team.min(), clock=lambda g: g.clock.sum())
)
result = clocks.group_by("team").agg(
    tickets=lambda g: g.count(), breached=lambda g: count_if(g.clock > 480), longest=lambda g: g.clock.max())

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("team").to_dicts(), f)
