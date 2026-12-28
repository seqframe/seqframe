"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame, if_else, rank
from seqframe.expr import LiteralExpr

scores = SeqFrame.read_parquet("scores.parquet")
players = scores.group_by("player").agg(joined=lambda g: g.week.min()).derive(one=lambda r: LiteralExpr(1))
weeks = SeqFrame.from_dict({"w": list(range(1, 21)), "one": [1] * 20})
table = (
    players.join(weeks, on="one").filter(lambda r: r.w >= r.joined)
    .join(scores.rename(player="who", week="when"), left_on=["player", "w"], right_on=["who", "when"], how="left")
    .derive(won=lambda r: r.points.fill_null(0))
    .sort("player", "w").derive(total=lambda r: r.won.cum_sum(partition_by="player"))
    .derive(place=lambda r: rank().over(partition_by="w", order_by="total", descending=True))
    .sort("player", "w").derive(up=lambda r: (r.place.shift(1, partition_by="player") - r.place).fill_null(0))
    .derive(climb=lambda r: if_else(r.up > 0, r.up, 0), climbed=lambda r: if_else(r.up > 0, 1, 0),
            last=lambda r: if_else(r.w == 20, r.place, None))
)
result = table.group_by("player").agg(
    final_rank=lambda g: g.last.max(), best_rank=lambda g: g.place.min(),
    climbs=lambda g: g.climbed.sum(), biggest_climb=lambda g: g.climb.max())

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.to_dicts(), f, default=str)
