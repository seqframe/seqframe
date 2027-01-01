"""What the consumers of ordered boundaries cost before there is a shared kernel for them (BENCH-05, #602, for #557).

A **run** is a stretch of neighbouring rows with one key, a **group** is all rows with it. ``A, B, A`` has three
runs and two groups, so every workload names which of the two it asks for (``KIND``), and only an input whose keys
are contiguous gives both the same count. ``FACTS`` freezes what is true of each input. The independent answer
checks it against the data, and checks itself against ``FROZEN``, before it judges a build.

``events`` and ``trips`` are public data in two layouts of the same rows. ``ordered`` has one run per key.
``original`` is the order of the source, where nearly every row starts a run. It declares no order a scan
could carry, so both layouts are also read from memory with their row number as the declared order. They are then
one stream (``collect()``), which needs no sort: docs/BENCHMARK_ORDERING.md has what the sort under a split
``MemTable`` costs (#646). The made-up inputs come from ``boundary_inputs.py`` (#597), and keep its batches, empty
ones too. Measure them at one partition, or the merge above a split source hands on other batches.

Select with ``--workload``; docs/BENCHMARK_BOUNDARIES.md has the runs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from crossver.api import SCALAR, STREAM, Adapter, CatalogDataset, Dataset, Suite, Workload, table_class

# What a workload asks for. Two kinds are different questions, also where their answers are equal.
RUN_COUNT = "count of runs"
RUN_ROWS = "first row of each run"
STABLE_DISTINCT = "stable distinct"
GROUP_COUNT = "global group count"
PARTITION_KEYS = "partition keys"
FULL_PARTITION = "full partition"
PATTERN = "pattern within runs"
PIPELINE = "pipeline over runs"

KIND: dict[str, str] = {}


class Facts(NamedTuple):
    """Of an input's keys. A NULL is a key like any other, and equal to itself."""

    rows: int
    runs: int
    groups: int
    longest: int
    """Rows of the longest run."""

    @property
    def contiguous(self) -> bool:
        """Whether every group is one run, so that a count of runs answers for the groups."""
        return self.runs == self.groups


FACTS: dict[str, Facts] = {
    "events-ordered": Facts(1_093_939, 192_107, 192_107, 132_721),
    "events-original": Facts(1_093_939, 1_042_794, 192_107, 33),
    "trips-ordered": Facts(3_066_766, 257, 257, 160_030),
    "trips-original": Facts(3_066_766, 2_860_674, 257, 18),
    "year-ordered": Facts(48_722_602, 262, 262, 2_125_560),
    "uniform-1m": Facts(1_000_000, 10_000, 1_000, 100),
    "alternating-1m": Facts(1_000_000, 1_000_000, 1_000, 1),
    "skewed-1m": Facts(1_000_000, 61_002, 1_000, 226_029),
    "nullable-1m": Facts(1_000_000, 10_000, 995, 100),
    "fragmented-1m": Facts(1_000_000, 10_000, 1_000, 100),
    "offsets-1m": Facts(1_000_000, 10_000, 995, 100),
    "utf8-1m": Facts(1_000_000, 10_000, 1_000, 100),
    "dictionary-1m": Facts(1_000_000, 61_002, 1_000, 226_029),
    "composite-1m": Facts(1_000_000, 10_000, 1_000, 100),
    "aba": Facts(3, 3, 2, 1),
    "empty": Facts(0, 0, 0, 0),
    "spanning": Facts(12, 1, 1, 12),
}

# ``content.digest`` of each answer that ``FACTS`` does not already hold, by dataset and contract.
FROZEN: dict[str, str] = {
    "events-ordered first-row-of-each-run/1": "2dabe34e5ec6ac0f91ed2ccbb62c9462a0ffcabfa5312b905eefcaa2bd0db217",
    "events-ordered first-row-of-each-key/1": "2dabe34e5ec6ac0f91ed2ccbb62c9462a0ffcabfa5312b905eefcaa2bd0db217",
    "events-ordered pattern-count-within-runs/1": "034d5591b87c57e86045eb878ccf28102b9f6d3a6c6a373151c36c9b78abe6e6",
    "events-ordered longest-runs-of-kept-rows/1": "037c640ad16bb8b4076e98e19a68a4bbe1a046098cd1023223f2b8bb7ec5110a",
    "events-original first-row-of-each-run/1": "7d1d0703c96818fb9988ea99269cd6e6213f8b179aff4567eb0def783ed590c6",
    "events-original first-row-of-each-key/1": "71fb5834f63084d74419b3f187a7349005cf271c2e6f73e95df825d4b19577cc",
    "events-original pattern-count-within-runs/1": "54b895061604763db0ed47e634da6bc1027bca4fc83fb9e25d95d22a7478d2ac",
    "events-original longest-runs-of-kept-rows/1": "1ae8a2ec1786ae2916bd58b90a0d244aa5551c2cf52e38f8cb165ead541c7608",
    "trips-ordered first-row-of-each-run/1": "7252dfa10bbe34ee15cab2d517b94c229c4d113a84d5cf2dfbaa1788ec3451c8",
    "trips-ordered first-row-of-each-key/1": "7252dfa10bbe34ee15cab2d517b94c229c4d113a84d5cf2dfbaa1788ec3451c8",
    "trips-ordered pattern-count-within-runs/1": "c28227b53083aa22506f06ffb6076fbedbd527406757299fbd30ad0beaa91dd1",
    "trips-ordered longest-runs-of-kept-rows/1": "b19a43abd40facd6ca276fe778ce211cdbf918b372c6099f3607456579113629",
    "trips-ordered rows-of-every-partition/2": "d0922703ed56482986eb1e333039726393469418f9b5f05655e6e299b495c878",
    "trips-original first-row-of-each-run/1": "691854700e213381cbd0d6d192f68227ed1299c7db14d3b51b36dc05296824e6",
    "trips-original first-row-of-each-key/1": "3056c64df0ec2d22f8ddc2861adbceca3b42ba8cf82a00de8996858b82b8642a",
    "trips-original pattern-count-within-runs/1": "ed5a0eaf3078254ac633d735b771bd43c97121d4d0f97a8f5aec246557f3e3cf",
    "trips-original longest-runs-of-kept-rows/1": "9797bcd2b63c52933323a8e0a79a4212da1830aa86c6923959c0dcf9dab935e0",
    "trips-original rows-of-every-partition/2": "d0922703ed56482986eb1e333039726393469418f9b5f05655e6e299b495c878",
    "year-ordered pattern-count-within-runs/1": "9e6bd3b1af167b05134426e3c6aaa53fcf8464cb446a72c4c58c3f60a299fac7",
    "year-ordered longest-runs-of-kept-rows/1": "be50e6e62c2352e883e37509b3afc9c37e3cde81e05fc4fc9ea3fff555b66725",
    "uniform-1m first-row-of-each-run/1": "2775218d50d18bafd8e8ab4a3f4a02f47b31d54bc94b89459425b62d257aeeff",
    "uniform-1m first-row-of-each-key/1": "68ad1c6bd1e975a31d281f7d0dfc4470bc93bdf7054461716ac993f306cb3def",
    "uniform-1m pattern-count-within-runs/1": "9bc57e87301c4cb01c1519d2c45c38de80fef0b6937d4634de98d7fab6129e71",
    "alternating-1m first-row-of-each-run/1": "8efbec630add1a31de2198bbec5484191cdd1961f5a994c55618184aed86a7c5",
    "alternating-1m first-row-of-each-key/1": "0f64d32cd49ffa02ef9b5658de4e3c403e2f29caf91fa1966d213125ecb44002",
    "alternating-1m pattern-count-within-runs/1": "6f6daba6c724b6888cd3a9b80bae22c991ed04a327518bcc0bcd20ade7f2d942",
    "skewed-1m first-row-of-each-run/1": "5d41c0399b870741fad53b44eff9bd2ddb87f496a9e924dcc21d5d225b72e936",
    "skewed-1m first-row-of-each-key/1": "0ca186442f9fd56bbdb74ed92c1cf25b4624a4f33f6be150e0868fd6eeeafe1e",
    "skewed-1m pattern-count-within-runs/1": "0d02a5197f41c4ab812cea4dd1ad541f6a4246061e43fa1f2fbdbda6d3578566",
    "nullable-1m run-count-null-starts/1": "84bac84c6fb9a59dfeb72c2a51e1a117f88a7c7fa4bdd8c058f0ea458ca585fe",
    "nullable-1m first-row-of-each-run/1": "1adc196670f021fba1db291c40087919d7dd2fe9a72a5cc94e103a2eab0f91ed",
    "nullable-1m first-row-of-each-key/1": "de1f78ba3a954618a4256173a3a809a024eea344b4ed19119700d15eaf724f32",
    "nullable-1m pattern-count-within-runs/1": "9bc57e87301c4cb01c1519d2c45c38de80fef0b6937d4634de98d7fab6129e71",
    "fragmented-1m first-row-of-each-run/1": "61b1693c2306a33b9dacd796995fc9a36dbee0c214b1c8384252bd27d0d9efcb",
    "fragmented-1m first-row-of-each-key/1": "e61c19b3c7b288fe653f634d3b0e8cafaa77143b59fd98d2cf921f1e3eef86b5",
    "fragmented-1m pattern-count-within-runs/1": "9bc57e87301c4cb01c1519d2c45c38de80fef0b6937d4634de98d7fab6129e71",
    "offsets-1m run-count-null-starts/1": "84bac84c6fb9a59dfeb72c2a51e1a117f88a7c7fa4bdd8c058f0ea458ca585fe",
    "offsets-1m first-row-of-each-run/1": "1adc196670f021fba1db291c40087919d7dd2fe9a72a5cc94e103a2eab0f91ed",
    "offsets-1m first-row-of-each-key/1": "de1f78ba3a954618a4256173a3a809a024eea344b4ed19119700d15eaf724f32",
    "offsets-1m pattern-count-within-runs/1": "9bc57e87301c4cb01c1519d2c45c38de80fef0b6937d4634de98d7fab6129e71",
    "utf8-1m first-row-of-each-key/1": "540da38db41c59418f3dd9cbcc8a1da9f3d1a9fa3b44127bc4eea3218d90c1d7",
    "utf8-1m pattern-count-within-runs/1": "9bc57e87301c4cb01c1519d2c45c38de80fef0b6937d4634de98d7fab6129e71",
    "dictionary-1m first-row-of-each-key/1": "16fa60d42e16e18efb927b3a7d50105b950917f8d3424767e24df53fa8f2a71e",
    "dictionary-1m pattern-count-within-runs/1": "0d02a5197f41c4ab812cea4dd1ad541f6a4246061e43fa1f2fbdbda6d3578566",
    "composite-1m first-row-of-each-key/1": "d2504ad2c2f22d0a4be68d4f42b3fac11e99df7a3586b47c8ff12ca44ba9e23c",
    "aba first-row-of-each-run/1": "1d674489b70d132df8370dc5e5c7d28b02035a7de91d5cade64611fb63cdfb5d",
    "aba first-row-of-each-key/1": "522f23ca86faeec1d3852fdb99c772ca3c19e5934d7076dc41f9c3766f0e5fd0",
    "aba pattern-count-within-runs/1": "6f6daba6c724b6888cd3a9b80bae22c991ed04a327518bcc0bcd20ade7f2d942",
    "aba rows-of-every-partition/2": "3445a48e9efc67a23ce139e62019308111c93371fc0bff2255a0b51b3532e781",
    "empty first-row-of-each-run/1": "ebc590404ca03a2afdf92e8cd9dc0720ce81c9bea194dcc5b27d19846a80b1c3",
    "empty first-row-of-each-key/1": "ebc590404ca03a2afdf92e8cd9dc0720ce81c9bea194dcc5b27d19846a80b1c3",
    "empty pattern-count-within-runs/1": "6f6daba6c724b6888cd3a9b80bae22c991ed04a327518bcc0bcd20ade7f2d942",
    "empty rows-of-every-partition/2": "44c7b1a51bd1d1c81d14ec6e6adec5504183c2c0811104353f2dd3a7a5c58357",
    "spanning first-row-of-each-run/1": "af59fd9aaeccacd0768477d18d25c665e52fc27fcd753cd8a7bd631c7f0f3835",
    "spanning first-row-of-each-key/1": "af59fd9aaeccacd0768477d18d25c665e52fc27fcd753cd8a7bd631c7f0f3835",
    "spanning pattern-count-within-runs/1": "8dd1665594c05e0ee533ae5ba27178ef39b8d7605a3c79b83613f7b6685bcc54",
    "spanning rows-of-every-partition/2": "f136fab91877981e4affee47c6783802767b786f3f882838538455fbd0aa3c3f",
}

KEY = {"events": ("actor_id",), "trips": ("PULocationID",), "year": ("PULocationID",)}
# The declared order of the ordered files. Rows that tie on all of it are alike in what the workloads return (#585).
ORDER = {
    "events": ("actor_id", "created_at", "id"),
    "trips": ("PULocationID", "tpep_pickup_datetime", "tpep_dropoff_datetime"),
    "year": ("PULocationID", "tpep_pickup_datetime", "tpep_dropoff_datetime"),
}
# What else a workload reads.
VALUE = {"events": "event_type", "trips": "trip_distance", "year": "trip_distance"}
TOP = 100


# --- Data ---------------------------------------------------------------------


def catalog(dataset_id: str, dataset: str, manifest_digest: str, variant: str) -> CatalogDataset:
    return CatalogDataset(
        id=dataset_id,
        repository="https://github.com/seqframe/benchmark-datasets.git",
        commit="25fb468bf3ab29dc8d591b4b6da779b7bf3bc969",
        snapshot="v0.2.0",
        dataset=dataset,
        profile="large",
        variant=variant,
        manifest_digest=manifest_digest,
    )


GITHUB = ("gh_archive_2024_01", "e645c7bf4fbd5c8778e734b6f84cf79ebad884da9e013a63a84eedddaf76256d")
TAXI_2023 = ("nyc_tlc_yellow_2023", "6bf9ddecb8e78605654f4ea20a65027bb5c67e95a634e153f50913d876678a09")
TAXI_2025 = ("nyc_tlc_yellow_2025", "232a0d3035dac88ff783ec3e428feced7d24c492be36218910b6f7af81eba9bc")


def with_batches(table: Any, sizes: Any) -> Any:
    """``table`` with the number of the batch each row is in. A number left out is an empty batch."""
    import numpy as np
    import pyarrow as pa

    return table.append_column("batch", pa.array(np.repeat(np.arange(len(sizes), dtype=np.int32), sizes)))


def synthetic(shape: str, key: str = "int64") -> Callable[[Dataset], Any]:
    def generate(dataset: Dataset) -> Any:
        import pyarrow as pa
        from boundary_inputs import build

        data = build(shape, dataset.rows, key, dataset.seed)
        return with_batches(pa.Table.from_batches(data.batches, data.schema), [b.num_rows for b in data.batches])

    return generate


def offsets(dataset: Dataset) -> Any:
    """The nullable input in batches that begin anywhere in a byte of the validity bitmap."""
    import numpy as np
    import pyarrow as pa
    from boundary_inputs import build

    data = build("nullable", dataset.rows, "int64", dataset.seed)
    ends = np.minimum(np.arange(3, dataset.rows + 8191, 8191), dataset.rows)
    return with_batches(pa.Table.from_batches(data.batches, data.schema), np.diff(ends, prepend=0))


def composite(dataset: Dataset) -> Any:
    """The uniform input with its key in two columns. Either of them can stay the same where a run ends."""
    import pyarrow as pa
    from boundary_inputs import build

    data = build("uniform", dataset.rows, "int64", dataset.seed)
    table = pa.Table.from_batches(data.batches, data.schema)
    k = table["k"].to_numpy()
    halves = pa.table({"a": pa.array(k // 32), "b": pa.array(k % 32), "v": table["v"]})
    return with_batches(halves, [b.num_rows for b in data.batches])


def rows_of(*batches: list[int]) -> Callable[[Dataset], Any]:
    """A few rows by hand: the keys of each batch."""

    def generate(dataset: Dataset) -> Any:
        import pyarrow as pa

        keys = [k for batch in batches for k in batch]
        table = pa.table({"k": pa.array(keys, pa.int64()), "v": pa.array(range(len(keys)), pa.int64())})
        return with_batches(table, [len(batch) for batch in batches])

    return generate


# --- Sources ------------------------------------------------------------------


def parquet(data: str) -> Callable[[Any, str], Any]:
    return lambda package, path: table_class(package).read_parquet(path).assume_sorted(*ORDER[data])


def stream(data: str) -> Callable[[Any, str], Any]:
    """The rows in the order of the file, as one stream."""
    columns = list(dict.fromkeys((*ORDER[data], VALUE[data])))

    def setup(package: Any, path: str) -> Any:
        import numpy as np
        import pyarrow as pa
        import pyarrow.parquet as pq

        table = pq.read_table(path, columns=columns)
        table = table.append_column("row", pa.array(np.arange(len(table), dtype=np.int64)))
        return table_class(package).from_arrow(table).assume_sorted("row").collect()

    return setup


def batches(package: Any, path: str) -> Any:
    """The rows in memory in the batches of the file's ``batch``, each a slice of one buffer."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pq.read_table(path).combine_chunks()
    sizes = np.bincount(table["batch"].to_numpy())
    table = table.drop_columns(["batch"])
    (whole,) = table.to_batches() or [pa.RecordBatch.from_pylist([], table.schema)]
    starts = np.cumsum(sizes) - sizes
    parts = [whole.slice(int(at), int(size)) for at, size in zip(starts, sizes, strict=True)]
    return table_class(package).from_arrow(pa.Table.from_batches(parts, table.schema)).assume_sorted("v")


# --- Queries ------------------------------------------------------------------

Plan = Callable[[Any], Any]


def differs(key: tuple[str, ...]) -> Callable[[Any], Any]:
    """The boundary as users write it with ``shift``. A comparison with a NULL is NULL, which starts a group."""

    def predicate(r: Any) -> Any:
        found, *others = [getattr(r, name) != getattr(r, name).shift(1) for name in key]
        for other in others:
            found = found | other
        return found

    return predicate


def grouped(t: Any, key: tuple[str, ...]) -> Any:
    """Runs of ``key``. One expression is compared with NULL equal to itself; several columns need the predicate."""
    return t.group_ordered((lambda r: getattr(r, key[0])) if len(key) == 1 else differs(key))


def count_runs(key: tuple[str, ...]) -> Plan:
    return lambda t: grouped(t, key).first().count


def count_by_predicate(key: tuple[str, ...]) -> Plan:
    return lambda t: t.group_ordered(differs(key)).first().count


def first_rows(key: tuple[str, ...], columns: tuple[str, ...]) -> Plan:
    return lambda t: grouped(t, key).first().select(*columns)


def distinct(key: tuple[str, ...], columns: tuple[str, ...]) -> Plan:
    return lambda t: t.distinct(*key).select(*columns)


def count_groups(key: tuple[str, ...]) -> Plan:
    if len(key) == 1:
        return lambda t: t.agg(by=lambda r: getattr(r, key[0]), rows=lambda g: g.count()).count
    return lambda t: t.select(*key).distinct().count  # `agg` groups by one expression.


def count_keys(key: tuple[str, ...]) -> Plan:
    return lambda t: lambda: len(t.partition(*key).keys())


def partitions(key: tuple[str, ...], columns: tuple[str, ...]) -> Plan:
    """Every row of every partition, next to the key the build returned it under. The one key column is among ``columns``.

    Each partition is a query of its own, and all of them run while this one is built. The harness drains one stream, so
    the rows are handed to it as a table in memory. That copies none of them, and adds ``partition``, one value per row.
    """

    def under(found: Any, part: Any) -> Any:
        import pyarrow as pa

        rows = part.select(*columns).to_arrow()
        return rows.append_column("partition", pa.repeat(pa.scalar(found, rows.schema.field(key[0]).type), len(rows)))

    def plan(t: Any) -> Any:
        import pyarrow as pa

        # Without partitions there should be no rows either. If there are, they are under no key, which is a wrong answer.
        parts = [under(found, part) for found, part in t.partition(*key).items()] or [under(None, t)]
        return type(t).from_arrow(pa.concat_tables(parts))

    return plan


# Two neighbouring rows of one run.
STEPS: dict[str, tuple[Callable[[Any], Any], Callable[[Any], Any]]] = {
    "event_type": (lambda r: r.event_type == "CreateEvent", lambda r: r.event_type == "PushEvent"),
    "trip_distance": (lambda r: r.trip_distance > 10.0, lambda r: r.trip_distance <= 1.0),
    "v": (lambda r: r.v % 3 == 0, lambda r: r.v % 3 == 1),
}


def count_pattern(key: tuple[str, ...], value: str) -> Plan:
    return lambda t: lambda: t.search_pattern_count(*STEPS[value], partition_by=key[0])


KEEP: dict[str, Callable[[Any], Any]] = {
    "event_type": lambda r: r.event_type == "PushEvent",
    "trip_distance": lambda r: r.trip_distance > 1.0,
}


def longest_runs(key: tuple[str, ...], value: str) -> Plan:
    """Filter, group what is left, reduce each run to a row, and rank the runs. Ties agree in all that is returned."""
    return lambda t: (
        t.filter(KEEP[value])
        .group_ordered(lambda r: getattr(r, key[0]))
        .agg(lambda g: {"key": getattr(g.first(), key[0]), "rows": g.count()})
        .sort("rows", "key", desc=[True, False])
        .head(TOP)
    )


# --- Independent answers ------------------------------------------------------


def codes(t: Any, key: tuple[str, ...]) -> Any:
    """One integer per row, equal where the keys are. NULL has a code of its own."""
    import numpy as np
    import pyarrow.compute as pc

    found = np.zeros(len(t), dtype=np.int64)
    for name in key:
        column = t[name].combine_chunks()
        if hasattr(column, "dictionary_decode"):
            column = column.dictionary_decode()
        encoded = pc.call_function("dictionary_encode", [column], pc.DictionaryEncodeOptions("encode"))
        found = found * max(len(encoded.dictionary), 1) + encoded.indices.to_numpy()
    return found


def run_starts(code: Any) -> Any:
    import numpy as np

    return np.flatnonzero(np.concatenate([np.ones(min(len(code), 1), dtype=bool), code[1:] != code[:-1]]))


def facts(t: Any, key: tuple[str, ...]) -> Facts:
    import numpy as np

    code = codes(t, key)
    starts = run_starts(code)
    lengths = np.diff(starts, append=len(code))
    return Facts(len(code), len(starts), len(np.unique(code)), int(lengths.max(initial=0)))


def count(n: Any) -> Any:
    import pyarrow as pa

    return pa.table({"count": pa.array([int(n)], pa.int64())})


def expect_runs(t: Any, key: tuple[str, ...]) -> Any:
    return count(len(run_starts(codes(t, key))))


def expect_predicate(t: Any, key: tuple[str, ...]) -> Any:
    """Every row whose key, or whose predecessor's, is NULL starts a group."""
    import numpy as np

    code = codes(t, key)
    null = np.zeros(len(t), dtype=bool)
    for name in key:
        null |= t[name].combine_chunks().is_null().to_numpy(zero_copy_only=False)
    starts = (code[1:] != code[:-1]) | null[1:] | null[:-1]
    return count(np.count_nonzero(starts) + min(len(t), 1))


def expect_first_rows(t: Any, key: tuple[str, ...], columns: tuple[str, ...]) -> Any:
    return t.select(list(columns)).take(run_starts(codes(t, key)))


def expect_distinct(t: Any, key: tuple[str, ...], columns: tuple[str, ...]) -> Any:
    import numpy as np

    _, first = np.unique(codes(t, key), return_index=True)
    return t.select(list(columns)).take(np.sort(first))


def expect_groups(t: Any, key: tuple[str, ...]) -> Any:
    import numpy as np

    return count(len(np.unique(codes(t, key))))


def expect_partitions(t: Any, key: tuple[str, ...], columns: tuple[str, ...]) -> Any:
    """Each row once, under its own key in the input. The order of partitions is not promised."""
    return t.select(list(columns)).append_column("partition", t[key[0]])


def expect_pattern(t: Any, key: tuple[str, ...], value: str) -> Any:
    import numpy as np

    values = t[value].combine_chunks()
    if value == "event_type":
        names = np.asarray(values.to_pylist())
        first, second = names == "CreateEvent", names == "PushEvent"
    elif value == "trip_distance":
        first, second = values.to_numpy() > 10.0, values.to_numpy() <= 1.0
    else:
        first, second = values.to_numpy() % 3 == 0, values.to_numpy() % 3 == 1
    code = codes(t, key)
    return count(np.count_nonzero(first[:-1] & second[1:] & (code[1:] == code[:-1])))


def expect_longest_runs(t: Any, key: tuple[str, ...], value: str) -> Any:
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc

    how, other = ("equal", "PushEvent") if value == "event_type" else ("greater", 1.0)
    keys = t.filter(pc.call_function(how, [t[value], other]))[key[0]].to_numpy()
    starts = run_starts(keys)
    lengths = np.diff(starts, append=len(keys))
    top = np.lexsort((keys[starts], -lengths))[:TOP]
    return pa.table({"key": pa.array(keys[starts][top], t.schema.field(key[0]).type), "rows": pa.array(lengths[top])})


def frozen(dataset: str, contract: str, key: tuple[str, ...], answer: Callable[..., Any], *args: Any) -> Callable[[Any], Any]:
    """``answer``, refused unless the input has the keys ``FACTS`` says and the answer is the frozen one."""

    def expected(t: Any) -> Any:
        from crossver import content

        if (found := facts(t, key)) != FACTS[dataset]:
            raise ValueError(f"{dataset} has {found}, not {FACTS[dataset]}")
        result = answer(t, key, *args)
        name = f"{dataset} {contract}"
        if name in COUNTED:
            right = result["count"][0].as_py() == getattr(FACTS[dataset], COUNTED[name])
        else:
            right = content.digest(result, ordered=contract not in UNORDERED) == FROZEN.get(name)
        if not right:
            digest = content.digest(result, ordered=contract not in UNORDERED)
            raise ValueError(f"the answer to {name} has the digest {digest}, not the frozen one")
        return result

    return expected


# --- Workloads ----------------------------------------------------------------

WORKLOADS: list[Workload] = []
# The contracts whose answer is a field of ``FACTS``, and those that promise no order of rows.
COUNTED: dict[str, str] = {}
UNORDERED = {"first-row-of-each-key/1", "rows-of-every-partition/2"}
# The contracts that have changed. Version 1 of this one did not say which partition a row was returned in.
VERSIONS = {"rows-of-every-partition": 2}


def add(
    name: str,
    kind: str,
    dataset: str,
    contract: str,
    key: tuple[str, ...],
    setup: Callable[[Any, str], Any],
    plan: Plan,
    answer: Callable[..., Any],
    *args: Any,
) -> None:
    contract = f"{contract}/{VERSIONS.get(contract, 1)}"
    counts = {"run-count/1": "runs", "group-count/1": "groups"}
    if contract in counts:
        COUNTED[f"{dataset} {contract}"] = counts[contract]
    KIND[name] = kind
    rows = (RUN_ROWS, STABLE_DISTINCT, FULL_PARTITION, PIPELINE)
    WORKLOADS.append(
        Workload(
            name=name,
            dataset=dataset,
            contract=contract,
            adapters=(Adapter("query", contract, setup, plan, terminal=STREAM if kind in rows else SCALAR),),
            expected={contract: frozen(dataset, contract, key, answer, *args)},
            ordered=contract not in UNORDERED,
        )
    )


def add_consumers(
    where: str,
    dataset: str,
    setup: Callable[[Any, str], Any],
    key: tuple[str, ...],
    columns: tuple[str, ...],
    value: str,
    only: tuple[str, ...],
    nulls: bool = False,
) -> None:
    """The consumers ``only`` of one input. ``columns`` tell its rows apart."""
    by_predicate = ("run-count-null-starts", expect_predicate) if nulls else ("run-count", expect_runs)
    consumers: dict[str, tuple[Any, ...]] = {
        "runs": (RUN_COUNT, "run-count", count_runs(key), expect_runs),
        "predicate": (RUN_COUNT, by_predicate[0], count_by_predicate(key), by_predicate[1]),
        "first": (RUN_ROWS, "first-row-of-each-run", first_rows(key, columns), expect_first_rows, columns),
        "distinct": (STABLE_DISTINCT, "first-row-of-each-key", distinct(key, columns), expect_distinct, columns),
        "groups": (GROUP_COUNT, "group-count", count_groups(key), expect_groups),
        "keys": (PARTITION_KEYS, "group-count", count_keys(key), expect_groups),
        "partitions": (FULL_PARTITION, "rows-of-every-partition", partitions(key, columns), expect_partitions, columns),
        "pattern": (PATTERN, "pattern-count-within-runs", count_pattern(key, value), expect_pattern, value),
        "pipeline": (PIPELINE, "longest-runs-of-kept-rows", longest_runs(key, value), expect_longest_runs, value),
    }
    for name in only:
        kind, contract, plan, answer, *args = consumers[name]
        add(f"{name}_{where}", kind, dataset, contract, key, setup, plan, answer, *args)


REAL = ("runs", "predicate", "first", "distinct", "groups", "keys", "pattern", "pipeline")
for data in ("events", "trips"):
    # Every partition is a query of its own, and `events` has 192,107 of them.
    consumers = REAL if data == "events" else (*REAL, "partitions")
    columns = ("actor_id", "id") if data == "events" else ORDER["trips"]
    for where, layout, source in (
        (f"{data}_parquet", "ordered", parquet(data)),
        (f"{data}_ordered", "ordered", stream(data)),
        (f"{data}_original", "original", stream(data)),
    ):
        add_consumers(where, f"{data}-{layout}", source, KEY[data], columns, VALUE[data], consumers)
add_consumers(
    "year_parquet", "year-ordered", parquet("year"), KEY["year"], ORDER["year"], VALUE["year"],
    ("runs", "predicate", "groups", "pattern", "pipeline"),
)

MADE = ("runs", "predicate", "first", "distinct", "groups", "keys", "pattern")
for made in ("uniform", "alternating", "skewed", "nullable", "fragmented", "offsets"):
    add_consumers(made, f"{made}-1m", batches, ("k",), ("k", "v"), "v", MADE, nulls=made in ("nullable", "offsets"))
# The position alone tells rows apart. The harness saves results as Arrow files, which hold one dictionary for a column.
for made, columns in (("utf8", ("k", "v")), ("dictionary", ("v",))):
    add_consumers(made, f"{made}-1m", batches, ("k",), columns, "v", ("runs", "distinct", "groups", "pattern"))
# `search_pattern_count` takes one partition column.
add_consumers("composite", "composite-1m", batches, ("a", "b"), ("a", "b", "v"), "v", ("runs", "distinct", "groups", "keys"))
for made in ("aba", "empty", "spanning"):
    add_consumers(made, made, batches, ("k",), ("k", "v"), "v", (*MADE, "partitions"))


# --- Suite --------------------------------------------------------------------


def generated(
    dataset_id: str, generate: Callable[[Dataset], Any], rows: int, sha256: str, content_sha256: str, key: str = "int64"
) -> Dataset:
    keys = (("a", key), ("b", key)) if dataset_id == "composite-1m" else (("k", key),)
    return Dataset(
        id=dataset_id,
        generator_version=1,
        seed=597,
        rows=rows,
        schema=(*keys, ("v", "int64"), ("batch", "int32")),
        row_group_rows=100_000,
        compression="snappy",
        writer="pyarrow 26.0.1",
        sha256=sha256,
        content_sha256=content_sha256,
        generate=generate,
    )


MILLION = 1_000_000
SUITE = Suite(
    id="boundaries",
    version=2,
    datasets=(
        catalog("events-ordered", *GITHUB, "ordered"),
        catalog("events-original", *GITHUB, "original"),
        catalog("trips-ordered", *TAXI_2023, "ordered"),
        catalog("trips-original", *TAXI_2023, "original"),
        catalog("year-ordered", *TAXI_2025, "ordered"),
        generated(
            "uniform-1m", synthetic("uniform"), MILLION,
            "7aa45c5dd6b9aa3061b2720c67daa6f43a2f24a00c295c5e27b50a4198cb43aa",
            "f5b149b6f06daa209281cd0680c1fb0d79535c2d7a48b85a9bf45b9b30d1d839",
        ),
        generated(
            "alternating-1m", synthetic("alternating"), MILLION,
            "4289d8c518e959504511440e40416e4a954b51d20afd25c6931940f82ac67e36",
            "e48484a82fd52cbc30d399387c63fd33a2f94735e45d4476600386ac8703a632",
        ),
        generated(
            "skewed-1m", synthetic("skewed"), MILLION,
            "7d79b206959f07d98b60a8904b82f0800145cfc801e3b934b741e3d86628109c",
            "fa2558e8c707b03693f516ed341e029525eed57278f2eec6e097d2bd8bb49e7b",
        ),
        generated(
            "nullable-1m", synthetic("nullable"), MILLION,
            "24834e8f8eb0ed41e6d060b667ffa61302f3b9ab797d39161c938da60045b622",
            "77922338b181c7b480ffe2f4a207e4880ea962e7c17de94fe9b3895607cdfe35",
        ),
        generated(
            "fragmented-1m", synthetic("fragmented"), MILLION,
            "dc6869df351a1a83942f1069700e6a1230b1edcc6ca65a6b7d10a4a0c799f21e",
            "bb77aeecabf44a8472c1a58552ffd1620bccc399c236034c677094c9b1022769",
        ),
        generated(
            "offsets-1m", offsets, MILLION,
            "1420bf3ae64fb97c3967244ead66e3e3f67066a52d72e444de46dc985467f41b",
            "e0cf45e81be8f56d14840900e6c63b802f0b92dc7a82a041335cdb35e4c12c37",
        ),
        generated(
            "utf8-1m", synthetic("uniform", "utf8"), MILLION,
            "98051b3fe95bd29e30d78837cd857a07d24ad09090795c0a452195b19d05afd6",
            "dcdbddc46fdc85c769b7d7fe4fabbff057e997e873939281c41f6d43b6b49e81",
            "string",
        ),
        generated(
            "dictionary-1m", synthetic("skewed", "dictionary"), MILLION,
            "59a06ec635f9eb001f2302de7dc6f44f26eb17f68d86e8121d207dbe1a7b2892",
            "515f31788a500cb027efc1fa99da1b5de2a08979fdfd1094005a5a59b179a0c4",
            "dictionary<values=string, indices=int32, ordered=0>",
        ),
        generated(
            "composite-1m", composite, MILLION,
            "9f6677277a9a8e01ec1595014e67f09d99ba38e4a2fcc006070ad38b4224658a",
            "64610683e845fd1312d0ac3ea097ea7406f965cffb68be8996f8d7125d2fb223",
        ),
        generated(
            "aba", rows_of([1], [2], [1]), 3,
            "7f4ff826055361761503b8e6c50aa0ae3f58578d386b6f68aa7a73f84d447a46",
            "3b2897530f98d4c9bff6d781ce6ddc9aab0a9c13d50f235b907ad302632760ad",
        ),
        generated(
            "empty", rows_of(), 0,
            "d3598751d7c8acae63430e247ef940fdc008c5c3345f2600aaa5cdaa8b924784",
            "c5aa6108b1c8742698e393a6040371d3d360806e498e0a3405eed158ad0acfa3",
        ),
        # One key over three batches with rows, and an empty one between them.
        generated(
            "spanning", rows_of([7] * 5, [7] * 3, [], [7] * 4), 12,
            "b8738c5818b89d84dc0d45b9d4fc9caaf69d5fac3c2f6d006dfec1d08b9d21bd",
            "578bd57e8ad19fc7985ae33b326184016004042aa6a0ae6dea34ee41c9815c76",
        ),
    ),
    workloads=tuple(WORKLOADS),
)
