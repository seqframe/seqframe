# SeqFrame in an application

Read this when the query stays in a code base: a package, a service, a scheduled job. Others will change the code and SeqFrame will be upgraded, so errors have to surface in tests, not in the numbers.

## Put each calculation in a function

A calculation takes a table and returns a table. Reading files, `collect()` and writing stay with the caller, so tests can pass small tables and callers can chain functions without running anything.

```python
from seqframe import SeqFrame, if_else

def momentum(bars: SeqFrame, days: int = 3) -> SeqFrame:
    """Average close and return over `days` rows per symbol. NULL while the history is too short."""
    t = bars.sort("symbol", "day").derive(
        n=lambda r: r.close.rolling(days, partition_by="symbol").count(),
        mean=lambda r: r.close.rolling(days, partition_by="symbol").mean(),
        base=lambda r: r.close.shift(days, partition_by="symbol"),
    )
    return t.derive(
        average=lambda r: if_else(r.n == days, r.mean, None),
        change=lambda r: r.close / r.base - 1,
    ).select("symbol", "day", "average", "change")
```

- **Sort inside the function** when it needs an order. Do not rely on the caller's.
- **Sort before you return** the result of a `join` or `group_by`. They have no row order.
- **State the warm-up.** `rolling(n)` gives values from the first row on. If short windows must not count, set them to NULL as above.
- **Missing dates:** `shift(1)` is the previous row. Fill the calendar first, or compare the dates.
- **Keep event-by-event state in Python**, such as orders against a cash balance. Let SeqFrame compute what does not depend on that state.

## Test each function three ways

```python
import random

def bars(days=60):
    rnd = random.Random(1)
    rows = [{"symbol": s, "day": d, "close": float(rnd.randint(10, 99))} for s in "ABC" for d in range(days)]
    rnd.shuffle(rows)
    return rows

# 1. The schema, on a table without rows. This builds the plan and reads no data.
empty = SeqFrame.from_rows(bars(1)).filter(lambda r: r.day < 0)
assert dict(momentum(empty).schema) == {"symbol": "string", "day": "int64", "average": "float64", "change": "float64"}

# 2. An independent calculation, in plain Python or SQL.
def expected(rows, days=3):
    out = []
    for symbol in sorted({r["symbol"] for r in rows}):
        own = sorted((r for r in rows if r["symbol"] == symbol), key=lambda r: r["day"])
        for i, r in enumerate(own):
            last = [x["close"] for x in own[max(0, i - days + 1): i + 1]]
            average = sum(last) / days if len(last) == days else None
            change = r["close"] / own[i - days]["close"] - 1 if i >= days else None
            out.append((symbol, r["day"], average, change))
    return out

def same(a, b):
    return a == b or None not in (a, b) and abs(a - b) < 1e-9

rows = bars()
got = [tuple(r.values()) for r in momentum(SeqFrame.from_rows(rows)).sort("symbol", "day").to_dicts()]
want = expected(rows)
assert len(got) == len(want)
assert all(g[:2] == w[:2] and same(g[2], w[2]) and same(g[3], w[3]) for g, w in zip(got, want))

# 3. Later rows change nothing: the first days alone give the same result.
early = momentum(SeqFrame.from_rows([r for r in rows if r["day"] <= 30])).sort("symbol", "day").to_dicts()
assert [tuple(r.values()) for r in early] == [g for g in got if g[1] <= 30]
print(len(got), "rows checked")
```

```text
180 rows checked
```

| Check | Finds | Misses |
|---|---|---|
| Type checker (pyright; the package is typed) | unknown methods, `cast(int)`, a name `seqframe` does not export | columns that do not exist, `and` in a lambda |
| Schema without rows | those as well, windows without a declared order, types that do not match | valid code that computes the wrong number |
| Independent calculation | a missing `partition_by`, windows that are one row off | a requirement both sides misread |
| Later rows change nothing | a look into the future | everything else |

When the query and the independent calculation disagree, find out which side is wrong. Do not adapt the independent calculation to the query. Use generated data with several groups, shuffled rows, ties and gaps. If the real result can hold floats that differ in the last digits, compare the third check with a tolerance too.

## Services, workers and scheduled jobs

- **Threads work.** A running query releases the GIL. In an async service, run the call that reads the result in a thread: `await asyncio.to_thread(query.to_dicts)`.
- **Do not `fork` after SeqFrame was used.** In 0.3.0, if a process has run a query or opened a Parquet file and is then forked, a query in the child hangs without an error ([seqframe#652](https://github.com/seqframe/seqframe/issues/652)). `fork` is what `multiprocessing` and `ProcessPoolExecutor` use by default on Linux with Python 3.13. Pass `multiprocessing.get_context("spawn")`, as `mp_context` for the executor.
- **A timeout has to end a process.** A running query cannot be interrupted ([performance.md](performance.md)), and cancelling its thread or task does not stop it. Run a query that may take too long in a child process, and call `kill()` on that when its time is up. Between the steps of a long calculation, check whether it was cancelled.
- **Tables do not cross processes.** A `SeqFrame` cannot be pickled. Pass a file path or an Arrow table.
- **Each process starts one engine thread per available CPU**, and 0.3.0 has no public setting for the number. With several workers on one Linux machine, call `os.sched_setaffinity(0, cpus)` in a worker before it imports `seqframe`.

## Dependencies and upgrades

- Pin the minor version, such as `seqframe>=0.3,<0.4`, and commit the lock file. Keep the copy of this Skill in step with it.
- 0.3.0 needs Python 3.13 or later. It has wheels for Linux (x86-64, aarch64) and for macOS on Apple silicon.
- Where results are stored, store the SeqFrame version with them.
- v0.5 is planned with incompatible changes. A removed name raises. Some spellings stay and give other results, for example `rolling` over a short window becomes NULL except for `count`, integer `/` becomes true division, and `str.split` counts from 0. So have the independent checks pass on the old version first, then upgrade and run them again.
