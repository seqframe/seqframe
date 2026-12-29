"""The comparison's inputs: make the synthetic series, and describe and check a file.

    python data.py series PATH ROWS
    python data.py describe PATH KEY...

``describe`` prints JSON. Both run in the comparison's own environment.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

SEED = 331
ROWS_PER_KEY = 2_000
ROW_GROUP = 1_000_000


def series(path: Path, rows: int) -> None:
    """``rows`` rows sorted by ``(key, ts)``: seeded random steps in time, small random integers as values.

    The values are integers below 1000, so that every rolling sum is exact in
    a float64 and all engines must return the same mean, bit for bit.
    """
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq

    random = np.random.default_rng(SEED)
    key = np.arange(rows, dtype=np.int64) // ROWS_PER_KEY
    ts = 1_700_000_000 + np.cumsum(random.integers(1, 60, rows, dtype=np.int64))
    v = random.integers(0, 1000, rows, dtype=np.int64)
    partial = path.with_name(path.name + ".tmp")
    pq.write_table(pa.table({"key": key, "ts": ts, "v": v}), partial, row_group_size=ROW_GROUP)
    partial.replace(path)


def verifier() -> Any:
    """``benchmarks/verify_parquet_order.py``, the checker #336 repaired."""
    path = Path(__file__).resolve().parents[1] / "verify_parquet_order.py"
    spec = importlib.util.spec_from_file_location("verify_parquet_order", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def describe(path: Path, keys: list[str]) -> dict[str, Any]:
    """The file's identity, its layout, and whether its rows lie in the order of ``keys``."""
    import pyarrow.parquet as pq

    footer = pq.ParquetFile(path).metadata
    groups = [footer.row_group(i).num_rows for i in range(footer.num_row_groups)]
    check = verifier()
    report = check.check_order(str(path), [check.SortKey(key) for key in keys], workers=4)
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": digest,
        "rows": footer.num_rows,
        "columns": footer.num_columns,
        "row_groups": len(groups),
        "row_group_rows": {"min": min(groups, default=0), "max": max(groups, default=0)},
        "compression": sorted({footer.row_group(0).column(c).compression for c in range(footer.num_columns)}) if groups else [],
        "created_by": footer.created_by,
        "sorted_by": keys,
        "order_checked": report.passed,
        "order_breaks": report.violations,
        "order_unchecked": [*report.missing_keys, *report.read_errors, *report.seam_errors],
    }


def main(argv: list[str]) -> int:
    command, path, *rest = argv
    if command == "series":
        series(Path(path), int(rest[0]))
    else:
        print(json.dumps(describe(Path(path), rest)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
