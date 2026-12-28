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

    make_harder(root)


def make_harder(root):
    """Tasks 13 to 24. A generator of their own keeps the files above as they were."""
    rng = np.random.default_rng(20261228)
    pick = lambda values, **kw: values[int(rng.choice(len(values), **kw))]

    # bars: trending prices, so that averages cross; two symbols are too short for any trade
    rows = {"symbol": [], "date": [], "close": []}
    for i in range(30):
        n = 12 + 9 * i if i < 2 else int(rng.integers(150, 500))
        first = dt.date(2024, 1, 1) + dt.timedelta(int(rng.integers(0, 60)))
        days = [d for d in (first + dt.timedelta(k) for k in range(2 * n)) if d.weekday() < 5][:n]
        noise = rng.normal(0, 0.02, n)
        close = np.round(40 * np.exp(np.cumsum(noise + 0.4 * np.roll(noise, 1))), 2)
        rows["symbol"] += [f"B{i:02d}"] * n
        rows["date"] += days
        rows["close"] += close.tolist()
    write(root, "bars", rows, rng)

    # tanks: slow swings between the two limits, failed readings, gaps in the log
    rows = {"tank": [], "minute": [], "temp": []}
    for t in range(12):
        minute, temp = int(rng.integers(0, 30)), 19.5
        for _ in range(250):
            temp += float(rng.normal(0, 1.1)) + (19.5 - temp) * 0.08
            rows["tank"].append(f"K{t:02d}")
            rows["minute"].append(minute)
            rows["temp"].append(None if rng.random() < 0.07 else round(temp, 1))
            minute += pick([3, 5, 5, 5, 10, 15, 16, 90], p=[.1, .2, .2, .2, .1, .1, .05, .05])
    write(root, "tanks", rows, rng)

    # calls: starts and ends on a coarse grid, so that many coincide
    rows = {"office": [], "start": [], "end": []}
    for o in range(10):
        for _ in range(120):
            start = int(rng.integers(0, 720)) * 10
            rows["office"].append(f"O{o}")
            rows["start"].append(start)
            rows["end"].append(start + int(rng.integers(1, 40)) * 10)
    write(root, "calls", rows, rng)

    # payments: whole amounts, refunds, several rows a day, irregular gaps
    rows = {"customer": [], "date": [], "amount": []}
    for c in range(25):
        day = dt.date(2026, 1, 1)
        for _ in range(int(rng.integers(10, 90))):
            day += dt.timedelta(pick([0, 0, 1, 2, 5, 9, 29, 30]))
            rows["customer"].append(f"C{c:02d}")
            rows["date"].append(day)
            rows["amount"].append(int(rng.integers(5, 300)) * (-1 if rng.random() < .25 else 1))
    write(root, "payments", rows, rng)

    # raw prices and splits: up to three splits per symbol, the price drops on the split's day
    prices = {"symbol": [], "date": [], "close": []}
    splits = {"symbol": [], "date": [], "ratio": []}
    for i in range(20):
        n = int(rng.integers(200, 500))
        path = 80 * np.exp(np.cumsum(rng.normal(0.0008, 0.018, n)))
        on = sorted(int(k) for k in rng.choice(np.arange(20, n - 20), i % 4, replace=False))
        for k in on:
            ratio = pick([2, 3, 4, 10])
            path[k:] /= ratio
            splits["symbol"].append(f"Q{i:02d}")
            splits["date"].append(dt.date(2025, 1, 1) + dt.timedelta(k))
            splits["ratio"].append(ratio)
        prices["symbol"] += [f"Q{i:02d}"] * n
        prices["date"] += [dt.date(2025, 1, 1) + dt.timedelta(k) for k in range(n)]
        prices["close"] += np.round(path, 4).tolist()
    write(root, "raw_prices", prices, rng)
    write(root, "splits", splits, rng)

    # market, stocks and news: stocks miss single days and longer spells
    days = [d for d in (dt.date(2025, 1, 1) + dt.timedelta(k) for k in range(500))
            if d.weekday() < 5 and rng.random() > .03]
    level = np.round(1000 * np.exp(np.cumsum(rng.normal(0, .01, len(days)))), 2)
    write(root, "market", {"date": days, "level": level}, rng)
    rows = {"stock": [], "date": [], "close": []}
    for i in range(25):
        close = np.round(30 * np.exp(np.cumsum(rng.normal(0, .025, len(days)))), 2)
        k = 0
        while k < len(days):
            if rng.random() < .12:
                k += pick([1, 1, 2, 3, 4, 7])
                continue
            rows["stock"].append(f"N{i:02d}")
            rows["date"].append(days[k])
            rows["close"].append(float(close[k]))
            k += 1
    write(root, "stocks", rows, rng)
    n = 400
    write(root, "news", {
        "news_id": np.arange(n), "stock": [f"N{i:02d}" for i in rng.integers(0, 25, n)],
        "date": [dt.date(2025, 1, 1) + dt.timedelta(int(k)) for k in rng.integers(0, 505, n)],
        "kind": [str(k) for k in rng.choice(["earnings", "merger", "product", "legal"], n)]}, rng)

    # releases: first publications late or out of turn, up to three revisions
    rows = {"series": [], "month": [], "published": [], "value": []}
    for s in range(12):
        value = 100.0
        for m in range(30):
            month = dt.date(2023 + m // 12, m % 12 + 1, 1)
            value *= 1 + float(rng.normal(.001, .012))
            if rng.random() < .06:
                continue
            day = month + dt.timedelta(days=int(pick([40, 45, 45, 50, 85])))
            for _ in range(int(rng.integers(1, 5))):
                rows["series"].append(f"M{s:02d}")
                rows["month"].append(month)
                rows["published"].append(day)
                rows["value"].append(round(value * (1 + float(rng.normal(0, .006))), 2))
                day += dt.timedelta(days=int(pick([5, 30, 31, 60])))
    write(root, "releases", rows, rng)

    # tickets: status changes over four weeks, some within one minute, some tickets reopened
    rows = {"ticket": [], "team": [], "at": [], "seq": [], "status": []}
    seq = 0
    for t in range(160):
        at, team = int(rng.integers(0, 30000)), pick(["billing", "network", "mobile", "web"])
        status = "open"
        for _ in range(int(rng.integers(1, 9))):
            seq += 1
            rows["ticket"].append(t)
            rows["team"].append(team)
            rows["at"].append(at)
            rows["seq"].append(seq)
            rows["status"].append(status)
            at = min(at + pick([0, 0, 20, 90, 400, 1000, 3000]), 39990)
            status = pick([x for x in ["open", "waiting", "closed"] if x != status])
    write(root, "tickets", rows, rng)

    # orders: customers with few orders, so that some cohorts have a month without any
    rows = {"customer": [], "date": []}
    for c in range(70):
        day = dt.date(2025, 10, 1) + dt.timedelta(int(rng.integers(0, 255)))
        while day <= dt.date(2026, 6, 17):
            rows["customer"].append(c)
            rows["date"].append(day)
            if rng.random() < .6:
                break
            day += dt.timedelta(pick([3, 20, 31, 45, 62, 95]))
    write(root, "orders", rows, rng)

    # receipts and issues: one number n over both; an issue can span several receipts
    receipts = {"n": [], "item": [], "qty": [], "unit_cost": []}
    issues = {"n": [], "item": [], "date": [], "qty": []}
    stock, day = dict.fromkeys(["bolt", "nut", "pin", "ring", "washer"], 0), dt.date(2026, 1, 1)
    for n in range(900):
        day += dt.timedelta(int(rng.random() < .2))
        item = pick(list(stock))
        if stock[item] == 0 or rng.random() < .45:
            qty = int(rng.integers(5, 60))
            for key, value in {"n": n, "item": item, "qty": qty, "unit_cost": int(rng.integers(10, 90))}.items():
                receipts[key].append(value)
            stock[item] += qty
        else:
            qty = int(rng.integers(1, min(stock[item], 90) + 1))
            for key, value in {"n": n, "item": item, "date": day, "qty": qty}.items():
                issues[key].append(value)
            stock[item] -= qty
    write(root, "receipts", receipts, rng)
    write(root, "issues", issues, rng)

    # charges: some months missing, some refunded in full
    rows = {"member": [], "date": [], "amount": []}
    for m in range(40):
        for i in range(int(rng.integers(0, 14)), 30 if rng.random() < .6 else int(rng.integers(15, 30))):
            if rng.random() < .1:
                continue
            month, parts = (2024 + i // 12, i % 12 + 1), [20]
            parts += pick([[], [], [], [20], [-20], [-20, 20], [-25]])
            for part in parts:
                rows["member"].append(f"U{m:02d}")
                rows["date"].append(dt.date(*month, int(rng.integers(1, 28))))
                rows["amount"].append(part)
        rows["member"].append(f"U{m:02d}")
        rows["date"].append(dt.date(2025, 2, 28))
        rows["amount"].append(50)
    write(root, "charges", rows, rng)

    # requests: bursts and pauses; several requests share a second
    rows = {"n": [], "client": [], "sec": [], "cost": []}
    clock, n = dict.fromkeys(["app", "bot", "crawler", "partner", "web"], 0), 0
    for _ in range(1000):
        client = pick(list(clock))
        clock[client] += pick([0, 1, 5, 5, 10, 12, 20, 90])
        rows["client"].append(client)
        rows["sec"].append(clock[client])
        rows["cost"].append(pick([1, 1, 1, 2, 3]))
        rows["n"].append(n)
        n += 1
    write(root, "requests", rows, rng)


if __name__ == "__main__":
    make(sys.argv[1])
