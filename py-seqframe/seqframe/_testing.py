"""Test-only engine configuration (#274) and execution capture (#671). Not public API.

The engine's parallelism (DataFusion ``target_partitions``, by default the
CPU count) and batch size are process-wide settings read when a table's
session is created, at its reader or constructor call (``read_parquet``,
``read_csv``, ``from_arrow``, ...). A table keeps the layout in effect at
that call through every later transform and execution, so pin the layout
before building the tables a check compares. Under a pin, the parallel
Parquet count runs at the layout ``current_engine_config()`` reports, a
value left at the default included; with nothing pinned it keeps its own
read size.

Tests use the ``engine_config`` and ``engine_layout`` fixtures of
``py-seqframe/tests/conftest.py``; benchmarks and subprocesses use
``pinned_engine`` directly. ``current_engine_config`` only reads the layout;
its name differs from the pinning ``engine_config`` fixture so that a test
taking the fixture can still call it.

``capture_execution`` says what a query really ran. ``_explain_pipeline()``
plans a table without executing it, so it has no metrics and cannot say that
a direct Parquet reader answered instead of a plan.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from . import seqframe_core


def current_engine_config() -> dict[str, int]:
    """The layout a table built now would get, and the defaults.

    Keys: ``target_partitions``, ``batch_size``,
    ``default_target_partitions`` (the CPU count the engine sees) and
    ``default_batch_size``.
    """
    return dict(seqframe_core._engine_config())


@contextmanager
def pinned_engine(
    *, target_partitions: int | None = None, batch_size: int | None = None
) -> Iterator[dict[str, int]]:
    """Pin the engine layout for tables built inside the block.

    ``None`` means the engine default. The values in effect before the block
    come back on exit, also when the block raises, so blocks nest. Yields
    the resulting ``current_engine_config()``. Raises ``ValueError`` for a
    value below 1.
    """
    previous = seqframe_core._set_layout_overrides(target_partitions, batch_size)
    try:
        yield current_engine_config()
    finally:
        seqframe_core._set_layout_overrides(*previous)


@contextmanager
def capture_execution() -> Iterator[dict[str, Any]]:
    """Capture what this thread executes inside the block (#671).

    The yielded dict is empty until the block ends, and then holds:

    - ``engine``: DataFusion's version.
    - ``executions``: each physical plan that was executed, with the ``site``
      that executed it, the session's ``target_partitions``, ``batch_size``
      and changed ``options``, its text as it was before it ran, and its
      ``nodes`` with their structure and, per partition, their metrics.
      A ``sort`` plans and executes its input on its own, as ``sort_input``.
    - ``routes``: for each terminal that has a direct Parquet reader, whether
      that ``ran``, ``declined`` after it was chosen, was ``not_eligible`` or
      ``failed``.

    A node whose ``metrics`` are ``None`` reports none, and a metric that is
    absent was never registered. Neither is a zero. The metrics are read when
    the block ends, so read a stream to its end inside it.

    Blocks do not nest: one inside another raises ``RuntimeError``. The keys
    are private and can change with DataFusion.
    """
    captured: dict[str, Any] = {}
    seqframe_core._begin_execution_capture()
    try:
        yield captured
    finally:
        captured.update(seqframe_core._end_execution_capture())
