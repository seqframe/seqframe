# Patterns for ordered data

Every block runs as written on SeqFrame 0.3.0, and the output below it is checked. Blocks share the imports of the first one.

Contents: [Full windows only](#full-windows-only) · [Entering a streak](#entering-a-streak-without-looking-ahead) · [Longest run](#longest-run-per-group) · [Sessions](#sessions) · [Funnels](#funnels-and-adjacent-events) · [As-of join](#as-of-join-with-a-staleness-limit) · [Intervals](#merging-intervals) · [Drawdown](#drawdown-per-group) · [Missing dates](#previous-period-with-missing-dates) · [Stateful rules](#rules-that-depend-on-their-own-earlier-output) · [Group totals](#a-group-total-on-every-row) · [Several lags](#several-lags-in-a-loop)

## Full windows only

`rolling(3)` also returns the first two rows of each group, computed from one and two values.

```python
from seqframe import SeqFrame, if_else

t = SeqFrame.from_dict({
    "s": ["a", "a", "a", "a", "b", "b", "b"],
    "d": [1, 2, 3, 4, 1, 2, 3],
    "x": [3.0, 6.0, 9.0, 12.0, 10.0, 20.0, 60.0],
}).sort("s", "d")
full = (
    t.derive(ma=lambda r: r.x.rolling(3, partition_by="s").mean(),
             n=lambda r: r.x.rolling(3, partition_by="s").count())
    .filter(lambda r: r.n == 3)
)
print([(row["s"], row["d"], row["ma"]) for row in full.to_dicts()])
```

```text
[('a', 3, 6.0), ('a', 4, 9.0), ('b', 3, 30.0)]
```

To keep the short rows with NULL instead of dropping them, use `if_else(r.n == 3, r.ma, None)`.

## Entering a streak without looking ahead

"What happens in the two days after three falling days in a row?" The signal is known on the third falling day. Mark that row, not the last row of the run: which row is last depends on the day after it.

```python
days = SeqFrame.from_dict({
    "s": ["a"] * 9,
    "d": list(range(1, 10)),
    "close": [10.0, 9.0, 8.0, 7.0, 6.0, 9.0, 8.0, 7.0, 7.5],
}).sort("s", "d")
signal = (
    days.derive(
        down=lambda r: (r.close < r.close.shift(1, partition_by="s")).fill_null(False),
        fwd2=lambda r: r.close.shift(-2, partition_by="s") / r.close - 1,
    )
    .derive(three=lambda r: r.down & r.down.shift(1, partition_by="s") & r.down.shift(2, partition_by="s"))
    .derive(entry=lambda r: r.three.fill_null(False) & ~r.three.shift(1, partition_by="s").fill_null(False))
    .filter(lambda r: r.entry)
)
print([(row["d"], round(row["fwd2"], 4)) for row in signal.to_dicts()])
```

```text
[(4, 0.2857)]
```

Day 5 also falls, but it belongs to the same streak, so it is not a new entry. For long streaks, number the runs as below and keep the row whose position in the run is `n`.

## Longest run per group

A NULL reading here counts as "not hot", so it ends the run.

```python
temps = SeqFrame.from_dict({
    "dev": ["p", "p", "p", "p", "p", "q", "q"],
    "i": [1, 2, 3, 4, 5, 1, 2],
    "c": [81.0, 82.0, None, 85.0, 90.0, 95.0, 70.0],
}).sort("dev", "i")
hot = (
    temps.derive(hot=lambda r: (r.c > 80).fill_null(False))
    .derive(new=lambda r: if_else(
        ((r.dev != r.dev.shift(1)) | (r.hot != r.hot.shift(1))).fill_null(True), 1, 0))
    .derive(run=lambda r: r.new.cum_sum())
    .filter(lambda r: r.hot)
    .group_ordered(lambda r: r.run)
    .agg(lambda g: {"dev": g.first().dev, "start": g.first().i, "n": g.count()})
)
longest = hot.group_by("dev").agg(n=lambda g: g.n.max()).sort("dev")
print(longest.to_dicts())
```

```text
[{'dev': 'p', 'n': 2}, {'dev': 'q', 'n': 1}]
```

`group_ordered` without the `run` column would join p's last hot row to q's first. A group without any hot row is missing from the result; join it back with `how="left"` if it should show 0.

## Sessions

A new session starts at a user's first event or after more than 1800 seconds.

```python
events = SeqFrame.from_dict({
    "user": ["u1", "u1", "u1", "u2", "u2"],
    "ts": [0, 100, 5000, 10, 1810],
}).sort("user", "ts")
sessions = (
    events.derive(prev=lambda r: r.ts.shift(1, partition_by="user"))
    .derive(new=lambda r: if_else(r.prev.is_null() | (r.ts - r.prev > 1800), 1, 0))
    .derive(sid=lambda r: r.new.cum_sum())          # unique over all users
    .group_ordered(lambda r: r.sid)
    .agg(lambda g: {"user": g.first().user, "start": g.first().ts, "end": g.last().ts, "events": g.count()})
    .sort("user", "start")
)
print([tuple(row.values()) for row in sessions.to_dicts()])
```

```text
[('u1', 0, 100, 2), ('u1', 5000, 5000, 1), ('u2', 10, 1810, 2)]
```

With timestamps, derive the previous one first, then use `r.ts.dt.diff(r.prev, unit="second")` in the next `derive`. It returns a float.

## Funnels and adjacent events

`search_pattern` returns the first row of each match. The steps must be neighbouring rows. Its lambdas cannot use `shift`; derive such a column first.

```python
log = SeqFrame.from_dict({
    "user": ["a", "a", "a", "b", "b", "b", "b"],
    "ts": [1, 2, 3, 1, 2, 3, 4],
    "ev": ["view", "cart", "pay", "view", "cart", "help", "pay"],
}).sort("user", "ts")
hits = log.search_pattern(
    lambda r: r.ev == "view", lambda r: r.ev == "cart", lambda r: r.ev == "pay", partition_by="user")
print(hits.distinct("user").sort("user").select("user").to_dicts())
```

```text
[{'user': 'a'}]
```

If other events may come between the steps, first filter to the events that count, then search. Say which reading you used: b converts only under the second.

## As-of join with a staleness limit

`strategy="backward"` takes the last right row at or before the left row's time. There is no tolerance argument: compare the times afterwards. Right columns with a name the left table has get `_right`.

```python
trades = SeqFrame.from_dict({"t": [100, 200, 300], "s": ["x", "x", "y"], "px": [10.2, 10.6, 5.0]}).sort("t")
quotes = SeqFrame.from_dict({"t": [95, 120, 310], "s": ["x", "x", "y"], "mid": [10.0, 10.5, 5.1]}).sort("t")
matched = (
    trades.asof_join(quotes, on="t", by="s", strategy="backward")
    .derive(fresh=lambda r: (r.t - r.t_right <= 60).fill_null(False))
    .derive(mid=lambda r: if_else(r.fresh, r.mid, None))
    .sort("t")
)
print([(row["t"], row["mid"]) for row in matched.to_dicts()])
```

```text
[(100, 10.0), (200, None), (300, None)]
```

## Merging intervals

Compare each start with the largest end so far, not with the previous row's end: an earlier interval can contain several later ones.

```python
rooms = SeqFrame.from_dict({
    "room": ["r", "r", "r", "r"], "start": [0, 10, 30, 90], "end": [60, 20, 70, 95],
}).sort("room", "start", "end")
merged = (
    rooms.derive(so_far=lambda r: r.end.cum_max(partition_by="room"))
    .derive(before=lambda r: r.so_far.shift(1, partition_by="room"))
    .derive(new=lambda r: if_else(r.before.is_null() | (r.start > r.before), 1, 0))
    .derive(block=lambda r: r.new.cum_sum())
    .group_ordered(lambda r: r.block)
    .agg(lambda g: {"room": g.first().room, "start": g.first().start, "end": g.max("end")})
    .sort("room", "start")
)
print([tuple(row.values()) for row in merged.to_dicts()])
```

```text
[('r', 0, 70), ('r', 90, 95)]
```

`>` joins intervals that touch; `>=` keeps them apart.

## Drawdown per group

```python
nav = SeqFrame.from_dict({
    "f": ["a", "a", "a", "b", "b"], "d": [1, 2, 3, 1, 2], "v": [100.0, 120.0, 90.0, 50.0, 40.0],
}).sort("f", "d")
mdd = (
    nav.derive(peak=lambda r: r.v.cum_max(partition_by="f"))
    .derive(dd=lambda r: r.v / r.peak - 1)
    .group_by("f").agg(mdd=lambda g: g.dd.min()).sort("f")
)
print([(row["f"], round(row["mdd"], 4)) for row in mdd.to_dicts()])
```

```text
[('a', -0.25), ('b', -0.2)]
```

## Previous period with missing dates

`shift(1)` is the previous row. Here February is missing, so March has no previous month.

```python
sales = SeqFrame.from_dict({"y": [2025, 2025, 2025], "m": [1, 3, 4], "amt": [100.0, 150.0, 180.0]})
growth = (
    sales.derive(idx=lambda r: r.y * 12 + r.m)
    .sort("idx")
    .derive(prev=lambda r: r.amt.shift(1), prev_idx=lambda r: r.idx.shift(1))
    .derive(g=lambda r: if_else(r.idx - r.prev_idx == 1, r.amt / r.prev - 1, None))
)
print([(row["m"], row["g"] and round(row["g"], 4)) for row in growth.to_dicts()])
```

```text
[(1, None), (3, None), (4, 0.2)]
```

## Rules that depend on their own earlier output

"Alert, then stay silent for 30 minutes after the last alert that was sent." The rule reads its own result, so no window can express it. This is what `fold` is for. The callback gets the state and the row, `partition_by` restarts it, and the new state becomes the column.

```python
alerts = SeqFrame.from_dict({"rule": ["c"] * 5, "ts": [0, 20, 40, 60, 80]}).sort("rule", "ts")
sent = (
    alerts.fold(lambda last, r: r["ts"] if last is None or r["ts"] - last > 30 else last,
                init=None, into="last", partition_by="rule")
    .filter(lambda r: r.last == r.ts)
)
print([row["ts"] for row in sent.to_dicts()])
```

```text
[0, 40, 80]
```

The filter compares times, so it needs distinct times within a rule: of two rows with the time of a sent alert, both would be kept.

`fold` runs Python for every row. Use it only when `shift`, `cum_*` and run numbers cannot say the same.

## A group total on every row

Aggregates have no `.over`. Aggregate, join back, and sort again because a join drops the order.

```python
totals = t.group_by("s").agg(total=lambda g: g.x.sum())
share = (
    t.join(totals, on="s", how="left")
    .derive(share=lambda r: r.x / r.total)
    .sort("s", "d")
)
print([round(row["share"], 3) for row in share.to_dicts()])
```

```text
[0.1, 0.2, 0.3, 0.4, 0.111, 0.222, 0.667]
```

## Several lags in a loop

`k=k` binds the value. Without it every column would read the last `k`, without an error.

```python
lags = t.derive(**{f"lag{k}": lambda r, k=k: r.x.shift(k, partition_by="s") for k in (1, 2)})
print([(row["lag1"], row["lag2"]) for row in lags.to_dicts()][:4])
```

```text
[(None, None), (3.0, None), (6.0, 3.0), (9.0, 6.0)]
```
