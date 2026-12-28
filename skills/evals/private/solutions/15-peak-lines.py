"""Reference solution. Shows that the task can be done with SeqFrame."""
import json
import os

from seqframe import SeqFrame

calls = SeqFrame.read_parquet("calls.parquet")
starts = calls.derive(at=lambda r: r.start, change=lambda r: r.start * 0 + 1).select("office", "at", "change")
ends = calls.derive(at=lambda r: r.end, change=lambda r: r.end * 0 - 1).select("office", "at", "change")
lines = (
    starts.concat(ends).sort("office", "at")
    .derive(lines=lambda r: r.change.cum_sum(partition_by="office"), until=lambda r: r.at.shift(-1, partition_by="office"))
    # Only the last change of each second leaves a number of lines that lasts.
    .filter(lambda r: r.until > r.at)
    .derive(length=lambda r: r.until - r.at)
)
peaks = lines.group_by("office").agg(peak=lambda g: g.lines.max())
result = (
    lines.join(peaks, on="office")
    .filter(lambda r: r.lines == r.peak)
    .group_by("office")
    .agg(peak=lambda g: g.peak.max(), first_at=lambda g: g.at.min(), seconds=lambda g: g.length.sum())
)

with open(os.environ["RESULT"], "w") as f:
    json.dump(result.sort("office").to_dicts(), f)
