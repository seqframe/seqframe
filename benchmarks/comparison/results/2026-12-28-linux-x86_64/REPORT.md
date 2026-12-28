# Measurements of SeqFrame 0.3.0, DuckDB, pandas and Polars, 2026-12-28

Four workloads on one Linux x86-64 machine, with the wheel PyPI serves. Every
finished run returned DuckDB's answer. The raw samples are in [`run.json`](run.json); the
[harness README](../../README.md) says how each number is taken.

**Not for publication.** Nobody outside the project has reviewed the engines' formulations, which #331 requires before a comparative claim is published. The tables are measurements for that review. Do not quote them as a comparison of the engines.

## Status

The review of the formulations has not taken place; it needs the maintainers to find a
reviewer. Until it is written down in `REVIEW.md` here, this report draws no conclusion
between engines. [What the review needs](../../README.md#publishing-a-run) is in the harness README.

## How far to trust a difference

Of the 21 cells that finished, 16 gave medians within 2 % of each other in their
three processes and pandas' `groupby` within 6 %. The others:

- SeqFrame's session kernel gave 0.43, 0.50 and 0.52 s, and Polars' in-memory lag and
  rolling mean 0.45, 0.45 and 0.53 s.
- SeqFrame's lazy control (†) was disturbed in all three attempts of its first process.
  The two undisturbed processes gave 21.2 and 22.5 s.
- pandas' first funnel process read 4.7 GB from the disks and took up to 36 s a run. The
  other two gave 7.6 and 7.5 s.

Runs differ by more than processes do. An earlier run on the same day gave medians up to 1.33
times these for DuckDB, Polars and pandas cells, whose queries and settings were the same. The
machine is a container that shares its host, which may explain it; the runs do not say.

That earlier run is superseded: its harness did not apply SeqFrame's partition pin. It is in the
history of this file, at `74e3054`.

<!-- tables of run.json: begin (report.py --into writes them) -->

### Sessionization

How many sessions are there, when a gap of more than 30 minutes starts a new one? 99,997,497 rows.

| Engine | Formulation | Median (s) | Min–max (s) | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|
| SeqFrame | kernel | 0.499 | 0.422–0.531 | 3.03 | 0.47 | 0.45 |
| SeqFrame | general | 10.669 | 10.498–10.798 | 11.80 | 7.80 | 7.79 |
| DuckDB | partitioned | 3.437 | 3.374–3.499 | 22.56 | 2.10 | 2.09 |
| DuckDB | file-order | 1.714 | 1.685–1.738 | 2.84 | 0.29 | 0.27 |
| Polars | in-memory | 1.446 | 1.192–1.509 | 4.33 | 3.32 | 3.36 |
| Polars | streaming | 0.527 | 0.495–0.536 | 4.00 | 0.70 | 0.71 |
| pandas | numpy | 0.964 | 0.929–1.006 | 4.62 | 5.27 | 5.28 |

### Three-step funnel

How often does a user open three given kinds of page in consecutive events? 99,997,497 rows.

| Engine | Formulation | Median (s) | Min–max (s) | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|
| SeqFrame | kernel | 8.379 | 8.315–8.470 | 63.22 | 10.22 | 10.50 |
| DuckDB | partitioned | 7.773 | 7.706–10.314 | 55.37 | 3.43 | 3.42 |
| DuckDB | file-order | 9.153 | 9.009–9.333 | 11.61 | 1.17 | 1.64 |
| Polars | in-memory | 4.925 | 4.872–4.988 | 19.43 | 12.14 | 12.22 |
| Polars | streaming | 3.046 | 3.027–3.071 | 23.38 | 6.35 | 6.55 |
| pandas | numpy | 7.679 | 7.281–35.887 | 27.61 | 14.40 | 14.48 |

### Per-key lag and rolling mean

Each row's previous value and its mean over 16 rows, per key, as a table in memory. 20,000,000 rows.

| Engine | Formulation | Median (s) | Min–max (s) | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|
| SeqFrame | windows | 1.812 | 1.767–1.847 | 11.63 | 1.85 | 1.83 |
| DuckDB | partitioned | 0.959 | 0.943–0.989 | 6.47 | 1.29 | 1.29 |
| Polars | in-memory | 0.502 | 0.376–0.610 | 1.62 | 1.68 | 1.74 |
| Polars | streaming | 0.325 | 0.316–0.369 | 2.39 | 1.90 | 2.01 |
| pandas | groupby | 1.428 | 1.347–1.489 | 1.89 | 2.73 | 2.69 |

### Top 10 URLs (control)

Which ten URLs have the most events? No order is involved. 99,997,497 rows.

| Engine | Formulation | Median (s) | Min–max (s) | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|
| SeqFrame | lazy † | 22.451 | 21.069–32.570 | 22.40 | 11.37 | 14.93 |
| SeqFrame | collected | 7.818 | 7.758–7.955 | 55.47 | 8.72 | 8.72 |
| DuckDB | group-by | 6.796 | 6.707–6.841 | 47.76 | 8.56 | 8.54 |
| Polars | in-memory | stopped: over the memory limit | | | | 15.64 |
| Polars | streaming | stopped: over the memory limit | | | | 15.63 |
| pandas | value-counts | stopped: over the memory limit | | | | 15.63 |

† Other processes were busy in every attempt of at least one of its processes.

<!-- tables of run.json: end -->

The rows are in the order of [`cells.py`](../../cells.py), whose functions are the formulations.

## Set-up

| | |
|---|---|
| CPU | Intel Core i7-8700K, 6 cores and 12 threads; the container has 8 of the threads, on all 6 cores. Governor `performance` |
| Memory | 23.4 GiB for the container, of the host's 62.6 GiB; a process was stopped above 15.6 GiB |
| Storage | ZFS on hard disks (WD30EFRX, 3 TB) |
| System | Debian 13, Linux 7.0.14-34-pve, an LXC container |
| Python | 3.13.18 |
| SeqFrame | 0.3.0, the `manylinux_2_28_x86_64` wheel on PyPI, built from `0d6b493` (tag `v0.3.0`) as its provenance on PyPI states |
| Others | DuckDB 2.0.1, Polars 2.2.0, pandas 3.1.2, pyarrow 26.0.1, NumPy 2.5.5 |
| Threads | 8 for every engine; for SeqFrame 8 partitions and 8 rayon workers, batches of 16,384 rows |
| Runs | 3 processes per cell, each with 1 warm-up and 5 timed runs |

| Input | Rows | Row groups | SHA-256 |
|---|--:|--:|---|
| ClickBench `hits`, sorted by `userid`, `eventtime`, `watchid`; 105 columns, Snappy, 17.2 GB | 99,997,497 | 814 | `a738bee9e1db40952fc1d1ce90311a189016eeb7268e88c230ba3d96db273d66` |
| Synthetic series, sorted by `key`, `ts`; 2,000 rows per key, Snappy, 0.1 GB | 20,000,000 | 20 | `f20f221279a5877d03ef97db003a565d58ecf53e829e07991693bd7dc87f4512` |

Both files passed the order check, row-group seams included. The times are
warm: 296 of the 315 timed runs read nothing from the disks. What the others
read is in `run.json` as `read_bytes`: up to 2.5 GB in a run of pandas' first funnel process, and up to
0.6 GB in ten of the 15 runs of DuckDB's `partitioned` funnel, whose median may
be a little high for it.

To repeat it, with the harness at `3f03916`:

```bash
uv run --group bench python benchmarks/prepare_data.py
python benchmarks/comparison/run.py --out OUT
```

The sorted file's digest depends on the DuckDB version that writes it (2.0.1 here).

Since that commit the harness ends a process at its first wrong answer, accepts a data path with
an apostrophe, and stops where it cannot read a process's memory or the machine's CPU time. The queries and the timed region are the same.

## Limitations

**Of SeqFrame's results.** They hold under conditions a user can miss:

- The session kernel needs a table straight from one Parquet file, `assume_sorted`, a predicate
  of the exact shape, and `first().count()`
  ([the conditions](../../../../docs/BENCHMARK.md#fast-paths-behind-rounds-2-and-3)).
  Nothing tells the user which path a query took.
- `assume_sorted` is not checked. On a file that is not sorted, the counts are
  wrong without an error (#264). DuckDB's `partitioned` formulations do not
  depend on the file's order; every other formulation of an ordered workload here does.
- Both kernels read a single file, not a directory, and the funnel kernel
  needs an integer partition column. #217 and #211 record an error for the funnel in
  these cases; on 0.3.0 it counts them through the general path, which this
  report did not time.

**Of the comparison.**

- Nobody outside the project has reviewed the formulations. One of them may not be the best its
  engine offers.
- The session kernel reads batches of 16,384 rows here and 65,536 in a table created without
  the partition pin. Single runs of five trials each showed no slowdown from the pin's size.
- One machine, one data set and one synthetic series. macOS on arm64 was not measured.
- Three cells of the control were stopped at the memory limit, so the table says nothing about
  the speed of Polars and pandas there. With more memory they would finish.
- Only the container's 8 CPUs can be watched for other processes. Work the host
  does on the other 4 threads shares cores with ours and goes unseen.
- The series has short keys and integers below 1000. That makes the means exactly
  comparable, and it makes the file small, so the workload is mostly computation.
- DuckDB returns the table of lags and means in no particular order. The other three return it in
  the file's order, which DuckDB would need a further sort for.
- The timed region is end to end, planning included.
- As-of joins were left out: no launch text mentions them.

## What the run found in SeqFrame

These compare SeqFrame only with itself. Four costs are not inherent in the workloads, for issues
of their own:

- **One step outside the session kernel's shape costs 21 times as much.** Writing
  `r.userid.shift(1) != r.userid` instead of `r.userid != r.userid.shift(1)`
  gave the same count in 10.7 s in place of 0.50, with 7.8 GiB in place of 0.45.
- **The funnel kernel keeps the whole file's columns in memory.** For each row
  group it keeps the last rows, to match across the seam, as a slice, and an
  Arrow slice keeps the buffers it was cut from
  (`read_match_and_extract_boundary` in `src/ops/parallel_scan.rs`, whose comment says that
  the row group is freed). The 10 GiB it held are about the size of `url` and `userid` uncompressed.
- **It also parses the file's footer once per row group**, 814 times for 105 columns. On
  a copy with only four columns and as many row groups the same call took 3.6 s
  in place of 8.4. That was a single process, before this run, and pyarrow wrote the copy, so it is an
  indication of the cost, not a measurement of it.
- **A lazy sort keeps the aggregation below it on one thread.** The lazy control used 22 s
  of CPU in 22 s, the collected one 55 s in 7.8.
