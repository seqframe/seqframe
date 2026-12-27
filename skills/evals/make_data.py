"""Write the input files of every task: python make_data.py DIR

The data is random with a fixed seed and holds planted cases (ties, gaps, NULLs, rows out of
order) on which the usual mistakes give another answer. Uses NumPy and PyArrow only.
"""
import datetime as dt
import pathlib
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq


def write(root, name, columns, rng):
    """Shuffle the rows, so that a query has to sort, and write one Parquet file."""
    table = pa.table(columns)
    pq.write_table(table.take(pa.array(rng.permutation(table.num_rows))), root / f"{name}.parquet")


def make(root):
    root = pathlib.Path(root)
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261227)

    # stores: 12 stores, 40 days; revenue in whole hundreds, so ties are common
    store = np.repeat([f"S{i:02d}" for i in range(12)], 40)
    day = np.tile(np.arange(40), 12)
    write(root, "store_sales", {
        "store": store, "day": [dt.date(2026, 3, 1) + dt.timedelta(int(d)) for d in day],
        "revenue": rng.integers(20, 60, 480) * 100}, rng)

    # prices: 60 symbols over business days, each listed on another day; some very short
    rows = {"symbol": [], "date": [], "close": []}
    calendar = [d for d in (dt.date(2024, 1, 1) + dt.timedelta(i) for i in range(900)) if d.weekday() < 5]
    for i in range(60):
        n = 4 + i if i < 5 else int(rng.integers(300, len(calendar)))
        start = int(rng.integers(0, len(calendar) - n + 1))
        close = np.round(50 * np.exp(np.cumsum(rng.normal(0, 0.02, n))), 2)
        rows["symbol"] += [f"T{i:03d}"] * n
        rows["date"] += calendar[start:start + n]
        rows["close"] += close.tolist()
    write(root, "prices", rows, rng)

    # clicks: 40 visitors; gaps around the 20- and 5-minute limits, some exactly on them
    kinds = ["open", "read", "search", "logout"]
    rows = {"visitor": [], "at": [], "kind": []}
    for v in range(40):
        at = dt.datetime(2026, 5, 4, 8) + dt.timedelta(seconds=int(rng.integers(0, 7200)))
        for _ in range(int(rng.integers(1, 30))):
            rows["visitor"].append(f"v{v:02d}")
            rows["at"].append(at)
            rows["kind"].append(str(rng.choice(kinds, p=[.35, .35, .15, .15])))
            at += dt.timedelta(seconds=int(rng.choice([30, 200, 299, 300, 301, 700, 1199, 1200, 1201, 4000])))
    write(root, "clicks", rows, rng)

    # funnel: 150 users; "help" events may come between the steps
    rows = {"uid": [], "n": [], "event": []}
    for u in range(150):
        k = int(rng.integers(1, 12))
        rows["uid"] += [u] * k
        rows["n"] += list(range(k))
        rows["event"] += [str(e) for e in rng.choice(["view", "cart", "order", "help"], k, p=[.35, .3, .2, .15])]
    write(root, "funnel", rows, rng)

    # fills and quotes: milliseconds; some quotes are stale, some symbols start without one
    n = 600
    write(root, "fills", {
        "fill_id": np.arange(n), "sym": rng.choice(["AAA", "BBB", "CCC", "DDD"], n),
        "ms": rng.integers(0, 3_600_000, n), "px": np.round(100 + rng.normal(0, 1, n), 2)}, rng)
    m = 900
    bid = np.round(100 + rng.normal(0, 1, m), 2)
    write(root, "quotes", {
        "sym": rng.choice(["AAA", "BBB", "CCC", "DDD"], m, p=[.5, .3, .15, .05]),
        "ms": rng.choice(3_600_000, m, replace=False), "bid": bid,
        "ask": np.round(bid + rng.uniform(.01, .2, m), 2)}, rng)

    # nav: 8 funds with different start dates
    rows = {"fund": [], "date": [], "nav": []}
    for f in range(8):
        k = int(rng.integers(120, 400))
        rows["fund"] += [f"F{f}"] * k
        rows["date"] += [dt.date(2025, 1, 1) + dt.timedelta(f * 9 + i) for i in range(k)]
        rows["nav"] += np.round((3 - f * .3) * np.exp(np.cumsum(rng.normal(0, .015, k))), 4).tolist()
    write(root, "nav", rows, rng)

    # bookings: minutes; nested, touching and separate intervals
    rows = {"room": [], "begin": [], "finish": []}
    for r in range(10):
        begin = 0
        for _ in range(int(rng.integers(8, 25))):
            length = int(rng.choice([10, 20, 30, 120, 200]))
            rows["room"].append(f"R{r}")
            rows["begin"].append(begin)
            rows["finish"].append(begin + length)
            begin += int(rng.choice([0, 10, 20, 30, 60, 150]))
    write(root, "bookings", rows, rng)

    # alarms: seconds
    rows = {"rule": [], "sec": []}
    for name in ["cpu", "disk", "mem", "net", "swap"]:
        at = 0
        for _ in range(60):
            at += int(rng.choice([60, 240, 400, 600, 601, 1500]))
            rows["rule"].append(name)
            rows["sec"].append(at)
    write(root, "alarms", rows, rng)

    # monthly: 15 products over 30 months, about one month in six missing
    rows = {"product": [], "year": [], "month": [], "units": []}
    for p in range(15):
        for i in range(30):
            if rng.random() > 1 / 6:
                rows["product"].append(f"P{p:02d}")
                rows["year"].append(2024 + i // 12)
                rows["month"].append(i % 12 + 1)
                rows["units"].append(int(rng.integers(50, 500)))
    write(root, "monthly", rows, rng)

    # ledger: several postings share one timestamp; seq gives their order
    rows = {"account": [], "ts": [], "seq": [], "amount": []}
    seq = 0
    for a in range(20):
        at = dt.datetime(2026, 7, 1, 9)
        for _ in range(50):
            at += dt.timedelta(minutes=int(rng.choice([0, 0, 0, 5, 60])))
            seq += 1
            rows["account"].append(f"A{a:02d}")
            rows["ts"].append(at)
            rows["seq"].append(seq)
            rows["amount"].append(int(rng.integers(-300, 320)))
    write(root, "ledger", rows, rng)

    # sensors: a missing reading is NULL
    n = 25 * 200
    temp = np.round(75 + rng.normal(0, 6, n), 1)
    write(root, "sensors", {
        "sensor": np.repeat([f"X{i:02d}" for i in range(25)], 200), "tick": np.tile(np.arange(200), 25),
        "temp": pa.array(temp, mask=rng.random(n) < .06)}, rng)


if __name__ == "__main__":
    make(sys.argv[1])
