"""What is measured: every workload, and how each engine is asked for it (#331).

A cell is one formulation of one workload in one engine. ``setup`` opens the
file; ``run`` is the timed region and holds the read, the decoding and the
query, for every engine. Each engine module is imported inside its functions,
so a measured process loads only the engine it measures.

All engines get the same knowledge: the file's rows lie in the order of its
keys. Where an engine has a formulation that uses it (DuckDB's ``OVER ()``) and
one that states the order in the query, both are cells.
"""

from __future__ import annotations

import operator
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

SESSION_GAP = 1800
WINDOW = 16
# The three-step funnel of bench_vs.py's Round 3.
STEPS = ("http://liver.ru/saint-peterburg", "http://liver.ru/place_rukodel", "http://liver.ru/belgorod")

HITS_KEYS = ("userid", "eventtime", "watchid")
SERIES_KEYS = ("key", "ts")


@dataclass(frozen=True)
class Workload:
    name: str
    title: str
    dataset: str
    question: str


WORKLOADS = (
    Workload("sessions", "Sessionization", "hits", "How many sessions are there, when a gap of more than 30 minutes starts a new one?"),
    Workload("funnel", "Three-step funnel", "hits", "How often does a user open three given kinds of page in consecutive events?"),
    Workload("features", "Per-key lag and rolling mean", "series", f"Each row's previous value and its mean over {WINDOW} rows, per key, as a table in memory."),
    Workload("top_urls", "Top 10 URLs (control)", "hits", "Which ten URLs have the most events? No order is involved."),
)


# The keys each query relies on the file being sorted by.
ORDERED_BY = {"sessions": HITS_KEYS, "funnel": HITS_KEYS, "features": SERIES_KEYS, "top_urls": ()}


@dataclass(frozen=True)
class Cell:
    workload: str
    engine: str
    variant: str
    setup: Callable[[str, int, str], Any]
    run: Callable[[Any], Any]

    @property
    def id(self) -> str:
        return f"{self.workload}/{self.engine}/{self.variant}"


CELLS: dict[str, Cell] = {}
# DuckDB's answer to each workload, with the order written in the query. Every
# cell, DuckDB's own included, must return the same.
REFERENCE = {
    "sessions": "sessions/duckdb/partitioned",
    "funnel": "funnel/duckdb/partitioned",
    "features": "features/duckdb/partitioned",
    "top_urls": "top_urls/duckdb/group-by",
}


def cell(workload: str, engine: str, variant: str) -> Callable[[Callable[[Any], Any]], Callable[[Any], Any]]:
    """Register the decorated function as the timed region of a cell."""

    def register(run: Callable[[Any], Any]) -> Callable[[Any], Any]:
        keys = ORDERED_BY[workload]

        def setup(path: str, threads: int, memory: str) -> Any:
            return SETUPS[engine](path, threads, memory, keys)

        added = Cell(workload, engine, variant, setup, run)
        CELLS[added.id] = added
        return run

    return register


# --- SeqFrame -----------------------------------------------------------------


def seqframe_setup(path: str, threads: int, memory: str, keys: tuple[str, ...]) -> Any:
    from seqframe import SeqFrame
    from seqframe._testing import pinned_engine

    # The Parquet kernels run on rayon's pool, which takes its size from the
    # environment (set by the controller), not from the pin.
    if os.environ.get("RAYON_NUM_THREADS") != str(threads):
        raise RuntimeError(f"RAYON_NUM_THREADS is {os.environ.get('RAYON_NUM_THREADS')}, not {threads}")
    # A table keeps the layout in effect when its reader ran.
    with pinned_engine(target_partitions=threads):
        table = SeqFrame.read_parquet(path)
    # A declared order makes the scan one partition, so a query that needs no
    # order does not declare one.
    return table.assume_sorted(*keys) if keys else table


@cell("sessions", "seqframe", "kernel")
def seqframe_sessions_kernel(t: Any) -> int:
    """The shape BENCHMARK.md documents: the parallel Parquet kernel counts the boundaries."""
    return t.group_ordered(
        lambda r: (r.userid != r.userid.shift(1)) | (r.eventtime - r.eventtime.shift(1) > SESSION_GAP)
    ).first().count()


@cell("sessions", "seqframe", "general")
def seqframe_sessions_general(t: Any) -> int:
    """The same question with one comparison's operands swapped, which the kernel does not take."""
    return t.group_ordered(
        lambda r: (r.userid.shift(1) != r.userid) | (r.eventtime - r.eventtime.shift(1) > SESSION_GAP)
    ).first().count()


@cell("funnel", "seqframe", "kernel")
def seqframe_funnel(t: Any) -> int:
    first, second, third = STEPS
    return t.search_pattern_count(
        lambda r: r.url.s.starts_with(first),
        lambda r: r.url.s.starts_with(second),
        lambda r: r.url.s.starts_with(third),
        partition_by="userid",
    )


@cell("features", "seqframe", "windows")
def seqframe_features(t: Any) -> Any:
    return (
        t.derive(
            lambda r: {
                "prev": r.v.shift(1, partition_by="key"),
                "mean": r.v.rolling(WINDOW, partition_by="key").mean(),
            }
        )
        .select("key", "ts", "prev", "mean")
        .to_arrow()
    )


@cell("top_urls", "seqframe", "lazy")
def seqframe_top_urls(t: Any) -> Any:
    counts = t.agg(by=lambda r: r.url, cnt=lambda g: g.url.count())
    return counts.sort("cnt", "url", desc=[True, False]).slice(0, 10).to_arrow()


@cell("top_urls", "seqframe", "collected")
def seqframe_top_urls_collected(t: Any) -> Any:
    """The counts are collected first: a stable sort reads its input as one stream,
    which otherwise keeps the aggregation below it on one thread."""
    counts = t.agg(by=lambda r: r.url, cnt=lambda g: g.url.count()).collect()
    return counts.sort("cnt", "url", desc=[True, False]).slice(0, 10).to_arrow()


# --- DuckDB -------------------------------------------------------------------


def duckdb_setup(path: str, threads: int, memory: str, keys: tuple[str, ...]) -> Any:
    import duckdb

    con = duckdb.connect(config={"threads": threads, "memory_limit": memory})
    literal = path.replace("'", "''")  # A view's definition takes no parameters.
    con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{literal}')")
    return con


@cell("sessions", "duckdb", "partitioned")
def duckdb_sessions(con: Any) -> int:
    return con.execute(f"""
        SELECT count(*) FROM (
            SELECT eventtime, lag(eventtime) OVER (PARTITION BY userid ORDER BY eventtime) AS prev FROM t
        ) WHERE prev IS NULL OR eventtime - prev > {SESSION_GAP}
    """).fetchone()[0]


@cell("sessions", "duckdb", "file-order")
def duckdb_sessions_file_order(con: Any) -> int:
    """``OVER ()`` reads the rows as they lie, so nothing is partitioned or sorted."""
    return con.execute(f"""
        SELECT count(*) FROM (
            SELECT userid, eventtime, lag(userid) OVER () AS prev_user, lag(eventtime) OVER () AS prev FROM t
        ) WHERE prev_user IS NULL OR userid <> prev_user OR eventtime - prev > {SESSION_GAP}
    """).fetchone()[0]


def funnel_sql(user_window: str, same_user: str) -> str:
    # The steps are tested before the window, which then carries flags, not URLs.
    first, second, third = STEPS
    return f"""
        SELECT count(*) FROM (
            SELECT s1, lead(s2, 1) OVER ({user_window}) AS s2, lead(s3, 2) OVER ({user_window}) AS s3
                {', userid, lead(userid, 2) OVER () AS last_user' if same_user else ''}
            FROM (
                SELECT userid, eventtime, watchid, starts_with(url, '{first}') AS s1,
                    starts_with(url, '{second}') AS s2, starts_with(url, '{third}') AS s3
                FROM t
            )
        ) WHERE s1 AND s2 AND s3 {same_user}
    """


@cell("funnel", "duckdb", "partitioned")
def duckdb_funnel(con: Any) -> int:
    return con.execute(funnel_sql("PARTITION BY userid ORDER BY eventtime, watchid", "")).fetchone()[0]


@cell("funnel", "duckdb", "file-order")
def duckdb_funnel_file_order(con: Any) -> int:
    # The file is sorted by user, so the third event's user is the second's too.
    return con.execute(funnel_sql("", "AND userid = last_user")).fetchone()[0]


@cell("features", "duckdb", "partitioned")
def duckdb_features(con: Any) -> Any:
    """Its rows come back in no stated order; asking for one would cost DuckDB another sort."""
    return con.sql(f"""
        SELECT key, ts, lag(v) OVER w AS prev,
            avg(v) OVER (w ROWS BETWEEN {WINDOW - 1} PRECEDING AND CURRENT ROW) AS mean
        FROM t WINDOW w AS (PARTITION BY key ORDER BY ts)
    """).to_arrow_table()


@cell("top_urls", "duckdb", "group-by")
def duckdb_top_urls(con: Any) -> Any:
    return con.sql(
        "SELECT url, count(*) AS cnt FROM t GROUP BY url ORDER BY cnt DESC, url LIMIT 10"
    ).to_arrow_table()


# --- Polars -------------------------------------------------------------------


def polars_setup(path: str, threads: int, memory: str, keys: tuple[str, ...]) -> Any:
    import polars as pl  # POLARS_MAX_THREADS is set by the controller

    if pl.thread_pool_size() != threads:
        raise RuntimeError(f"Polars runs {pl.thread_pool_size()} threads, not {threads}")
    return pl.scan_parquet(path)


def polars_sessions_query(t: Any) -> Any:
    import polars as pl

    user, time = pl.col("userid"), pl.col("eventtime")
    starts = (user != user.shift(1)) | (time - time.shift(1) > SESSION_GAP)
    return t.select(starts.fill_null(True).sum())


def polars_funnel_query(t: Any) -> Any:
    import polars as pl

    first, second, third = (pl.col("url").str.starts_with(step) for step in STEPS)
    user = pl.col("userid")
    return t.select((first & second.shift(-1) & third.shift(-2) & (user == user.shift(-2))).sum())


def polars_features_query(t: Any) -> Any:
    import polars as pl

    return t.select(
        "key",
        "ts",
        pl.col("v").shift(1).over("key").alias("prev"),
        pl.col("v").rolling_mean(WINDOW, min_samples=1).over("key").alias("mean"),
    )


def polars_top_urls_query(t: Any) -> Any:
    import polars as pl

    return t.group_by("url").agg(pl.len().alias("cnt")).sort("cnt", "url", descending=[True, False]).head(10)


def register_polars() -> None:
    """Polars has two engines and says which is faster depends on the query: both are cells."""
    queries = {
        "sessions": (polars_sessions_query, True),
        "funnel": (polars_funnel_query, True),
        "features": (polars_features_query, False),
        "top_urls": (polars_top_urls_query, False),
    }
    for workload, (query, scalar) in queries.items():
        for engine in ("in-memory", "streaming"):

            def run(t: Any, query: Any = query, scalar: bool = scalar, engine: str = engine) -> Any:
                frame = query(t).collect(engine=engine)
                return frame.item() if scalar else frame

            cell(workload, "polars", engine)(run)


register_polars()


# --- pandas -------------------------------------------------------------------


def pandas_setup(path: str, threads: int, memory: str, keys: tuple[str, ...]) -> Any:
    import pandas  # noqa: F401  (its import is not part of the timed region)
    import pyarrow as pa

    pa.set_cpu_count(threads)  # Reading is parallel; the queries are not.
    return path


@cell("sessions", "pandas", "numpy")
def pandas_sessions(path: str) -> int:
    """On NumPy arrays: ``Series.shift`` makes integers floats, which cannot hold these user IDs."""
    import pandas as pd

    frame = pd.read_parquet(path, columns=["userid", "eventtime"])
    user, time = frame["userid"].to_numpy(), frame["eventtime"].to_numpy()
    starts = (user[1:] != user[:-1]) | (time[1:] - time[:-1] > SESSION_GAP)
    return int(starts.sum()) + min(len(user), 1)


@cell("funnel", "pandas", "numpy")
def pandas_funnel(path: str) -> int:
    import pandas as pd

    frame = pd.read_parquet(path, columns=["userid", "url"])
    user = frame["userid"].to_numpy()
    first, second, third = (frame["url"].str.startswith(step).to_numpy(dtype=bool) for step in STEPS)
    return int((first[:-2] & second[1:-1] & third[2:] & (user[:-2] == user[2:])).sum())


@cell("features", "pandas", "groupby")
def pandas_features(path: str) -> Any:
    import pandas as pd

    frame = pd.read_parquet(path, columns=["key", "ts", "v"])
    groups = frame.groupby("key", sort=False)["v"]
    prev = groups.shift(1)
    # Groups come back one after the other, which is the file's order.
    mean = groups.rolling(WINDOW, min_periods=1).mean().to_numpy()
    return pd.DataFrame({"key": frame["key"], "ts": frame["ts"], "prev": prev, "mean": mean})


@cell("top_urls", "pandas", "value-counts")
def pandas_top_urls(path: str) -> Any:
    import pandas as pd

    counts = pd.read_parquet(path, columns=["url"])["url"].value_counts(sort=False)
    # Ties are broken by URL, among the rows that can be in the answer.
    top = counts.loc[counts >= counts.nlargest(10).iloc[-1]].rename("cnt").rename_axis("url").reset_index()
    return top.sort_values(["cnt", "url"], ascending=[False, True]).head(10)


SETUPS: dict[str, Callable[[str, int, str, tuple[str, ...]], Any]] = {
    "seqframe": seqframe_setup,
    "duckdb": duckdb_setup,
    "polars": polars_setup,
    "pandas": pandas_setup,
}
ENGINES = tuple(SETUPS)


# --- Answers ------------------------------------------------------------------


class InvalidResult(Exception):
    """A result that cannot be the right one: a value that is no exact integer where one belongs."""


def exact_integers(column: Any, name: str) -> tuple[Any, Any]:
    """An Arrow column as int64 values and a mask of the missing ones, which are 0.

    pandas writes a column of integers with gaps as floats with NaN, so NaN is
    missing and a float is taken for the integer it equals. Any other value
    raises: a fraction, an infinity, an integer outside int64, or a float from
    2**53 on, where neighbouring integers become the same float.
    """
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc

    floating = pa.types.is_floating(column.type)
    if not floating and not pa.types.is_integer(column.type):
        raise InvalidResult(f"{name} is {column.type}, not an integer column")
    missing = pc.is_null(column, nan_is_null=True).to_numpy(zero_copy_only=False)
    values = pc.fill_null(column, 0).to_numpy(zero_copy_only=False)
    if floating:
        values = np.where(missing, 0, values)
        wrong = (values != np.trunc(values)) | (np.abs(values) >= 2**53)
    else:
        wrong = values > np.iinfo(np.int64).max  # Only a uint64 can be.
    if wrong.any():
        raise InvalidResult(f"{name} holds {values[wrong][0]}, which is no exact int64")
    return values.astype(np.int64), missing


def answer(workload: str, result: Any) -> Any:
    """A cell's result as JSON, equal between engines exactly when the results are.

    Counts are themselves. A top-10 is its rows. A table is its row count and
    a digest of its rows in any order, as int64 and float64 values bit for
    bit: the series' values are small integers, so each sum is exact and each
    mean is one correctly rounded division in every engine. Raises
    ``InvalidResult`` where a value is no exact integer and should be one.
    """
    if workload in ("sessions", "funnel"):
        try:
            return operator.index(result)
        except TypeError:
            raise InvalidResult(f"the count is {result!r}, not an integer") from None
    table = as_arrow(result)
    if workload == "top_urls":
        urls = (u.decode() if isinstance(u, bytes) else u for u in table["url"].to_pylist())
        counts, missing = exact_integers(table["cnt"].combine_chunks(), "cnt")
        if missing.any():
            raise InvalidResult("cnt has a missing value")
        return [[url, count] for url, count in zip(urls, counts.tolist(), strict=True)]
    return table_digest(table)


def as_arrow(result: Any) -> Any:
    import pyarrow as pa

    if isinstance(result, pa.Table):
        return result
    if hasattr(result, "to_arrow"):
        return result.to_arrow()
    return pa.Table.from_pandas(result, preserve_index=False)


def table_digest(table: Any) -> dict[str, Any]:
    """A digest of the rows whatever their order, in constant memory.

    It runs between timed trials, so it must not leave large allocations for
    the next trial's peak: it reads 65,536 rows at a time. Each row is hashed
    to two 64-bit numbers, which are summed.
    """
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc

    if table.schema.field("mean").type != pa.float64():
        raise InvalidResult(f"mean is {table.schema.field('mean').type}, not float64")
    sums = np.zeros(2, dtype=np.uint64)
    for batch in table.select(["key", "ts", "prev", "mean"]).to_batches(max_chunksize=1 << 16):
        hashes = [np.full(batch.num_rows, seed, dtype=np.uint64) for seed in (0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F)]
        columns = [exact_integers(batch[name], name) for name in ("key", "ts", "prev")]
        missing = pc.is_null(batch["mean"], nan_is_null=True).to_numpy(zero_copy_only=False)
        columns.append((np.where(missing, 0, pc.fill_null(batch["mean"], 0)), missing))
        for values, missing in columns:
            hashes = [mixed(mixed(h ^ values.view(np.uint64)) ^ missing.astype(np.uint64)) for h in hashes]
        sums += np.array([h.sum(dtype=np.uint64) for h in hashes], dtype=np.uint64)
    return {"rows": table.num_rows, "digest": "".join(f"{int(s):016x}" for s in sums)}


def mixed(x: Any) -> Any:
    """splitmix64's finalizer: every input bit changes about half of the output's."""
    import numpy as np

    x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return x ^ (x >> np.uint64(31))


def in_key_order(result: Any) -> bool:
    """Whether a table's rows came back in the order of the file, by strictly rising ``(key, ts)``."""
    last = (None, None)
    for batch in as_arrow(result).select(list(SERIES_KEYS)).to_batches(max_chunksize=1 << 16):
        key, ts = (column.to_numpy() for column in batch.columns)
        rising = (key[1:] > key[:-1]) | ((key[1:] == key[:-1]) & (ts[1:] > ts[:-1]))
        if not rising.all() or (last[0] is not None and len(key) and last >= (key[0], ts[0])):
            return False
        if len(key):
            last = (key[-1], ts[-1])
    return True
