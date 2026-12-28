"""Displaying a table never executes it (contract §3.2, the repr cells of S3, #643).

Each lazy table here reads a Parquet file that is deleted before it is
displayed, so a display that executed would raise or show an error.
"""

import pytest

from seqframe import SeqFrame


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "t.parquet"
    SeqFrame.from_dict({"g": [1, 1, 2], "v": [1.5, None, 3.0]}).write_parquet(str(path))
    return path


def test_repr_lists_columns_types_and_order(source):
    t = SeqFrame.read_parquet(str(source)).sort("g", "v", desc=[True, False], nulls_last=[True, False])
    source.unlink()
    with pytest.raises(Exception):
        t.count()
    expected = (
        "SeqFrame (2 columns)\n"
        "  'g': int64\n"
        "  'v': float64\n"
        "sorted by: 'g' desc, 'v' nulls first"
    )
    assert repr(t) == expected
    assert str(t) == expected


def test_repr_without_a_declared_order():
    t = SeqFrame.from_dict({"a": [1]})
    assert repr(t) == "SeqFrame (1 column)\n  'a': int64\nno declared sort order"


def test_repr_quotes_column_names():
    t = SeqFrame.from_dict({"价格 ": [1], "a\nb": [2]})
    assert repr(t).splitlines()[1:3] == ["  '价格 ': int64", "  'a\\nb': int64"]


def test_repr_lists_every_column_of_a_wide_table():
    t = SeqFrame.from_dict({f"c{i}": [i] for i in range(200)})
    assert all(f"  'c{i}': int64" in repr(t).splitlines() for i in range(200))


def test_repr_of_a_table_never_loaded():
    assert repr(SeqFrame()) == "SeqFrame(empty, no schema)"


@pytest.mark.parametrize("hook", ["_repr_html_", "_repr_mimebundle_", "_repr_pretty_", "_ipython_display_"])
def test_no_display_hook(hook):
    assert not hasattr(SeqFrame.from_dict({"a": [1]}), hook)


@pytest.mark.parametrize("edge", ["first", "last"])
def test_group_edge_rows_display_without_executing(source, edge):
    grouped = SeqFrame.read_parquet(str(source)).sort("g").group_ordered(lambda r: r.g)
    rows = getattr(grouped, edge)()
    source.unlink()
    assert not hasattr(rows, "_repr_html_")
    assert repr(rows).startswith("SeqFrame (2 columns)\n  'g': int64\n")
    assert repr(rows).endswith("\nsorted by: 'g'")
