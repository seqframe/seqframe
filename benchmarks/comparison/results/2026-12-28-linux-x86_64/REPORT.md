# SeqFrame 0.3.0 against DuckDB, pandas and Polars, 2026-12-28

Four workloads on one Linux x86-64 machine, with the wheel PyPI serves. Every
finished run returned DuckDB's answer. The raw samples are in [`run.json`](run.json); the
[harness README](../../README.md) says how each number is taken.

## What it shows

- **Counting sessions, in the one shape SeqFrame has a kernel for, SeqFrame is as fast as the
  fastest engine measured.** It took 0.60 s for 100 million rows, the same as
  Polars' streaming engine, against 1.99 s for DuckDB's faster formulation and 4.05 s
  for its usual one. It also held less memory than Polars.
- **One step outside that shape costs 19 times as much.** Writing
  `r.userid.shift(1) != r.userid` instead of `r.userid != r.userid.shift(1)`
  gave the same count in 11.6 s, slower than every other engine, with 7.8 GiB
  in place of 0.45.
- **The funnel kernel is not faster than DuckDB.** SeqFrame, pandas and both DuckDB
  formulations took between 9.2 and 9.7 s, and Polars 3.4 s. SeqFrame held 10 GiB
  for it, DuckDB 1.4 to 3.5.
- **Without a kernel SeqFrame is the slowest.** For a lag and a rolling mean per key it took
  1.97 s: 4.8 times Polars, 1.9 times DuckDB and 1.3 times pandas.
- **On the control, DuckDB leads by less than the run can resolve** when
  SeqFrame's counts are collected before they are sorted. Written lazily, the
  same query took SeqFrame 2.5 times as long.

So this run supports a claim about one query shape, not about ordered queries
in general, and none of a general lead over DuckDB or Polars. The formulations
have not been reviewed by anyone outside the project, which #331 asks for
before a claim is published.

## How far to trust a difference

The same cell gave medians up to 1.4 times apart in its three processes
(DuckDB's `group-by`: 6.85, 8.13 and 9.38 s), although each process was steady in
itself. Read a relative time below about 1.4 as no difference shown, unless the
ranges stay apart, as SeqFrame's and pandas' do for the lag and rolling mean. The
machine is a container that shares its host, which may explain it; the run
does not say.

<!-- tables of run.json: begin (report.py --into writes them) -->

### Sessionization

How many sessions are there, when a gap of more than 30 minutes starts a new one? 99,997,497 rows.

| Engine | Formulation | Median (s) | Min–max (s) | Relative time | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|--:|
| Polars | streaming | 0.600 | 0.527–0.662 | 1.00 | 4.44 | 0.69 | 0.71 |
| SeqFrame | kernel | 0.603 | 0.511–0.660 | 1.00 | 4.00 | 0.47 | 0.45 |
| pandas | numpy | 1.284 | 0.948–1.357 | 2.14 | 5.99 | 5.28 | 5.28 |
| Polars | in-memory | 1.531 | 1.257–1.654 | 2.55 | 4.47 | 3.27 | 3.37 |
| DuckDB | file-order | 1.989 | 1.801–2.251 | 3.31 | 3.45 | 0.28 | 0.27 |
| DuckDB | partitioned | 4.051 | 3.649–4.564 | 6.75 | 26.40 | 2.09 | 2.09 |
| SeqFrame | general | 11.550 | 10.875–12.944 | 19.24 | 12.76 | 7.77 | 7.78 |

### Three-step funnel

How often does a user open three given kinds of page in consecutive events? 99,997,497 rows.

| Engine | Formulation | Median (s) | Min–max (s) | Relative time | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|--:|
| Polars | streaming | 3.379 | 3.028–3.589 | 1.00 | 25.93 | 5.92 | 6.38 |
| Polars | in-memory | 5.447 | 4.878–5.931 | 1.61 | 21.53 | 12.09 | 12.20 |
| SeqFrame | kernel | 9.206 | 8.412–11.330 | 2.72 | 70.90 | 10.13 | 10.25 |
| pandas | numpy | 9.340 | 8.583–23.609 | 2.76 | 38.21 | 14.41 | 14.52 |
| DuckDB | partitioned | 9.407 | 8.875–12.210 | 2.78 | 66.62 | 3.40 | 3.46 |
| DuckDB | file-order | 9.654 | 9.116–10.392 | 2.86 | 12.50 | 1.12 | 1.37 |

### Per-key lag and rolling mean

Each row's previous value and its mean over 16 rows, per key, as a table in memory. 20,000,000 rows.

| Engine | Formulation | Median (s) | Min–max (s) | Relative time | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|--:|
| Polars | streaming | 0.408 | 0.345–0.437 | 1.00 | 2.85 | 1.89 | 1.96 |
| Polars | in-memory | 0.582 | 0.462–0.736 | 1.43 | 1.88 | 1.67 | 1.67 |
| DuckDB | partitioned | 1.047 | 0.954–1.210 | 2.56 | 6.98 | 1.27 | 1.22 |
| pandas | groupby | 1.511 | 1.416–1.703 | 3.70 | 2.03 | 2.73 | 2.69 |
| SeqFrame | windows | 1.967 | 1.784–2.375 | 4.82 | 12.74 | 1.82 | 1.80 |

### Top 10 URLs (control)

Which ten URLs have the most events? No order is involved. 99,997,497 rows.

| Engine | Formulation | Median (s) | Min–max (s) | Relative time | CPU (s) | Peak RSS (GiB) | Peak anonymous (GiB) |
|---|---|--:|--:|--:|--:|--:|--:|
| DuckDB | group-by | 8.131 | 6.778–9.951 | 1.00 | 59.04 | 8.61 | 8.58 |
| SeqFrame | collected | 9.386 | 8.626–9.771 | 1.15 | 66.09 | 8.83 | 8.90 |
| SeqFrame | lazy | 23.684 | 21.149–26.685 | 2.91 | 23.65 | 8.58 | 11.37 |
| Polars | in-memory | stopped: over the memory limit | | | | | 15.65 |
| Polars | streaming | stopped: over the memory limit | | | | | 15.68 |
| pandas | value-counts | stopped: over the memory limit | | | | | 15.61 |

<!-- tables of run.json: end -->

"Relative time" is the median over the fastest median of the table. The
formulations are the functions in [`cells.py`](../../cells.py).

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
| Threads | 8 for every engine |
| Runs | 3 processes per cell, each with 1 warm-up and 5 timed runs |

| Input | Rows | Row groups | SHA-256 |
|---|--:|--:|---|
| ClickBench `hits`, sorted by `userid`, `eventtime`, `watchid`; 105 columns, Snappy, 17.2 GB | 99,997,497 | 814 | `a738bee9e1db40952fc1d1ce90311a189016eeb7268e88c230ba3d96db273d66` |
| Synthetic series, sorted by `key`, `ts`; 2,000 rows per key, Snappy, 0.1 GB | 20,000,000 | 20 | `f20f221279a5877d03ef97db003a565d58ecf53e829e07991693bd7dc87f4512` |

Both files passed the order check, row-group seams included. The times are
warm: 291 of the 315 timed runs read nothing from the disks. What the others
read is in `run.json` as `read_bytes`: 1.4 GB in pandas' first funnel run, and up to
0.4 GB in ten of the 15 runs of DuckDB's `partitioned` funnel, whose median may
be a little high for it.

To repeat it, with the harness at `f72db8c`:

```bash
uv run --group bench python benchmarks/prepare_data.py
python benchmarks/comparison/run.py --out OUT
```

The sorted file's digest depends on the DuckDB version that writes it (2.0.1 here).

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

Three costs that are not inherent in the workloads, for issues of their own:

- **The funnel kernel keeps the whole file's columns in memory.** For each row
  group it keeps the last rows, to match across the seam, as a slice, and an
  Arrow slice keeps the buffers it was cut from
  (`read_match_and_extract_boundary` in `src/ops/parallel_scan.rs`, whose comment says that
  the row group is freed). The 10 GiB are about the size of `url` and `userid` uncompressed.
- **It also parses the file's footer once per row group**, 814 times for 105 columns. On
  a copy with only four columns and as many row groups the same call took 3.6 s
  in place of 8.4. That was a single process and pyarrow wrote the copy, so it is an
  indication of the cost, not a measurement of it.
- **A lazy sort keeps the aggregation below it on one thread.** The lazy control used 24 s
  of CPU in 24 s, the collected one 66 s in 9.4.
