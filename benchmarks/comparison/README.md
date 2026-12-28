# SeqFrame against DuckDB, pandas and Polars

`benchmarks/comparison` measures the published SeqFrame wheel and three other
engines on ordered workloads, and gives a time only for a result that equals
DuckDB's (#331). The measured runs and what they show are in
[`results/`](results/): start with the report there.

```bash
# Once: about 15 GB of download, about 60 GB of disk while it sorts
uv run --group bench python benchmarks/prepare_data.py
# The comparison
python benchmarks/comparison/run.py --out /tmp/comparison
```

`run.py` needs Linux, uv and Python 3.13 or later, and nothing installed. On macOS it stops with
an error before it downloads or measures anything: the memory limit and the check for other
processes read `/proc`, and without them a run would only look like one that had both. It makes its own
environment from `requirements.txt`, where every wheel is pinned by its
SHA-256, and generates the synthetic series. It writes `run.json`, with every
raw sample, and `tables.md`. To try the harness itself in under a minute:

```bash
python benchmarks/comparison/run.py --smoke --rounds 1 --trials 1 --series-rows 200000 \
  --data benchmarks/data/hits_sample.parquet --out /tmp/smoke
```

It marks its output as no evidence.

## What is measured

The queries are in [`cells.py`](cells.py), one short function each. A *cell* is
one formulation of one workload in one engine. An engine has several where it
offers several natural ways, so that the choice between them is in the results and
not in the harness:

| Workload | SeqFrame | DuckDB | Polars | pandas |
|---|---|---|---|---|
| Sessionization | `kernel`: the shape a dedicated kernel counts; `general`: the same question with one comparison's operands swapped, which leaves the kernel | `partitioned`: `lag` over `PARTITION BY userid ORDER BY eventtime`; `file-order`: `lag` over `()` | in-memory and streaming engine | NumPy on two columns |
| Three-step funnel | `kernel`: `search_pattern_count` | `partitioned` and `file-order`, with `lead` over flags | in-memory and streaming | `str.startswith` and NumPy |
| Per-key lag and rolling mean | window functions; no dedicated kernel | window functions | `over`, in-memory and streaming | `groupby` |
| Top 10 URLs, the control | `lazy`: aggregate, sort, slice; `collected`: the same with the counts collected before the sort. No dedicated kernel | `GROUP BY` | `group_by`, in-memory and streaming | `value_counts` |

Sorted input is what `assume_sorted` declares to SeqFrame, so the other
engines may use it too: DuckDB's `file-order`, Polars' `shift` and the NumPy
expressions all rely on the file's order.

The timed region holds everything from the file to the result: planning,
reading, decoding and the query. Opening the file or connection is outside it.
A count is a Python integer. The table of lags and means ends in memory in the
engine's own form, an Arrow table for SeqFrame and DuckDB and a data frame for
the others. DuckDB returns that table in no stated order; the others return it
in the file's.

## Method

- **The build.** `requirements.txt` is installed with `--require-hashes`, so
  SeqFrame is the wheel on PyPI. Each process checks the installed files
  against the wheel's RECORD and refuses a build from a checkout, and so any
  debug build, before it times anything.
- **The input.** `verify_parquet_order.py` checks the order of both files, at
  row-group seams too. A break stops the run: every engine but DuckDB's
  `partitioned` would count wrongly.
- **Correctness.** DuckDB's formulation with the order in the query answers
  each workload first. Every trial of every cell must return that answer. The
  process checks each one before it starts the next, and a wrong one ends the process and fails the
  run, which then has no tables. The warm-up's answer is not checked. The table of lags and means
  is compared bit for bit; its values are integers so that exact means exist. pandas returns
  the lags as floats, with NaN for a missing one. A float counts as the integer it
  equals, and a fraction or a float too large to be exact fails the run.
- **Processes.** A cell runs in `--rounds` fresh processes, each with one untimed
  run and `--trials` timed ones. Each round starts at another cell. The tables give the median of
  all timed runs and their range.
- **Threads.** Every engine gets the same number: `pinned_engine` while SeqFrame's table is
  created, for its partition count, and `RAYON_NUM_THREADS`, for its Parquet kernels;
  `threads` for DuckDB, `POLARS_MAX_THREADS`, and pyarrow's pool for reading in pandas.
  Under the pin the session kernel reads batches of 16,384 rows, the engine's default. A
  table created without a pin makes it read 65,536. With fewer `--threads` than CPUs, SeqFrame's
  general path has that many partitions but still one runtime thread per CPU.
- **Contention.** A process starts once the machine is quiet, or after
  `--patience` seconds. A cell during which other processes used more than half a
  core is measured again, twice at most. The discarded attempts stay in `run.json`, and
  a cell that never had a quiet attempt is marked.
- **Memory.** Peak RSS is the kernel's high-water mark, reset before each trial.
  It counts mapped pages of cached files, which some engines use and
  others do not, so the tables also give the peak of anonymous memory, sampled every 20 ms over the
  whole process, swapped-out pages included. A process that holds more than `--memory-limit-gib` of
  anonymous memory is stopped, and the table says so. If that memory cannot be read while a process
  runs, the process and the whole run are stopped. DuckDB may use 80 % of the limit, its default share.
- **Cache.** The warm-up leaves the columns a cell needs in the file cache, so
  the times are warm. `read_bytes` in `run.json` shows what a trial still read
  from storage, where the file system counts it.

## Publishing a run

```bash
mkdir -p benchmarks/comparison/results/NAME
cp /tmp/comparison/run.json benchmarks/comparison/results/NAME/
python benchmarks/comparison/report.py benchmarks/comparison/results/NAME/run.json \
  --into benchmarks/comparison/results/NAME/REPORT.md
```

The last command begins `REPORT.md` if there is none, with a title to fill in and
the notice below, and otherwise replaces only the tables.

Commit the harness first: `run.json` records its commit and whether it was
dirty, and `test_comparison_benchmark.py` rejects a committed run from a dirty one.
The same test checks that each committed report shows its run's tables unchanged.

A report carries the notice "Not for publication" until someone outside the project
has reviewed the formulations in `cells.py`, and nothing may quote it as a comparison of
the engines before that. To lift it:

1. Write the review down in `REVIEW.md` beside the report: who reviewed, their tie to the
   project and to each engine, the commit they read, what they asked for and what changed.
2. Measure again if a formulation changed.
3. Remove the notice, and only then draw conclusions between engines.

The test rejects a committed report that has neither the notice nor a `REVIEW.md`.

To measure another release, change `requirements.in`, recompile
`requirements.txt`, and set `SEQFRAME_COMMIT` in `run.py` to the commit
the wheel's provenance on PyPI names:

```bash
cd benchmarks/comparison
uv pip compile --universal --python-version 3.13 --generate-hashes --no-header requirements.in -o requirements.txt
```
