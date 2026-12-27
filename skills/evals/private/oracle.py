"""Expected answers, computed with plain Python loops: python oracle.py DATA_DIR OUT_DIR

Writes answers.json with the right answer of each task and the answer each known mistake gives.
SeqFrame is not used here, so that an error in the package or the Skill cannot hide.
Keep this directory out of reach of the agent under test.
"""
import collections
import json
import pathlib
import sys

import pyarrow.parquet as pq


def load(root, name, *order):
    rows = pq.read_table(root / f"{name}.parquet").to_pylist()
    return sorted(rows, key=lambda r: tuple(r[c] for c in order))


def groups(rows, column):
    found = collections.OrderedDict()
    for row in rows:
        found.setdefault(row[column], []).append(row)
    return found


def top_days(root):
    right = []
    for days in groups(load(root, "store_sales", "store", "day"), "store").values():
        third = sorted((d["revenue"] for d in days), reverse=True)[2]
        right += [d for d in days if d["revenue"] >= third]
    # Which tied days are cut off is not defined, so check.py accepts any three days per store.
    return right, {"exactly-three": {"rows_per": "store", "rows": 3}}


def moving_average(root):
    def count(minimum, across=False):
        out, before = [], []
        for symbol, days in groups(load(root, "prices", "symbol", "date"), "symbol").items():
            close, hits = [d["close"] for d in days], 0
            for i, price in enumerate(close):
                window = close[max(0, i - 19):i + 1]
                if across:
                    window = (before + close[:i + 1])[-20:]
                hits += len(window) >= minimum and price > 1.01 * sum(window) / len(window)
            before = (before + close)[-20:]
            out.append({"symbol": symbol, "days": hits})
        return out
    right = count(20)
    return right, {"partial-windows": count(1), "crosses-symbols": count(20, True),
                   "missing-zero": [r for r in right if r["days"]]}


def rebound(root):
    kinds = collections.defaultdict(list)
    for days in groups(load(root, "prices", "symbol", "date"), "symbol").values():
        close, streak = [d["close"] for d in days], 0
        for i in range(1, len(close)):
            streak = streak + 1 if close[i] < close[i - 1] else 0
            if i + 5 >= len(close) or streak < 4:
                continue
            value = close[i + 5] / close[i] - 1
            kinds["every-day-of-streak"].append(value)
            if streak == 4:
                kinds["right"].append(value)
            if close[i + 1] >= close[i]:
                kinds["looks-ahead"].append(value)
    answer = {k: [{"signals": len(v), "avg_return": sum(v) / len(v)}] for k, v in kinds.items()}
    return answer.pop("right"), answer


def sessions(root):
    def split(is_new):
        out = []
        for visitor, events in groups(load(root, "clicks", "visitor", "at"), "visitor").items():
            parts = [[events[0]]]
            for before, event in zip(events, events[1:]):
                gap = (event["at"] - before["at"]).total_seconds()
                if is_new(gap, before["kind"]):
                    parts.append([])
                parts[-1].append(event)
            longest = max((p[-1]["at"] - p[0]["at"]).total_seconds() for p in parts)
            out.append({"visitor": visitor, "sessions": len(parts), "longest_s": longest})
        return out
    return (split(lambda gap, kind: gap > 1200 or (kind == "logout" and gap > 300)),
            {"gap-only": split(lambda gap, kind: gap > 1200),
             "inclusive-limits": split(lambda gap, kind: gap >= 1200 or (kind == "logout" and gap >= 300))})


def funnel(root):
    users = [[e["event"] for e in events] for events in groups(load(root, "funnel", "uid", "n"), "uid").values()]
    steps = ["view", "cart", "order"]

    def adjacent(events):
        return any(events[i:i + 3] == steps for i in range(len(events)))

    def in_order(events):
        rest = iter(events)
        return all(step in rest for step in steps)

    def answer(test):
        return [{"viewers": sum("view" in e for e in users), "converted": sum(map(test, users))}]
    return (answer(lambda e: adjacent([x for x in e if x != "help"])),
            {"help-breaks": answer(adjacent), "any-order-gap": answer(in_order)})


def fill_cost(root):
    quotes = groups(load(root, "quotes", "sym", "ms"), "sym")

    def answer(limit):
        out = []
        for sym, fills in groups(load(root, "fills", "sym", "ms"), "sym").items():
            costs = []
            for fill in fills:
                past = [q for q in quotes[sym] if q["ms"] <= fill["ms"]]
                if past and fill["ms"] - past[-1]["ms"] <= limit:
                    costs.append(fill["px"] - (past[-1]["bid"] + past[-1]["ask"]) / 2)
            out.append({"sym": sym, "fills": len(fills), "unpriced": len(fills) - len(costs),
                        "avg_cost": sum(costs) / len(costs)})
        return out
    return answer(10_000), {"stale-used": answer(float("inf"))}


def drawdown(root):
    def answer(reset):
        out, peak = [], 0
        for fund, days in groups(load(root, "nav", "fund", "date"), "fund").items():
            peak, worst = 0 if reset else peak, (0.0, days[0]["date"])
            for day in days:
                peak = max(peak, day["nav"])
                worst = min(worst, (day["nav"] / peak - 1, day["date"]))
            out.append({"fund": fund, "max_drawdown": worst[0], "bottom": worst[1]})
        return out
    return answer(True), {"crosses-funds": answer(False)}


def room_use(root):
    def answer(joins, latest=max):
        out = []
        for room, items in groups(load(root, "bookings", "room", "begin", "finish"), "room").items():
            blocks, end = [], None
            for item in items:
                if end is None or not joins(item["begin"], end):
                    blocks.append([item["begin"], item["finish"]])
                    end = item["finish"]
                else:
                    end = latest(end, item["finish"])
                    blocks[-1][1] = max(blocks[-1][1], item["finish"])
            out.append({"room": room, "blocks": len(blocks), "minutes": sum(b - a for a, b in blocks)})
        return out
    right = answer(lambda begin, end: begin <= end)
    total = {room: sum(i["finish"] - i["begin"] for i in items)
             for room, items in groups(load(root, "bookings", "room", "begin"), "room").items()}
    return right, {"previous-row-only": answer(lambda begin, end: begin <= end, lambda _, new: new),
                   "touching-splits": answer(lambda begin, end: begin < end),
                   "double-counted": [{**r, "minutes": total[r["room"]]} for r in right]}


def alarms(root):
    right, wrong = [], []
    for rule, items in groups(load(root, "alarms", "rule", "sec"), "rule").items():
        times, sent = [i["sec"] for i in items], []
        for at in times:
            if not sent or at - sent[-1] > 600:
                sent.append(at)
        right.append({"rule": rule, "sent": len(sent)})
        wrong.append({"rule": rule, "sent": 1 + sum(b - a > 600 for a, b in zip(times, times[1:]))})
    return right, {"since-last-fired": wrong}


def monthly_growth(root):
    def answer(allow_gap):
        out = []
        for product, items in groups(load(root, "monthly", "product", "year", "month"), "product").items():
            growth = [b["units"] / a["units"] - 1 for a, b in zip(items, items[1:])
                      if allow_gap or b["year"] * 12 + b["month"] - a["year"] * 12 - a["month"] == 1]
            out.append({"product": product, "months": len(growth), "best_growth": max(growth)})
        return out
    return answer(False), {"previous-row": answer(True)}


def lowest_balance(root):
    def answer(sign):
        rows = pq.read_table(root / "ledger.parquet").to_pylist()
        rows.sort(key=lambda r: (r["account"], r["ts"], sign * r["seq"]))
        out = []
        for account, items in groups(rows, "account").items():
            balance, seen = 0, []
            for item in items:
                balance += item["amount"]
                seen.append(balance)
            out.append({"account": account, "lowest": min(seen), "postings_below": sum(b < 0 for b in seen)})
        return out
    return answer(1), {"reverse-ties": answer(-1)}


def hot_runs(root):
    def answer(skip_null=False, later=False):
        out = []
        for sensor, items in groups(load(root, "sensors", "sensor", "tick"), "sensor").items():
            if skip_null:
                items = [i for i in items if i["temp"] is not None]
            best, run = [], []
            for item in items:
                run = run + [item["tick"]] if item["temp"] is not None and item["temp"] > 75 else []
                if len(run) > len(best) or (later and run and len(run) == len(best)):
                    best = run
            out.append({"sensor": sensor, "longest": len(best), "start_tick": best[0]})
        return out
    return answer(), {"nulls-skipped": answer(skip_null=True), "latest-tie": answer(later=True)}


TASKS = [top_days, moving_average, rebound, sessions, funnel, fill_cost, drawdown, room_use, alarms,
         monthly_growth, lowest_balance, hot_runs]

if __name__ == "__main__":
    data, out = map(pathlib.Path, sys.argv[1:3])
    tasks = json.loads((pathlib.Path(__file__).parent.parent / "tasks.json").read_text())
    answers = {}
    for task, function in zip(tasks, TASKS, strict=True):
        right, wrong = function(data)
        if set(wrong) != set(task["traps"]):
            sys.exit(f"{task['id']}: tasks.json and oracle.py name different traps")
        answers[task["id"]] = {"right": right, "wrong": wrong}
    out.mkdir(parents=True, exist_ok=True)
    (out / "answers.json").write_text(json.dumps(answers, default=str))
