"""group_ordered(...).first().count() against the materialized groups (issue #157, #578).

On sorted Parquet the count kernel splits the row groups into chunks, counts
them in parallel and stitches the chunks at their first rows. These tests put
row-group seams everywhere, with NULLs on both sides of some, and compare the
count with the materialized first rows, `len(group_ordered(pred).first().to_pandas())`.
Every other input is counted by a plan that computes only where groups start;
the tests at the end are about that plan.
"""

from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from seqframe import SeqFrame

# A NULL on either side of a comparison starts a group. Parquet reads a NULL
# slot back as 0, so `None, 0` in `u` checks that the kernel looks at the
# previous row's NULL bit and not just its value.
U = [1, 1, 1, None, 0, 0, 0, 0, None, None, 3, 3, 3, 4]
T = [0, 1, 2, 3, 4, None, 6, 20, 21, 22, 23, 24, None, 30]

PREDICATES = {
    "changes": lambda r: r.u != r.u.shift(1),
    "gap": lambda r: (r.t - r.t.shift(1)) > 4,
    "changes_or_gap": lambda r: (r.u != r.u.shift(1)) | ((r.t - r.t.shift(1)) > 4),
    "changes_and_gap": lambda r: (r.u != r.u.shift(1)) & ((r.t - r.t.shift(1)) > 4),
    "nested": lambda r: ((r.u != r.u.shift(1)) & ((r.t - r.t.shift(1)) > 4)) | (r.t != r.t.shift(1)),
    # `== None` / `!= None` build is_null() / is_not_null() (#154).
    "prev_null": lambda r: r.u.shift(1) == None,  # noqa: E711
    "prev_not_null": lambda r: (r.u.shift(1) != None) & (r.t != None),  # noqa: E711
}


def _events() -> pa.Table:
    return pa.table(
        {
            "i": pa.array(range(len(U)), pa.int64()),
            "u": pa.array(U, pa.int64()),
            # Int64: DataFusion computes Int32 differences in 32 bits, which
            # the kernel does not, so Int32 arithmetic is not counted there.
            "t": pa.array(T, pa.int64()),
        }
    )


def _reference(t: SeqFrame, pred) -> int:
    return len(t.group_ordered(pred).first().to_pandas())


def _count(t: SeqFrame, pred) -> int:
    return t._inner.group_ordered_count(t._capture_expr(pred))


@pytest.fixture(params=[1, 2, 3, 5, 1000], ids=lambda n: f"rows_per_group={n}")
def sorted_parquet(request, tmp_path) -> SeqFrame:
    path = str(tmp_path / "events.parquet")
    pq.write_table(_events(), path, row_group_size=request.param)
    return SeqFrame.read_parquet(path).assume_sorted("i")


@pytest.mark.parametrize("name", PREDICATES)
def test_parquet_count_matches_reference(sorted_parquet, name):
    pred = PREDICATES[name]
    assert _count(sorted_parquet, pred) == _reference(sorted_parquet, pred)


@pytest.mark.parametrize("name", PREDICATES)
def test_in_memory_count_matches_reference(name):
    t = SeqFrame.from_arrow(_events()).sort("i")
    pred = PREDICATES[name]
    assert _count(t, pred) == _reference(t, pred)


def test_parquet_count_falls_back_for_unfused_predicate(sorted_parquet):
    # Swapped operands have no fused form, so the plan counts them.
    pred = lambda r: r.u.shift(1) != r.u  # noqa: E731
    assert _count(sorted_parquet, pred) == _reference(sorted_parquet, pred)


# #189's repro: `x` holds a NULL, and except for "changes" these predicates
# have no fused form.
NULL_X = [1, 2, None, 10, 11, 30, 31, 32]
NULL_Y = [1, 1, 1, 2, 2, 2, 3, 3]

DIRECTORY_PREDICATES = {
    "changes": lambda r: r.x != r.x.shift(1),
    "swapped_gap": lambda r: (r.x.shift(1) - r.x) > -5,
    "swapped_gap_and_same_y": lambda r: ((r.x.shift(1) - r.x) < -5) & (r.y == r.y.shift(1)),
    "not_changes": lambda r: ~(r.x != r.x.shift(1)),
}


@pytest.mark.parametrize("name", DIRECTORY_PREDICATES)
def test_parquet_directory_count_matches_reference(tmp_path, name):
    # The direct Parquet reader opens a single file, so a directory is
    # counted by the plan (#287).
    events = pa.table(
        {
            "i": pa.array(range(len(NULL_X)), pa.int64()),
            "x": pa.array(NULL_X, pa.int64()),
            "y": pa.array(NULL_Y, pa.int64()),
        }
    )
    for part, start in enumerate(range(0, len(NULL_X), 3)):
        pq.write_table(events.slice(start, 3), tmp_path / f"part-{part}.parquet")
    t = SeqFrame.read_parquet(str(tmp_path)).assume_sorted("i")
    pred = DIRECTORY_PREDICATES[name]
    assert t.group_ordered(pred).first().count() == _reference(t, pred)


# `%` and `//` in a boundary predicate (#147). `x` holds a NULL, and each predicate is
# paired with its group count in SQL three-valued logic, where a NULL result
# starts a group.
MOD_FLOORDIV_PREDICATES = {
    "mod_gap": (lambda r: (r.x % 10 - r.x.shift(1) % 10) > 0, 7),
    "mod_swapped_gap": (lambda r: (r.x.shift(1) % 10 - r.x % 10) > -5, 8),
    "mod_gap_and_same_y": (lambda r: ((r.x.shift(1) % 10 - r.x % 10) < -5) & (r.y == r.y.shift(1)), 2),
    "mod_not_changes": (lambda r: ~((r.x % 10) != (r.x.shift(1) % 10)), 3),
    "floordiv_gap": (lambda r: (r.x // 10 - r.x.shift(1) // 10) > 0, 4),
    "floordiv_gap_and_same_y": (lambda r: ((r.x.shift(1) // 10 - r.x // 10) < -1) & (r.y == r.y.shift(1)), 3),
    "floordiv_not_changes": (lambda r: ~((r.x // 10) != (r.x.shift(1) // 10)), 7),
}


@pytest.mark.parametrize("name", MOD_FLOORDIV_PREDICATES)
@pytest.mark.parametrize("source", ["memory", "parquet"])
def test_mod_and_floordiv_count_matches_reference(tmp_path, source, name):
    events = pa.table(
        {
            "i": pa.array(range(len(NULL_X)), pa.int64()),
            "x": pa.array(NULL_X, pa.int64()),
            "y": pa.array(NULL_Y, pa.int64()),
        }
    )
    if source == "memory":
        t = SeqFrame.from_arrow(events).sort("i")
    else:
        path = str(tmp_path / "events.parquet")
        pq.write_table(events, path, row_group_size=3)
        t = SeqFrame.read_parquet(path).assume_sorted("i")
    pred, expected = MOD_FLOORDIV_PREDICATES[name]
    assert t.group_ordered(pred).first().count() == expected
    assert _reference(t, pred) == expected


# Integer arithmetic DataFusion computes in fewer than 64 bits, or UInt64
# values the kernel would read as negative: the kernel must not take these on
# sorted Parquet, so that the count is the reference's (wrapping included).
NARROW_ARITHMETIC = {
    "uint32_decreasing": (pa.uint32(), [5, 3, 10], lambda r: (r.v - r.v.shift(1)) > 4),
    "int32_overflow": (pa.int32(), [2**31 - 1, -(2**31), 0], lambda r: (r.v - r.v.shift(1)) > 4),
    "uint64_above_i64_max": (pa.uint64(), [2**63, 2**63 + 1, 5, 5, 2**64 - 1, 1], lambda r: r.v > r.v.shift(1)),
}


@pytest.mark.parametrize("name", NARROW_ARITHMETIC)
@pytest.mark.parametrize("source", ["memory", "parquet"])
def test_kernel_declines_what_it_would_compute_differently(tmp_path, source, name):
    dtype, values, pred = NARROW_ARITHMETIC[name]
    events = pa.table({"i": pa.array(range(len(values)), pa.int64()), "v": pa.array(values, dtype)})
    if source == "memory":
        t = SeqFrame.from_arrow(events).sort("i")
    else:
        path = str(tmp_path / "events.parquet")
        pq.write_table(events, path, row_group_size=2)
        t = SeqFrame.read_parquet(path).assume_sorted("i")
    assert t.group_ordered(pred).first().count() == _reference(t, pred)


# shift() keyword arguments the kernel does not implement: it reads the
# previous row of the whole table (no partitions) and never sees the
# default, which the reference checks against the column (D-c on #225).
# It must not take them, so count() is the reference's count or error.
SHIFT_KWARGS = {
    "partition_by_name": lambda r: r.x != r.x.shift(1, partition_by="g"),
    "partition_by_column": lambda r: r.x != r.x.shift(1, partition_by=r.g),
    "default_exact": lambda r: r.x != r.x.shift(1, default=7),
    "default_decimal": lambda r: r.x != r.x.shift(1, default=Decimal("1.5")),
    "default_float": lambda r: r.x != r.x.shift(1, default=1.5),
    "default_string": lambda r: r.x != r.x.shift(1, default="a"),
}


def _count_outcome(compute):
    try:
        return ("ok", compute())
    except Exception as error:  # the reference refusing a predicate is an outcome too
        return ("error", type(error).__name__)


@pytest.mark.parametrize("name", SHIFT_KWARGS)
@pytest.mark.parametrize("source", ["memory", "parquet"])
def test_kernel_declines_shift_keyword_arguments(tmp_path, source, name):
    events = pa.table({
        "i": pa.array(range(4), pa.int64()),
        "g": ["a", "b", "a", "b"],
        "x": pa.array([1, 1, 2, 2], pa.int64()),
    })
    if source == "memory":
        t = SeqFrame.from_arrow(events).sort("i")
    else:
        path = str(tmp_path / "events.parquet")
        pq.write_table(events, path, row_group_size=2)
        t = SeqFrame.read_parquet(path).assume_sorted("i")
    pred = SHIFT_KWARGS[name]
    reference = _count_outcome(lambda: _reference(t, pred))
    assert _count_outcome(lambda: t.group_ordered(pred).first().count()) == reference


# UInt64 values at or above 2^63, which the counting kernel reads as
# negative Int64 (#189). Read correctly, the first column is 5 mod 16
# throughout (one group), 2**64 - 3 is 1 mod 3 (every row starts a group),
# and a constant column has one `//` bucket (one group).
UINT64_PREDICATES = {
    "mod_changes": ([5, 2**63 + 5, 21, 2**64 - 11], lambda r: (r.u % 16) != (r.u.shift(1) % 16), 1),
    "mod_or_changes": ([2**64 - 3] * 3, lambda r: (r.u % 3 == 1) | (r.u != r.u.shift(1)), 3),
    "floordiv_changes": ([2**64 - 2] * 3, lambda r: (r.u // 4) != (r.u.shift(1) // 4), 1),
    "floordiv_column_changes": ([2**64 - 2] * 3, lambda r: (r.u // r.u) != (r.u.shift(1) // r.u.shift(1)), 1),
}


@pytest.mark.parametrize("name", UINT64_PREDICATES)
def test_mod_and_floordiv_count_on_uint64_above_i64_max(name):
    values, pred, expected = UINT64_PREDICATES[name]
    t = SeqFrame.from_arrow(
        pa.table({"i": pa.array(range(len(values)), pa.int64()), "u": pa.array(values, pa.uint64())})
    ).sort("i")
    assert t.group_ordered(pred).first().count() == expected
    assert _reference(t, pred) == expected


# ---- the plan that counts everything the Parquet kernel does not (#578) ----


def test_first_row_starts_a_group_when_its_predicate_is_false(engine_layout):
    """The first row starts a group whatever the predicate says of it. Most
    boundary predicates are NULL there, which starts one as well; these are
    FALSE."""
    t = SeqFrame.from_arrow(pa.table({"i": list(range(6)), "x": [1, 1, 2, 2, 3, 3]})).sort("i")
    for pred, expected in [
        (lambda r: r.x.shift(1).is_not_null() & (r.x != r.x.shift(1)), 3),
        (lambda r: r.x.shift(1) != None, 6),  # noqa: E711
        (lambda r: r.x.shift(1, default=1) != r.x, 3),
        (lambda r: r.x.shift(1).is_not_null() & (r.x > 9), 1),
    ]:
        assert t.group_ordered(pred).first().count() == _reference(t, pred) == expected


def test_a_key_without_a_window_counts_its_runs(engine_layout):
    """A plain key, where NULL equals NULL, is counted by the same plan."""
    t = SeqFrame.from_arrow(pa.table({"i": list(range(7)), "x": [1, 1, None, None, 2, 1, 1]})).sort("i")
    for key, expected in [(lambda r: r.x, 4), (lambda r: r.x % 2, 4)]:
        assert t.group_ordered(key).first().count() == _reference(t, key) == expected


def test_tied_sort_keys_keep_their_order_in_the_count(engine_layout):
    """The declared key ties over long runs, and the predicate reads another
    column, so a count that let tied rows move would find other groups."""
    n = 2000
    events = pa.table({"day": [i // 1000 for i in range(n)], "x": [i // 7 for i in range(n)]})
    pred = lambda r: r.x.shift(1) != r.x  # noqa: E731
    t = SeqFrame.from_arrow(events).sort("day")
    assert t.group_ordered(pred).first().count() == (n - 1) // 7 + 1


def test_count_of_a_descending_order_with_nulls_first(engine_layout):
    events = pa.table({"i": [3, None, 1, 2, None, 0], "x": [2, 1, 3, 2, 1, 3]})
    t = SeqFrame.from_arrow(events).sort("i", desc=True, nulls_last=False)
    pred = lambda r: r.x.shift(1) != r.x  # noqa: E731
    assert t.group_ordered(pred).first().count() == _reference(t, pred) == 3


def test_count_of_an_unloaded_or_missing_column_raises_as_the_materialized_rows_do():
    t = SeqFrame.from_arrow(_events()).sort("i")
    pred = lambda r: r.missing.shift(1) != r.u  # noqa: E731
    with pytest.raises(Exception) as reference:
        _reference(t, pred)
    with pytest.raises(type(reference.value)):
        t.group_ordered(pred).first().count()


def test_the_count_evaluates_only_the_rows_a_head_keeps(engine_layout):
    """The predicate divides by zero on the third row only, so a count that
    read past ``head(2)`` would raise."""
    t = SeqFrame.from_arrow(pa.table({"i": [0, 1, 2], "x": [1, 1, 0]})).sort("i")
    pred = lambda r: r.x.shift(1) > r.x / r.x  # noqa: E731
    for n, expected in [(0, 0), (1, 1), (2, 1)]:
        assert t.head(n).group_ordered(pred).first().count() == _reference(t.head(n), pred) == expected
    with pytest.raises(ValueError, match="Divide by zero"):
        t.head(3).group_ordered(pred).first().count()
