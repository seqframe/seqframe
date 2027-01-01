"""Where a known row order is lost, which sorts follow from that, and what they cost (BENCH-08, #669).

Every workload states what is true of its input's order in ``ORDER``, and the
independent answer checks that statement against the data before it answers. So
a sort in a plan can be called redundant or essential from the data, not from
what the planner believed. ``order_matrix.py`` puts the two next to each other.

The same rows are read from three sources: a Parquet file, a ``MemTable`` that
``assume_sorted`` fills, and the one ordered stream ``collect()`` returns.
Rows can tie on the declared keys. Except in the ``ties_`` family, a query returns
only what such rows share, so that it has one right answer in any order of ties:
docs/reference/limitations.md says where SeqFrame does not keep that order (#585).

Select a family with ``--workload``; docs/BENCHMARK_ORDERING.md has the runs. The
reference reads whole files, so do not measure two of the large ones in one run.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from crossver.api import SCALAR, STREAM, SUM_TOLERANCE, Adapter, CatalogDataset, Dataset, Suite, Workload, table_class

# What is true of the rows a query reads, whatever the planner knows of it.
DECLARED = "declared"  # The declared order is the order the query needs.
DERIVABLE = "derivable"  # The needed order follows from the declared one through an alias or a monotone expression.
WITHHELD = "withheld"  # The rows are in the needed order, and the query does not say so.
ESSENTIAL = "essential"  # The rows are not in the needed order.
UNORDERED = "unordered"  # The query needs no order.

ORDER: dict[str, str] = {}
# Workloads whose answer needs tied rows in the order of the input, which a declared order does not promise today.
TIE_SENSITIVE: set[str] = set()

TRIP = ("PULocationID", "tpep_pickup_datetime", "tpep_dropoff_datetime")
TRIP_COLUMNS = (*TRIP, "trip_distance", "total_amount")
# All keys of the 2023 file, a float among them.
MANIFEST = (*TRIP, "DOLocationID", "VendorID", "payment_type", "total_amount")
EVENT = ("actor_id", "created_at", "id")
EVENT_COLUMNS = (*EVENT, "event_type", "actor_login", "repo_name")
VIEWS = ("count_views", "domain_code", "page_title", "hour_ts")
VIEWS_DESC = [True, False, False, False]

# The catalog replaces names by hexadecimal digests, so only a pattern over those digits can match.
REPOSITORY_NAME = "^[A-Za-z].*(da|be|7e).*[0-9]$"
POPULAR = 5000
TOP = 100


# --- Data ---------------------------------------------------------------------


def catalog(dataset_id: str, dataset: str, manifest_digest: str, profile: str, variant: str) -> CatalogDataset:
    return CatalogDataset(
        id=dataset_id,
        repository="https://github.com/seqframe/benchmark-datasets.git",
        commit="25fb468bf3ab29dc8d591b4b6da779b7bf3bc969",
        snapshot="v0.2.0",
        dataset=dataset,
        profile=profile,
        variant=variant,
        manifest_digest=manifest_digest,
    )


TAXI_2023 = ("nyc_tlc_yellow_2023", "6bf9ddecb8e78605654f4ea20a65027bb5c67e95a634e153f50913d876678a09")
TAXI_2025 = ("nyc_tlc_yellow_2025", "232a0d3035dac88ff783ec3e428feced7d24c492be36218910b6f7af81eba9bc")
GITHUB = ("gh_archive_2024_01", "e645c7bf4fbd5c8778e734b6f84cf79ebad884da9e013a63a84eedddaf76256d")
WIKIMEDIA = ("wikimedia_pageviews_2024_01_6h", "be1489b5766a249591bd736ca1b045e10aed4dee50161a285555a0902f7c294d")


def clocks(dataset: Dataset) -> Any:
    """Columns that ascend together, and whose images under one expression do not all do so.

    ``near_limit + 2**62`` wraps around. ``month_end`` plus a month clamps two
    days to one. ``local`` and ``utc`` are the same instants, across the end of
    daylight saving in New York, where the local minute of the day goes back.
    ``late`` is ``id`` with its last two values exchanged.
    """
    import numpy as np
    import pyarrow as pa

    n = dataset.rows
    row = np.arange(n, dtype=np.int64)
    instants = np.datetime64("2024-11-03T04:00:00", "us").astype(np.int64) + row * (12 * 3600 * 10**6 // n)
    late = row.copy()
    late[-2:] = late[-2:][::-1]
    return pa.table(
        {
            "id": pa.array(row),
            "small": pa.array(row.astype(np.int32)),
            "near_limit": pa.array(2**61 + row * (2**62 // n)),
            "month_end": pa.array(
                # One microsecond less than an even share, or the two days would meet at the same times of day.
                np.datetime64("2023-01-30T00:00:00", "us").astype(np.int64) + row * (48 * 3600 * 10**6 // n - 1),
                pa.timestamp("us"),
            ),
            "utc": pa.array(instants, pa.timestamp("us")),
            "local": pa.array(instants, pa.timestamp("us", "America/New_York")),
            "late": pa.array(late),
            "value": pa.array(np.random.default_rng(dataset.seed).integers(0, 1_000_000, n).astype(np.int64)),
        }
    )


# --- Sources ------------------------------------------------------------------


def scan(package: Any, path: str) -> Any:
    return table_class(package).read_parquet(path)


def parquet(columns: tuple[str, ...], *keys: str) -> Callable[[Any, str], Any]:
    return lambda package, path: scan(package, path).assume_sorted(*keys)


def memory(columns: tuple[str, ...], *keys: str) -> Callable[[Any, str], Any]:
    """A ``MemTable`` with a declared order: what ``assume_sorted`` makes of a table that is not a Parquet scan."""
    return lambda package, path: scan(package, path).select(*columns).assume_sorted(*keys)


def stream(columns: tuple[str, ...], *keys: str) -> Callable[[Any, str], Any]:
    """The same rows and order as one stream, as ``collect()`` reads its rows back."""
    return lambda package, path: scan(package, path).assume_sorted(*keys).select(*columns).collect()


SOURCES = {"parquet": parquet, "memory": memory, "stream": stream}


def rebatched(package: Any, path: str) -> Any:
    """A ``MemTable`` whose batch count is the rows over the run's batch size, whatever the file's row groups are."""
    import pyarrow.parquet as pq

    table = pq.read_table(path, columns=list(TRIP_COLUMNS)).combine_chunks()
    return table_class(package).from_arrow(table).assume_sorted(*TRIP)


def events(rows: int, chunk: int | None = None) -> Callable[[Any, str], Any]:
    """The first ``rows`` events in memory: one chunk, or chunks of ``chunk`` rows."""

    def setup(package: Any, path: str) -> Any:
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pq.read_table(path, columns=list(EVENT)).slice(0, rows).combine_chunks()
        if chunk is not None:
            table = pa.Table.from_batches(table.to_batches(max_chunksize=chunk))
        return table_class(package).from_arrow(table)

    return setup


def split(rows: int, overlapping: bool) -> list[Any]:
    """The rows of each of four files: consecutive ranges, or every fourth row."""
    import numpy as np

    return [np.arange(i, rows, 4) for i in range(4)] if overlapping else np.array_split(np.arange(rows), 4)


# The SHA-256 of each file of a layout, as ``write_files`` makes them of ``clocks-1m`` with the harness's pinned pyarrow.
# The answers depend on the rows alone, so they would not show that the files have other ranges, row groups or encodings.
LAYOUTS = {
    "disjoint": {
        "part-0.parquet": "e695acff96f4c6ae4e01ad41ecbe27a4b69cd11e5b62b7460b3d04e03c8aad84",
        "part-1.parquet": "97f239da6b8346bfc66eaf84dfd7a770c812662d79ad53cab6678f0f79607f0d",
        "part-2.parquet": "6f8a3e928f8d6b9d644536412a2b12f7c58c2efcfdc1d819f7850c1ddae88d46",
        "part-3.parquet": "eb9076d59877cbae2a051eb6838245df2f54def8a7c48411ae80fbf21b5a43c0",
    },
    "overlapping": {
        "part-0.parquet": "2cd15d430cc3a501dd64e80e56688f890cb728f4903310e7bb5133a4414cce64",
        "part-1.parquet": "143d5f181c22a63ac117025c7e73c3acd833e5fbe81d6f9dd25db17b123790c4",
        "part-2.parquet": "c2252784453e70f31cdb65c789e4e4f58ab358d1af991012db4aa2e86cc833c1",
        "part-3.parquet": "bd8f19c9831f7c02ee50b175e2a74e17cf505703fe8563095f32d9482b9ed88a",
    },
}


def files(overlapping: bool) -> Callable[[Any, str], Any]:
    """The dataset as four files, each in the order of ``id``, whose ranges of ``id`` follow each other or overlap.

    They are kept beside the dataset. The first process on a host that needs them has another process write them, and
    waits until they are synced: Arrow's memory and threads would stay in a measured process, and the writeback would
    meet its trials. So only the ``setup_s`` of that process is much longer. Every process checks the files against
    ``LAYOUTS``, and the directory is named after the layout, so files of another recipe are never read for these.
    """
    layout = "overlapping" if overlapping else "disjoint"

    def setup(package: Any, path: str) -> Any:
        import hashlib
        import os
        import subprocess
        import sys

        frozen = LAYOUTS[layout]
        name = hashlib.sha256("".join(frozen.values()).encode()).hexdigest()[:16]
        directory = f"{path.removesuffix('.parquet')}-{layout}-{name}"
        if not os.path.isdir(directory):
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            code = f"import sys; sys.path.append(sys.argv[1]); from {__name__} import write_files as w; w(*sys.argv[2:])"
            how = "overlapping" if overlapping else ""
            subprocess.run([sys.executable, "-I", "-c", code, root, path, directory, how], check=True)
        held = {}
        for part in sorted(os.listdir(directory)):
            with open(f"{directory}/{part}", "rb") as file:
                held[part] = hashlib.file_digest(file, "sha256").hexdigest()
        if held != frozen:
            wrong = ", ".join(sorted(part for part in held.keys() | frozen.keys() if held.get(part) != frozen.get(part)))
            raise ValueError(f"{directory} is not the layout of this suite, by the digest of {wrong}: delete it")
        return scan(package, directory)

    return setup


def write_files(path: str, directory: str, overlapping: str) -> None:
    """Write the four files elsewhere and rename them into place, so that ``directory`` is complete or absent.

    They are read-only, as the harness's own datasets are. ``files`` checks their digests, whoever wrote them.
    """
    import os
    import tempfile

    import pyarrow.parquet as pq

    table = pq.read_table(path)
    with tempfile.TemporaryDirectory(prefix="files-", dir=os.path.dirname(path)) as scratch:
        partial = f"{scratch}/files"
        os.mkdir(partial)
        for i, part in enumerate(split(len(table), bool(overlapping))):
            with open(f"{partial}/part-{i}.parquet", "xb") as file:
                pq.write_table(table.take(part), file, row_group_size=50_000)
                file.flush()
                os.fchmod(file.fileno(), 0o444)
                os.fsync(file.fileno())
        entries = os.open(partial, os.O_RDONLY)
        os.fsync(entries)
        os.close(entries)
        try:
            os.rename(partial, directory)
        except OSError:
            if not os.path.isdir(directory):  # Another process was first.
                raise


# --- Queries ------------------------------------------------------------------


def lag(t: Any) -> Any:
    pickup = "tpep_pickup_datetime"
    return t.derive(previous=lambda r: r.tpep_pickup_datetime.shift(1)).select(pickup, "previous")


def boundaries(t: Any) -> Any:
    """The same window, and after it only the first trip of each zone but the first, so that the result is small."""
    return (
        t.derive(previous=lambda r: r.PULocationID.shift(1))
        .filter(lambda r: r.PULocationID != r.previous)
        .select("PULocationID", "tpep_pickup_datetime", "previous")
    )


def runs(t: Any) -> Any:
    return t.group_ordered(lambda r: r.PULocationID).first().count


def totals(t: Any) -> Any:
    return t.agg(
        by=lambda r: r.PULocationID, trips=lambda g: g.PULocationID.count(), total=lambda g: g.total_amount.sum()
    )


def named(t: Any) -> Any:
    return t.filter(lambda r: r.repo_name.s.regex_match(REPOSITORY_NAME))


def views(key: str) -> Callable[[Any], Any]:
    return lambda t: t.agg(by=lambda r: getattr(r, key), views=lambda g: g.count_views.sum())


def top(key: str) -> Callable[[Any], Any]:
    return lambda t: t.sort("views", key, desc=[True, False]).head(TOP)


def first_and_last(t: Any) -> Any:
    return t.agg(
        by=lambda r: r.domain_code, first=lambda g: g.page_title.first(), last=lambda g: g.page_title.last()
    )


def shifted_over(key: Callable[[Any], Any]) -> Callable[[Any], Any]:
    return lambda t: t.derive(previous=lambda r: r.value.shift(1).over(order_by=key(r))).select("id", "previous")


def minute_of_day(column: str) -> Callable[[Any], Any]:
    return lambda r: getattr(r, column).dt.hour() * 60 + getattr(r, column).dt.minute()


# --- Independent answers ------------------------------------------------------


def in_order(t: Any, keys: tuple[str, ...], desc: tuple[str, ...] = ()) -> bool:
    """Whether no row of ``t`` is before its predecessor in the order of ``keys``."""
    import pyarrow.compute as pc

    after, tied = None, None
    for key in keys:
        column = t[key].combine_chunks()
        if column.null_count:
            raise ValueError(f"{key} has NULLs, which this check does not place")
        before, following = column[:-1], column[1:]
        less = pc.call_function("greater" if key in desc else "less", [before, following])
        same = pc.call_function("equal", [before, following])
        after = less if after is None else pc.call_function("or", [after, pc.call_function("and", [tied, less])])
        tied = same if tied is None else pc.call_function("and", [tied, same])
    return pc.call_function("all", [pc.call_function("or", [after, tied])]).as_py() is not False


def put_in_order(t: Any, keys: tuple[str, ...], already: bool, desc: tuple[str, ...] = ()) -> Any:
    """``t`` stably sorted by ``keys``. ``already`` is what the workload claims of its input, and is checked."""
    import pyarrow.compute as pc

    if in_order(t, keys, desc) != already:
        raise ValueError(f"the rows are {'not ' if already else ''}in the order of {', '.join(keys)}")
    if already:
        return t
    order = [(key, "descending" if key in desc else "ascending") for key in keys]
    return t.take(pc.call_function("sort_indices", [t], pc.SortOptions(order)))  # Arrow's sort is stable.


def lagged(t: Any, value: str, *kept: str) -> Any:
    import pyarrow as pa

    column = t[value].combine_chunks()
    previous = pa.concat_arrays([pa.nulls(1, column.type), column[:-1]])
    return pa.table({**{name: t[name] for name in kept}, "previous": previous})


def count(n: Any) -> Any:
    import pyarrow as pa

    return pa.table({"count": pa.array([int(n)], pa.int64())})


def expect_lag(keys: tuple[str, ...], already: bool) -> Callable[[Any], Any]:
    def expected(t: Any) -> Any:
        return lagged(put_in_order(t.select(list(keys)), keys, already), "tpep_pickup_datetime", "tpep_pickup_datetime")

    return expected


def expect_filtered_lag(t: Any) -> Any:
    import pyarrow.compute as pc

    kept = put_in_order(t, TRIP, True).filter(pc.call_function("greater", [t["trip_distance"], 1.0]))
    return lagged(kept, "tpep_pickup_datetime", "tpep_pickup_datetime")


def expect_derived_lag(t: Any) -> Any:
    import pyarrow.compute as pc

    zones = put_in_order(t, TRIP, True)["PULocationID"]
    return lagged(t.append_column("scaled", pc.call_function("multiply", [zones, 2])), "scaled", "scaled")


def expect_boundaries(already: bool) -> Callable[[Any], Any]:
    def expected(t: Any) -> Any:
        import pyarrow.compute as pc

        t = put_in_order(t.select(list(TRIP)), TRIP, already)
        t = lagged(t, "PULocationID", "PULocationID", "tpep_pickup_datetime")
        return t.filter(pc.call_function("not_equal", [t["PULocationID"], t["previous"]]))

    return expected


def expect_file_order(t: Any) -> Any:
    return put_in_order(t, TRIP, True).select(["PULocationID", "total_amount"])


def expect_kept(t: Any) -> Any:
    import pyarrow.compute as pc

    return expect_file_order(t.filter(pc.call_function("greater", [t["trip_distance"], 1.0])))


def expect_runs(key: str, keys: tuple[str, ...]) -> Callable[[Any], Any]:
    def expected(t: Any) -> Any:
        import numpy as np

        values = put_in_order(t.select(list(keys)), keys, True)[key].to_numpy()
        return count(1 + np.count_nonzero(values[1:] != values[:-1]))

    return expected


def expect_totals(t: Any) -> Any:
    import numpy as np
    import pyarrow as pa

    zones, index = np.unique(t["PULocationID"].to_numpy(), return_inverse=True)
    return pa.table(
        {
            "PULocationID": pa.array(zones, t.schema.field("PULocationID").type),
            "trips": pa.array(np.bincount(index).astype(np.int64)),
            "total": pa.array(np.bincount(index, weights=t["total_amount"].to_numpy())),
        }
    )


def expect_zone_sizes(t: Any) -> Any:
    import numpy as np
    import pyarrow as pa

    zones = put_in_order(t, TRIP, True)["PULocationID"]
    _, index, trips = np.unique(zones.to_numpy(), return_inverse=True, return_counts=True)
    return pa.table({"PULocationID": zones, "trips": pa.array(trips[index].astype(np.int64))})


def expect_named(t: Any) -> Any:
    import pyarrow.compute as pc

    kept = pc.call_function(
        "match_substring_regex", [t["repo_name"]], pc.MatchSubstringOptions(REPOSITORY_NAME)
    )
    if not 0 < pc.call_function("sum", [kept]).as_py() < t.num_rows:
        raise ValueError(f"{REPOSITORY_NAME} keeps none or all of the rows: an answer that checks nothing")
    return put_in_order(t, EVENT, True).filter(kept).select(["id", "repo_name"])


def expect_first_events(rows: int) -> Callable[[Any], Any]:
    return lambda t: put_in_order(t.slice(0, rows), EVENT, False).select(["actor_id", "id"])


def views_by(t: Any, key: str) -> Any:
    summed = t.select([key, "count_views"]).group_by(key).aggregate([("count_views", "sum")])
    return summed.rename_columns({"count_views_sum": "views"}).select([key, "views"])


def expect_popular(key: str) -> Callable[[Any], Any]:
    def expected(t: Any) -> Any:
        import pyarrow.compute as pc

        summed = views_by(t, key)
        return summed.filter(pc.call_function("greater_equal", [summed["views"], POPULAR]))

    return expected


def expect_top(key: str, *kept: str) -> Callable[[Any], Any]:
    return lambda t: (
        views_by(t, key).sort_by([("views", "descending"), (key, "ascending")]).slice(0, TOP).select(list(kept))
    )


def expect_first_and_last(top_only: bool) -> Callable[[Any], Any]:
    def expected(t: Any) -> Any:
        import numpy as np
        import pyarrow as pa

        t = put_in_order(t, VIEWS, True, desc=("count_views",)).select(["domain_code", "page_title"])
        rows = t.append_column("row", pa.array(np.arange(len(t), dtype=np.int64)))
        ends = rows.group_by("domain_code").aggregate([("row", "min"), ("row", "max")])
        table = pa.table(
            {
                "domain_code": ends["domain_code"],
                "first": t["page_title"].take(ends["row_min"]),
                "last": t["page_title"].take(ends["row_max"]),
            }
        )
        return table.sort_by("domain_code").slice(0, TOP) if top_only else table

    return expected


def images(t: Any) -> Any:
    """``clocks`` with the image of each column a workload orders by."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc

    def minutes(column: Any) -> Any:
        hours = pc.call_function("multiply", [pc.call_function("hour", [column]), 60])
        return pc.call_function("add", [hours, pc.call_function("minute", [column])])

    stamps = t["month_end"].to_numpy()
    day = stamps.astype("datetime64[D]")
    month = stamps.astype("datetime64[M]")
    following = (month + 1).astype("datetime64[D]")
    length = ((month + 2).astype("datetime64[D]") - following).astype(np.int64)
    clamped = following + np.minimum((day - month.astype("datetime64[D]")).astype(np.int64), length - 1)
    return (
        t.append_column("id_plus_one", pc.call_function("add", [t["id"], 1]))
        .append_column("wrapped", pa.array(t["near_limit"].to_numpy() + np.int64(2**62)))
        .append_column("next_month", pa.array(clamped.astype("datetime64[us]") + (stamps - day)))
        .append_column("minute_utc", minutes(t["utc"]))
        .append_column("minute_local", minutes(t["local"]))
    )


def expect_image_sort(key: str, already: bool) -> Callable[[Any], Any]:
    return lambda t: put_in_order(images(t), (key,), already).select(["id", "value"])


def expect_files_sort(overlapping: bool) -> Callable[[Any], Any]:
    """Of the rows as the files hold them, one after the other."""

    def expected(t: Any) -> Any:
        import numpy as np

        held = t.take(np.concatenate(split(len(t), overlapping)))
        return put_in_order(held, ("id",), not overlapping).select(["id", "value"])

    return expected


def expect_image_lag(key: str, already: bool) -> Callable[[Any], Any]:
    """The value before each row's in the order of ``key``, with the rows in the order of ``id``."""
    return lambda t: lagged(put_in_order(images(t), (key,), already), "value", "id").sort_by("id")


# --- Workloads ----------------------------------------------------------------

WORKLOADS: list[Workload] = []


def add(
    name: str,
    order: str,
    dataset: str,
    contract: str,
    setup: Callable[[Any, str], Any],
    plan: Callable[[Any], Any],
    expected: Callable[[Any], Any],
    *,
    terminal: str = STREAM,
    ordered: bool = True,
    sums_floats: bool = False,
) -> None:
    ORDER[name] = order
    WORKLOADS.append(
        Workload(
            name=name,
            dataset=dataset,
            contract=f"{contract}/1",
            adapters=(Adapter("query", f"{contract}/1", setup, plan, terminal=terminal),),
            expected={f"{contract}/1": expected},
            ordered=ordered,
            float_rel_tol=SUM_TOLERANCE if sums_floats else None,
        )
    )


for source, read in SOURCES.items():
    taxi = read(TRIP_COLUMNS, *TRIP)

    # One operator between the source and the window at a time, and the terminal alone.
    for step, before in {
        "lag": lambda t: t,
        "select_lag": lambda t: t.select(*TRIP),
        "alias_lag": lambda t: t.rename({"PULocationID": "zone"}),
        "resort_lag": lambda t: t.sort(*TRIP),
    }.items():
        add(
            f"trace_{step}_{source}", DECLARED, "taxi-2023-ordered", "lag-in-trip-order", taxi,
            lambda t, before=before: lag(before(t)), expect_lag(TRIP, True),
        )
    add(
        f"trace_filter_lag_{source}", DECLARED, "taxi-2023-ordered", "lag-of-kept-trips", taxi,
        lambda t: lag(t.filter(lambda r: r.trip_distance > 1.0)), expect_filtered_lag,
    )
    add(
        f"trace_derive_lag_{source}", DECLARED, "taxi-2023-ordered", "lag-of-derived", taxi,
        lambda t: (
            t.derive(scaled=lambda r: r.PULocationID * 2)
            .derive(previous=lambda r: r.scaled.shift(1))
            .select("scaled", "previous")
        ),
        expect_derived_lag,
    )
    add(
        f"trace_terminal_{source}", DECLARED, "taxi-2023-ordered", "trips-in-order", taxi,
        lambda t: t.select("PULocationID", "tpep_pickup_datetime"),
        lambda t: put_in_order(t, TRIP, True).select(["PULocationID", "tpep_pickup_datetime"]),
    )

    # What needs the order, next to what does not.
    add(
        f"trace_runs_{source}", DECLARED, "taxi-2023-ordered", "zone-run-count", taxi, runs,
        expect_runs("PULocationID", TRIP), terminal=SCALAR,
    )
    add(
        f"trace_totals_{source}", UNORDERED, "taxi-2023-ordered", "totals-by-zone", taxi, totals, expect_totals,
        ordered=False, sums_floats=True,
    )
    add(
        f"trace_zone_size_{source}", DECLARED, "taxi-2023-ordered", "trips-with-zone-size", taxi,
        lambda t: (
            t.group_ordered(lambda r: r.PULocationID)
            .derive(lambda g: {"trips": g.count()})
            .select("PULocationID", "trips")
        ),
        expect_zone_sizes,
    )

    # Sixteen times the rows, the same order.
    add(
        f"year_boundaries_{source}", DECLARED, "taxi-2025-ordered", "zone-boundaries", taxi, boundaries,
        expect_boundaries(True),
    )
    add(
        f"year_runs_{source}", DECLARED, "taxi-2025-ordered", "zone-run-count", taxi, runs,
        expect_runs("PULocationID", TRIP), terminal=SCALAR,
    )
    add(
        f"year_totals_{source}", UNORDERED, "taxi-2025-ordered", "totals-by-zone", taxi, totals, expect_totals,
        ordered=False, sums_floats=True,
    )

    # Wide string columns, many short runs, and a filter that costs something for each row.
    github = read(EVENT_COLUMNS, *EVENT)
    add(
        f"events_lag_{source}", DECLARED, "github-ordered", "lag-in-event-order", github,
        lambda t: t.derive(previous=lambda r: r.repo_name.shift(1)).select("id", "previous"),
        lambda t: lagged(put_in_order(t, EVENT, True), "repo_name", "id"),
    )
    add(
        f"events_runs_{source}", DECLARED, "github-ordered", "actor-run-count", github,
        lambda t: t.group_ordered(lambda r: r.actor_id).first().count, expect_runs("actor_id", EVENT), terminal=SCALAR,
    )
    add(
        f"events_match_rows_{source}", DECLARED, "github-ordered", "named-events-in-order", github,
        lambda t: named(t).select("id", "repo_name"), expect_named,
    )
    add(
        f"events_match_count_{source}", UNORDERED, "github-ordered", "named-event-count", github,
        lambda t: named(t).count, lambda t: count(expect_named(t).num_rows), terminal=SCALAR,
    )

# The arms of #668: another layout, an order withheld, a part of it declared, all of the file's keys declared.
for year, query, answer in (
    ("2023", lag, lambda already: expect_lag(TRIP, already)),
    ("2025", boundaries, expect_boundaries),
):
    contract = "lag-in-trip-order" if year == "2023" else "zone-boundaries"
    add(
        f"arm_original_{year}", ESSENTIAL, f"taxi-{year}-original", contract, scan,
        lambda t, query=query: query(t.sort(*TRIP)), answer(False),
    )
    add(
        f"arm_withheld_{year}", WITHHELD, f"taxi-{year}-ordered", contract, scan,
        lambda t, query=query: query(t.sort(*TRIP)), answer(True),
    )
    add(
        f"arm_prefix_{year}", WITHHELD, f"taxi-{year}-ordered", contract, parquet((), "PULocationID"),
        lambda t, query=query: query(t.sort(*TRIP)), answer(True),
    )
    add(
        f"arm_prefix_runs_{year}", DECLARED, f"taxi-{year}-ordered", "zone-run-count", parquet((), "PULocationID"),
        runs, expect_runs("PULocationID", ("PULocationID",)), terminal=SCALAR,
    )
add(
    "arm_manifest_2023", DECLARED, "taxi-2023-ordered", "lag-in-manifest-order", parquet((), *MANIFEST), lag,
    expect_lag(MANIFEST, True),
)

# Rows that tie, in the order of the input: a stable sort keeps it, and a declared order should too.
for name, order, dataset, setup in (
    ("ties_original", ESSENTIAL, "taxi-2023-original", scan),
    ("ties_withheld", WITHHELD, "taxi-2023-ordered", scan),
):
    add(
        name, order, dataset, "trips-by-zone-stable", setup,
        lambda t: t.sort("PULocationID").select("PULocationID", "total_amount"),
        lambda t, order=order: (
            put_in_order(t, ("PULocationID",), order != ESSENTIAL).select(["PULocationID", "total_amount"])
        ),
    )
for source, read in SOURCES.items():
    for step, before in {
        "declared": lambda t: t,
        "filter": lambda t: t.filter(lambda r: r.trip_distance > 1.0),
    }.items():
        TIE_SENSITIVE.add(f"ties_{step}_{source}")
        add(
            f"ties_{step}_{source}", DECLARED, "taxi-2023-ordered", f"{step}-trips-stable", read(TRIP_COLUMNS, *TRIP),
            lambda t, before=before: before(t).select("PULocationID", "total_amount"),
            expect_kept if step == "filter" else expect_file_order,
        )
add(
    "opposite_order", ESSENTIAL, "taxi-2023-ordered", "zones-of-newest-trips-first", parquet((), *TRIP),
    lambda t: t.sort("tpep_pickup_datetime", desc=True).select("tpep_pickup_datetime", "PULocationID"),
    lambda t: (
        put_in_order(t, ("tpep_pickup_datetime",), False, desc=("tpep_pickup_datetime",))
        .select(["tpep_pickup_datetime", "PULocationID"])
    ),
)

# The run's batch size and partition count decide whether DataFusion splits the MemTable (#646).
add(
    "batches_lag", DECLARED, "taxi-2023-ordered", "lag-in-trip-order", rebatched, lag, expect_lag(TRIP, True)
)
add(
    "batches_runs", DECLARED, "taxi-2023-ordered", "zone-run-count", rebatched, runs,
    expect_runs("PULocationID", TRIP), terminal=SCALAR,
)
add(
    "batches_totals", UNORDERED, "taxi-2023-ordered", "totals-by-zone", rebatched, totals, expect_totals,
    ordered=False, sums_floats=True,
)

# #531: small batches from the session, and small batches from the input alone.
for name, rows, chunk in (
    *((f"fragments_{n // 1000}k", n, None) for n in (5_000, 10_000, 20_000, 40_000, 100_000)),
    ("chunks_10k", 10_000, 1),
    ("chunks_100k", 100_000, 1),
):
    add(
        name, ESSENTIAL, "github-small-original", f"first-{rows}-events-sorted", events(rows, chunk),
        lambda t: t.sort(*EVENT).select("actor_id", "id"), expect_first_events(rows),
    )
# By one unique key: `sort` adds the position of the row to it, and a window's own order has the key alone.
for rows in (20_000, 40_000):
    add(
        f"fragments_stable_{rows // 1000}k", ESSENTIAL, "github-small-original", f"first-{rows}-ids-sorted",
        events(rows), lambda t: t.sort("id", desc=True).select("id"),
        lambda t, rows=rows: put_in_order(t.slice(0, rows).select(["id"]), ("id",), False, desc=("id",)),
    )
    add(
        f"fragments_window_{rows // 1000}k", ESSENTIAL, "github-small-original", f"first-{rows}-ids-lagged",
        events(rows),
        lambda t: (
            t.derive(previous=lambda r: r.id.shift(1).over(order_by=r.id, descending=True)).select("id", "previous")
        ),
        lambda t, rows=rows: lagged(
            put_in_order(t.slice(0, rows).select(["id"]), ("id",), False, desc=("id",)), "id", "id"
        ),
        ordered=False,
    )

# #641: the aggregation alone, under a sort, and executed before the sort. The filter keeps the result small.
for name, key in (("titles", "page_title"), ("domains", "domain_code")):
    grouped, ranked = views(key), top(key)
    add(
        f"{name}_alone", UNORDERED, "wikimedia-original", f"popular-{name}", scan,
        lambda t, grouped=grouped: grouped(t).filter(lambda r: r.views >= POPULAR), expect_popular(key), ordered=False,
    )
    add(
        f"{name}_top", ESSENTIAL, "wikimedia-original", f"top-{name}", scan,
        lambda t, grouped=grouped, ranked=ranked: ranked(grouped(t)), expect_top(key, key, "views"),
    )
    add(
        f"{name}_collect_top", ESSENTIAL, "wikimedia-original", f"top-{name}", scan,
        lambda t, grouped=grouped, ranked=ranked: ranked(grouped(t).collect()), expect_top(key, key, "views"),
    )
# Ties of an aggregate have no order to keep, so only what they share is compared.
add(
    "titles_tied_top", ESSENTIAL, "wikimedia-original", "top-views", scan,
    lambda t: views("page_title")(t).sort("views", desc=True).head(TOP).select("views"),
    expect_top("page_title", "views"),
)
for name, plan in (
    ("first_last_alone", first_and_last),
    ("first_last_top", lambda t: first_and_last(t).sort("domain_code").head(TOP)),
    ("first_last_collect_top", lambda t: first_and_last(t).collect().sort("domain_code").head(TOP)),
):
    alone = name == "first_last_alone"
    add(
        name, DECLARED if alone else ESSENTIAL, "wikimedia-ordered",
        "first-and-last-title" if alone else "first-and-last-title-of-top",
        lambda package, path: scan(package, path).assume_sorted(*VIEWS, desc=VIEWS_DESC),
        plan, expect_first_and_last(not alone), ordered=not alone,
    )

# #558: orders that follow from a declared one, and orders that only seem to.
for name, order, key, declared, image in (
    ("id_plus_one", DERIVABLE, "id_plus_one", "id", lambda r: r.id + 1),
    ("alias", DERIVABLE, "id", "id", lambda r: r.id),
    ("minute_utc", DERIVABLE, "minute_utc", "utc", minute_of_day("utc")),
    ("minute_local", ESSENTIAL, "minute_local", "local", minute_of_day("local")),
    ("overflow", ESSENTIAL, "wrapped", "near_limit", lambda r: r.near_limit + 2**62),
    ("next_month", ESSENTIAL, "next_month", "month_end", lambda r: r.month_end.dt.add(months=1)),
):
    add(
        f"image_sort_{name}", order, "clocks-1m", f"sorted-by-{name.replace('_', '-')}", parquet((), declared),
        lambda t, image=image: t.derive(image=image).sort("image").select("id", "value"),
        expect_image_sort(key, order == DERIVABLE),
    )
# The same for a window's own order, which goes to DataFusion's optimizer as it is. Its keys are unique.
for name, order, key, declared, image in (
    ("cast", DERIVABLE, "small", "small", lambda r: r.small.cast("int64")),
    ("id_plus_one", DERIVABLE, "id_plus_one", "id", lambda r: r.id + 1),
    ("overflow", ESSENTIAL, "wrapped", "near_limit", lambda r: r.near_limit + 2**62),
    ("next_month", ESSENTIAL, "next_month", "month_end", lambda r: r.month_end.dt.add(months=1)),
):
    add(
        f"image_window_{name}", order, "clocks-1m", f"lag-over-{name.replace('_', '-')}", parquet((), declared),
        shifted_over(image), expect_image_lag(key, order == DERIVABLE),
    )
add(
    "late_inversion", ESSENTIAL, "clocks-1m", "sorted-by-late", scan,
    lambda t: t.sort("late").select("id", "value"), expect_image_sort("late", False),
)

# The catalog has no layout of several files.
add(
    "files_disjoint_lag", DECLARED, "clocks-1m", "lag-in-id-order",
    lambda package, path: files(False)(package, path).assume_sorted("id"),
    lambda t: t.derive(previous=lambda r: r.value.shift(1)).select("id", "previous"), expect_image_lag("id", True),
)
for name, order, overlapping in (("disjoint", WITHHELD, False), ("overlapping", ESSENTIAL, True)):
    add(
        f"files_{name}_sort", order, "clocks-1m", "sorted-by-id", files(overlapping),
        lambda t: t.sort("id").select("id", "value"), expect_files_sort(overlapping),
    )


SUITE = Suite(
    id="ordering",
    version=2,
    datasets=(
        catalog("taxi-2023-original", *TAXI_2023, "large", "original"),
        catalog("taxi-2023-ordered", *TAXI_2023, "large", "ordered"),
        catalog("taxi-2025-original", *TAXI_2025, "large", "original"),
        catalog("taxi-2025-ordered", *TAXI_2025, "large", "ordered"),
        catalog("github-small-original", *GITHUB, "small", "original"),
        catalog("github-ordered", *GITHUB, "large", "ordered"),
        catalog("wikimedia-original", *WIKIMEDIA, "large", "original"),
        catalog("wikimedia-ordered", *WIKIMEDIA, "large", "ordered"),
        Dataset(
            id="clocks-1m",
            generator_version=1,
            seed=669,
            rows=1_000_000,
            schema=(
                ("id", "int64"),
                ("small", "int32"),
                ("near_limit", "int64"),
                ("month_end", "timestamp[us]"),
                ("utc", "timestamp[us]"),
                ("local", "timestamp[us, tz=America/New_York]"),
                ("late", "int64"),
                ("value", "int64"),
            ),
            row_group_rows=50_000,
            compression="snappy",
            writer="pyarrow 26.0.1",
            sha256="b6e26502a1a6d5554cb389420fe8e6b408c8de0525805a1f478ac9c9deb4e0f1",
            content_sha256="9b200b75dd5e18c959ae6b77948da4b096d9ddc521096ddc0eb6e7fa7338ad0b",
            generate=clocks,
        ),
    ),
    workloads=tuple(WORKLOADS),
)
