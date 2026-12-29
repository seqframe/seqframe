"""The group count against the materialized reference for literal thresholds (issue #145 PR-4).

Only a sorted Parquet file and an integral threshold reach the count kernel;
every other count here is the boundary plan's (#578).
"""

import math
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from seqframe import SeqFrame


@pytest.fixture
def steps():
    return SeqFrame.from_arrow(pa.table({"x": pa.array([1, 1, 3, 3, 4, 10, 10], pa.int64())})).sort("x")


def _reference(t, pred):
    return len(t.group_ordered(pred).first().to_pandas())


@pytest.mark.parametrize(
    "threshold, expected",
    # x = [1, 1, 3, 3, 4, 10, 10]: diffs are [null, 0, 2, 0, 1, 6, 0]; row 0 is always a boundary.
    [(-0.5, 7), (1.5, 3), (2.0, 2), (2, 2)],
)
def test_first_count_matches_reference_for_float_thresholds(steps, threshold, expected):
    pred = lambda r: (r.x - r.x.shift(1)) > threshold  # noqa: E731
    assert _reference(steps, pred) == expected
    assert steps.group_ordered(pred).first().count() == expected


@pytest.mark.parametrize("threshold", [math.nan, math.inf, -math.inf])
def test_nan_and_infinite_thresholds_are_refused(steps, threshold):
    """An integer diff has no value for NaN or an infinity (decision D-j on
    #225): the predicate is a plan-time error on both paths, not a count."""
    pred = lambda r: (r.x - r.x.shift(1)) > threshold  # noqa: E731
    with pytest.raises(ValueError, match="has no value for"):
        _reference(steps, pred)
    with pytest.raises(ValueError, match="has no value for"):
        steps.group_ordered(pred).first().count()


@pytest.mark.parametrize("threshold, expected", [(-0.5, 7), (1.5, 3), (2.0, 2)])
def test_parquet_count_does_not_truncate_a_threshold(steps, tmp_path, threshold, expected):
    """On sorted Parquet the count kernel compares integers. It takes an
    integral float threshold and must leave the others to the plan."""
    path = str(tmp_path / "steps.parquet")
    pq.write_table(steps.to_arrow(), path, row_group_size=2)
    t = SeqFrame.read_parquet(path).assume_sorted("x")
    pred = lambda r: (r.x - r.x.shift(1)) > threshold  # noqa: E731
    assert t.group_ordered(pred).first().count() == _reference(t, pred) == expected


@pytest.mark.parametrize(
    "threshold, expected", [(Decimal("1"), 3), (Decimal("1.00"), 3), (Decimal("1.5"), 3), (Decimal("0.5"), 4)]
)
def test_decimal_thresholds_take_the_datafusion_path(steps, threshold, expected):
    """The kernel has no decimal arithmetic, so a Decimal threshold, an
    integral one included, is counted by the plan."""
    pred = lambda r: (r.x - r.x.shift(1)) > threshold  # noqa: E731
    assert steps.group_ordered(pred).first().count() == _reference(steps, pred) == expected


@pytest.mark.parametrize("divisor", [Decimal("2"), Decimal("2.0")])
def test_decimal_arithmetic_count_matches_reference(divisor):
    """`x / Decimal("2")` keeps the fraction: divided as integers the
    quotients would be [1, 1, 2, 2], 2 groups instead of 4."""
    t = SeqFrame.from_arrow(pa.table({"k": range(4), "x": [2, 3, 4, 5]})).sort("k")
    pred = lambda r: (r.x / divisor) > (r.x.shift(1) / divisor)  # noqa: E731
    assert t.derive(v=pred).to_arrow().column("v").to_pylist() == [None, True, True, True]
    assert t.group_ordered(pred).first().count() == _reference(t, pred) == 4


def test_string_threshold_is_coerced_as_the_reference_does(steps):
    """A string literal is a string (#145, P5), which DataFusion coerces."""
    pred = lambda r: (r.x - r.x.shift(1)) > "1"  # noqa: E731
    assert steps.group_ordered(pred).first().count() == _reference(steps, pred) == 3


# Beyond 2**53 a float threshold is still the integer its bits encode (decision
# D-j on #225), so the Int64 diff is compared with it exactly on every path: the
# diff 2**53 + 1 exceeds 2.0**53, and -(2**53 + 1) falls below -(2.0**53).
@pytest.mark.parametrize(
    "xs, threshold, expected",
    [([0, 2**53 + 1], 2.0**53, 2), ([0, 10**18 + 1], 1e18, 2), ([2**53 + 1, 0], -(2.0**53), 1)],
)
def test_first_count_matches_reference_beyond_float_precision(xs, threshold, expected):
    t = SeqFrame.from_arrow(pa.table({"i": pa.array(range(len(xs)), pa.int64()), "x": pa.array(xs, pa.int64())})).sort("i")
    pred = lambda r: (r.x - r.x.shift(1)) > threshold  # noqa: E731
    assert _reference(t, pred) == expected
    assert t.group_ordered(pred).first().count() == expected


@pytest.mark.parametrize("x, threshold", [(2**53 - 1, 2.0**53 - 2), (2**53 + 1, 2.0**53)])
def test_parquet_scan_matches_reference_around_float_precision(tmp_path, x, threshold):
    path = str(tmp_path / "big.parquet")
    pq.write_table(pa.table({"x": pa.array([0, x], pa.int64())}), path)
    t = SeqFrame.read_parquet(path).assume_sorted("x")
    pred = lambda r: (r.x - r.x.shift(1)) > threshold  # noqa: E731
    assert t.group_ordered(pred).first().count() == _reference(t, pred) == 2
