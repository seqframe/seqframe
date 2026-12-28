"""Expected answers, computed with plain Python loops: python oracle.py DATA_DIR OUT_DIR

Writes answers.json with the right answer of each task and the answer each known mistake gives.
SeqFrame is not used here, so that an error in the package or the Skill cannot hide.
Keep this directory out of reach of the agent under test.
"""
import collections
import json
import math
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
    # check.py requires the top three revenues but allows any choice among tied days.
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


def crossover_trades(root):
    def answer(overlap=False, delay=1):
        out = []
        for symbol, days in groups(load(root, "bars", "symbol", "date"), "symbol").items():
            close = [d["close"] for d in days]
            above = [None if i < 19 else sum(close[i - 4:i + 1]) / 5 > sum(close[i - 19:i + 1]) / 20
                     for i in range(len(close))]
            returns, free = [], 0
            for i in range(1, len(close)):
                if not above[i] or above[i - 1] is not False or i < free:
                    continue
                buy = i + delay
                for j in range(buy + 1, len(close)):
                    if close[j] <= 0.96 * close[buy] or j == buy + 10:
                        returns.append(close[j] / close[buy] - 1)
                        free = 0 if overlap else j + 1
                        break
                else:
                    free = 0 if overlap else len(close)
            out.append({"symbol": symbol, "trades": len(returns),
                        "avg_return": sum(returns) / len(returns) if returns else None})
        return out
    return answer(), {"signals-overlap": answer(overlap=True), "buy-on-signal-day": answer(delay=0)}


def heater_minutes(root):
    def answer(memory=True, cap=15):
        out = []
        for tank, items in groups(load(root, "tanks", "tank", "minute"), "tank").items():
            on, starts, minutes = False, 0, 0
            for item, after in zip(items, items[1:] + [None]):
                temp, before = item["temp"], on
                if temp is not None:
                    on = temp < 18 or (memory and on and temp <= 21)
                starts += on and not before
                if on and after:
                    minutes += min(after["minute"] - item["minute"], cap)
            out.append({"tank": tank, "starts": starts, "minutes_on": minutes})
        return out
    return answer(), {"no-memory": answer(memory=False), "gaps-uncapped": answer(cap=10**9)}


def peak_lines(root):
    def answer(extra=0):
        out = []
        for office, calls in groups(load(root, "calls", "office", "start"), "office").items():
            use = collections.Counter(s for c in calls for s in range(c["start"], c["end"] + extra))
            peak = max(use.values())
            at = [s for s, lines in use.items() if lines == peak]
            out.append({"office": office, "peak": peak, "first_at": min(at), "seconds": len(at)})
        return out
    return answer(), {"ends-late": answer(1)}


def trailing_spend(root):
    def answer(total):
        out = []
        for customer, rows in groups(load(root, "payments", "customer", "date"), "customer").items():
            sums = [(total(rows, i), row["date"]) for i, row in enumerate(rows)]
            best = max(s for s, _ in sums)
            out.append({"customer": customer, "highest": best, "first_day": min(d for s, d in sums if s == best)})
        return out

    def days(rows, i):
        return sum(r["amount"] for r in rows if 0 <= (rows[i]["date"] - r["date"]).days < 30)
    return answer(days), {
        "thirty-rows": answer(lambda rows, i: sum(r["amount"] for r in rows[max(0, i - 29):i + 1])),
        "within-day": answer(lambda rows, i: days(rows[:i + 1], i))}


def split_drawdown(root):
    splits = groups(load(root, "splits", "symbol", "date"), "symbol")

    def answer(divided):
        out = []
        for symbol, days in groups(load(root, "raw_prices", "symbol", "date"), "symbol").items():
            price = [d["close"] / math.prod(s["ratio"] for s in splits.get(symbol, []) if divided(d["date"], s["date"]))
                     for d in days]
            worst, high, found = 0, 0, None
            for i, value in enumerate(price):
                if value >= price[high]:
                    high = i
                if value / price[high] - 1 < worst:
                    worst, found = value / price[high] - 1, (high, i)
            top, low = found
            back = [d["date"] for d, value in zip(days[low:], price[low:]) if value >= price[top]]
            out.append({"symbol": symbol, "max_drawdown": worst, "peak_day": days[top]["date"],
                        "low_day": days[low]["date"], "recovered": back[0] if back else None})
        return out
    return answer(lambda day, split: day < split), {
        "unadjusted": answer(lambda day, split: False),
        "split-day-divided": answer(lambda day, split: day <= split)}


def news_excess(root):
    market = load(root, "market", "date")
    days, level = [m["date"] for m in market], [m["level"] for m in market]
    stocks = {name: {days.index(r["date"]): r["close"] for r in rows}
              for name, rows in groups(load(root, "stocks", "stock", "date"), "stock").items()}

    def by_market_day(close, start, end, oldest):
        found = []
        for at in (start, end):
            known = [k for k in close if at - oldest <= k <= at]
            if not known:
                return None
            found.append(close[max(known)])
        return found[1] / found[0] - 1

    def by_stock_row(close, start, end, _):
        rows = sorted(close)
        zero = sum(k <= start for k in rows)
        if not 1 <= zero < len(rows) - 5:
            return None
        return close[rows[zero + 5]] / close[rows[zero - 1]] - 1

    def answer(change, oldest=3):
        out = []
        for kind, items in groups(load(root, "news", "kind", "news_id"), "kind").items():
            excess = []
            for item in items:
                zero = sum(d < item["date"] for d in days)
                start, end = zero - 1, zero + 5
                if zero == len(days) or start < 0 or end >= len(days):
                    continue
                value = change(stocks[item["stock"]], start, end, oldest)
                if value is not None:
                    excess.append(value - (level[end] / level[start] - 1))
            out.append({"kind": kind, "events": len(items), "used": len(excess),
                        "avg_excess": sum(excess) / len(excess)})
        return out
    return answer(by_market_day), {"stock-rows": answer(by_stock_row),
                                   "any-age": answer(by_market_day, oldest=10**6)}


def first_release(root):
    def answer(base):
        out = []
        for series, rows in groups(load(root, "releases", "series", "month", "published"), "series").items():
            months = {(m.year * 12 + m.month): r for m, r in groups(rows, "month").items()}
            pairs = []
            for m, items in months.items():
                before = [r for r in months.get(m - 1, []) if r["published"] <= items[0]["published"]]
                if before:
                    then = items[0]["value"] / base(before, months[m - 1])["value"] - 1
                    pairs.append((then, items[-1]["value"] / months[m - 1][-1]["value"] - 1))
            out.append({"series": series, "months": len(pairs), "sign_changes": sum((a > 0) != (b > 0) for a, b in pairs),
                        "avg_revision": sum(b - a for a, b in pairs) / len(pairs)})
        return out
    return answer(lambda known, every: known[-1]), {
        "later-revisions": answer(lambda known, every: every[-1]),
        "earlier-first-value": answer(lambda known, every: known[0])}


def support_clock(root):
    def answer(working=lambda m: m // 1440 % 7 < 5 and 540 <= m % 1440 < 1020, report=40000):
        clocks = collections.defaultdict(list)
        for items in groups(load(root, "tickets", "ticket", "at", "seq"), "ticket").values():
            ends = [i["at"] for i in items[1:]] + [items[-1]["at"] if report is None else report]
            clocks[items[0]["team"]].append(sum(
                working(m) for item, end in zip(items, ends) if item["status"] == "open" for m in range(item["at"], end)))
        return [{"team": team, "tickets": len(c), "breached": sum(v > 480 for v in c), "longest": max(c)}
                for team, c in clocks.items()]
    return answer(), {"round-the-clock": answer(working=lambda m: True), "last-status-dropped": answer(report=None)}


def retention(root):
    months = {customer: {r["date"].year * 12 + r["date"].month - 1 for r in rows}
              for customer, rows in groups(load(root, "orders", "customer", "date"), "customer").items()}
    june = 2026 * 12 + 5

    def answer(last):
        out = []
        for cohort in sorted({min(m) for m in months.values()}):
            members = [m for m in months.values() if min(m) == cohort]
            out += [{"cohort": f"{cohort // 12}-{cohort % 12 + 1:02d}", "months_later": k, "customers": len(members),
                     "active": sum(cohort + k in m for m in members)} for k in (1, 2, 3) if cohort + k <= last]
        return out
    right = answer(june - 1)
    return right, {"zero-missing": [r for r in right if r["active"]], "june-used": answer(june)}


def fifo_cost(root):
    def answer(split):
        stock, out = collections.defaultdict(list), {}
        for row in sorted(load(root, "receipts", "n") + load(root, "issues", "n"), key=lambda r: r["n"]):
            units = stock[row["item"]]
            if "unit_cost" in row:
                units += [row["unit_cost"]] * row["qty"]
                continue
            taken = units[:row["qty"]] if split else units[:1] * row["qty"]
            del units[:row["qty"]]
            key = (row["item"], f"{row['date']:%Y-%m}")
            total = out.setdefault(key, {"item": key[0], "month": key[1], "units": 0, "cost": 0})
            total["units"] += row["qty"]
            total["cost"] += sum(taken)
        return list(out.values())
    return answer(True), {"latest-cost": answer(False)}


def paid_streak(root):
    june = 2026 * 12 + 5

    def answer(paid=lambda total: total > 0, step=lambda before, m: m == before + 1):
        out = []
        for member, rows in groups(load(root, "charges", "member", "date"), "member").items():
            totals = collections.Counter()
            for r in rows:
                totals[r["date"].year * 12 + r["date"].month - 1] += r["amount"]
            runs, before = [], None
            for m in sorted(totals):
                if not paid(totals[m]):
                    before = None
                    continue
                if before is None or not step(before, m):
                    runs.append([])
                runs[-1].append(m)
                before = m
            best = max(runs, key=len)
            out.append({"member": member, "longest": len(best), "longest_from": f"{best[0] // 12}-{best[0] % 12 + 1:02d}",
                        "current": max((len(r) for r in runs if june in r), default=0)})
        return out
    return answer(), {"refunds-ignored": answer(paid=lambda total: True), "gaps-joined": answer(step=lambda b, m: True)}


def rate_limit(root):
    def answer(limit=50, rejected_pay=False):
        out = []
        for client, rows in groups(load(root, "requests", "client", "n"), "client").items():
            level, last, results = 50, rows[0]["sec"], []  # in tenths of a token
            for row in rows:
                level, last = min(limit, level + row["sec"] - last), row["sec"]
                results.append(level >= 10 * row["cost"])
                if results[-1] or rejected_pay:
                    level -= 10 * row["cost"]
            runs = [len(r) for r in "".join("ar"[not ok] for ok in results).split("a")]
            out.append({"client": client, "accepted": sum(results), "rejected": len(results) - sum(results),
                        "worst_run": max(runs)})
        return out
    return answer(), {"no-limit": answer(limit=10**9), "rejected-pay": answer(rejected_pay=True)}


def session_bars(root):
    def answer(last_trades=True, step=1):
        bars = {}
        for t in sorted(load(root, "trades", "seq"), key=lambda r: (r["ts"], step * r["seq"])):
            second = t["ts"].hour * 3600 + t["ts"].minute * 60 + t["ts"].second
            for opens, closes in ((570, 690), (780, 900)):
                if last_trades and second == closes * 60:
                    start = closes - 15
                elif opens * 60 <= second < closes * 60:
                    start = second // 900 * 15
                else:
                    continue
                bars.setdefault((t["symbol"], str(t["ts"].date()), start), []).append(t)
        return [{"symbol": symbol, "day": day, "start": start, "open": b[0]["price"], "close": b[-1]["price"],
                 "high": max(t["price"] for t in b), "low": min(t["price"] for t in b),
                 "volume": sum(t["qty"] for t in b)} for (symbol, day, start), b in bars.items()]
    return answer(), {"end-dropped": answer(last_trades=False), "ties-reversed": answer(step=-1)}


def customer_segments(root):
    def answer(ignore=("cancelled",), split=False):
        rows = [r for r in load(root, "purchases", "customer", "date") if r["status"] not in ignore]
        measures = [(r[-1]["date"].toordinal(), len(r), sum(x["amount"] for x in r))
                    for r in groups(rows, "customer").values()]
        n = len(measures)

        def scores(k):
            if split:
                order = sorted(range(n), key=lambda i: (measures[i][k], i))
                return {i: place * 4 // n + 1 for place, i in enumerate(order)}
            return {i: sum(other[k] < mine[k] for other in measures) * 4 // n + 1 for i, mine in enumerate(measures)}
        recency, frequency, amount = map(scores, range(3))
        found = {}
        for i, mine in enumerate(measures):
            r, f, m = recency[i], frequency[i], amount[i]
            name = ("champion" if min(r, f, m) >= 3 else "new" if r >= 3 and f == 1
                    else "at risk" if r <= 2 and m >= 3 else "other")
            total = found.setdefault(name, {"segment": name, "customers": 0, "revenue": 0})
            total["customers"] += 1
            total["revenue"] += mine[2]
        return list(found.values())
    return answer(), {"ties-split": answer(split=True), "cancelled-counted": answer(ignore=())}


def league_climbs(root):
    def answer(stay=True, dense=False):
        weeks = groups(load(root, "scores", "week", "player"), "week")
        totals, ranks = {}, collections.defaultdict(dict)
        for week in range(1, 21):
            for row in weeks[week]:
                totals[row["player"]] = totals.get(row["player"], 0) + row["points"]
            present = totals if stay else {r["player"]: totals[r["player"]] for r in weeks[week]}
            for player, points in present.items():
                better = [p for p in present.values() if p > points]
                ranks[player][week] = len(set(better) if dense else better) + 1
        out = []
        for player, by_week in ranks.items():
            places = list(by_week.values())
            climbs = [a - b for a, b in zip(places, places[1:]) if b < a]
            out.append({"player": player, "final_rank": places[-1], "best_rank": min(places),
                        "climbs": len(climbs), "biggest_climb": max(climbs, default=0)})
        return out
    return answer(), {"absent-left-out": answer(stay=False), "ranks-not-skipped": answer(dense=True)}


def freight_shares(root):
    def answer(rounded=False, weightless=True):
        charge = {r["shipment"]: r["cents"] for r in load(root, "freight", "shipment")}
        out = {}
        for shipment, lines in groups(load(root, "parcels", "shipment", "line"), "shipment").items():
            weights = [r["weight"] for r in lines]
            if not sum(weights):
                if not weightless:
                    continue
                weights = [1] * len(lines)
            whole, cents = sum(weights), charge[shipment]
            shares = [cents * w // whole for w in weights]
            cut = [cents * w % whole for w in weights]
            for i in sorted(range(len(lines)), key=lambda i: (-cut[i], i))[:cents - sum(shares)]:
                shares[i] += 1
            if rounded:
                shares = [(2 * cents * w + whole) // (2 * whole) for w in weights]
            for row, share in zip(lines, shares):
                total = out.setdefault(row["product"], {"product": row["product"], "lines": 0, "cents": 0})
                total["lines"] += 1
                total["cents"] += share
        return list(out.values())
    return answer(), {"each-rounded": answer(rounded=True), "weightless-dropped": answer(weightless=False)}


def basket_lift(root):
    def answer(returns=True, by_line=False):
        baskets = []
        for rows in groups(load(root, "receipt_lines", "receipt", "product"), "receipt").values():
            total, lines = collections.Counter(), collections.Counter()
            for r in rows:
                total[r["product"]] += r["qty"]
                lines[r["product"]] += 1
            bought = {p: lines[p] for p in total if total[p] > 0 or not returns}
            if bought:
                baskets.append(bought)
        products = sorted({p for b in baskets for p in b})
        alone = {p: sum(b.get(p, 0) if by_line else p in b for b in baskets) for p in products}
        out = []
        for a in products:
            for b in products:
                both = sum(x[a] * x[b] if by_line else 1 for x in baskets if a in x and b in x)
                if a < b and both >= 25:
                    out.append({"a": a, "b": b, "both": both, "lift": both * len(baskets) / (alone[a] * alone[b])})
        return out
    return answer(), {"returns-ignored": answer(returns=False), "lines-counted": answer(by_line=True)}


def probe_slots(root):
    def answer(limit=3, weighted=False):
        out = []
        for probe, rows in groups(load(root, "probes", "probe", "sec"), "probe").items():
            slots = collections.defaultdict(list)
            for r in rows:
                slots[r["sec"] // 600].append(r["temp"])
            mean = {s: sum(v) / len(v) for s, v in slots.items()}
            values = [t for v in slots.values() for t in v] if weighted else list(mean.values())
            filled, longest, order = [], 0, sorted(mean)
            for a, b in zip(order, order[1:]):
                longest = max(longest, b - a - 1)
                if b - a - 1 <= limit:
                    filled += [mean[a] + (mean[b] - mean[a]) * (s - a) / (b - a) for s in range(a + 1, b)]
            values += filled
            out.append({"probe": probe, "measured": len(mean), "filled": len(filled),
                        "avg_temp": sum(values) / len(values), "longest_gap": longest})
        return out
    return answer(), {"readings-weighted": answer(weighted=True), "all-gaps-filled": answer(limit=10**9)}


TASKS = [top_days, moving_average, rebound, sessions, funnel, fill_cost, drawdown, room_use, alarms,
         monthly_growth, lowest_balance, hot_runs, crossover_trades, heater_minutes, peak_lines, trailing_spend,
         split_drawdown, news_excess, first_release, support_clock, retention, fifo_cost, paid_streak, rate_limit,
         session_bars, customer_segments, league_climbs, freight_shares, basket_lift, probe_slots]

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
