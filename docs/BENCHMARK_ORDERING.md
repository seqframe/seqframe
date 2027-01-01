# Where row order is lost, and what the sorts cost

This is the measurement #669 asked for before anything is optimized: at which operator SeqFrame or DataFusion
loses an order the data has, which sorts follow, and what they and the lost parallelism cost. It is the
pre-change baseline of #646, #641, #555, #531, #558 and #576. It proposes no change to the engine.

Build: `main` at `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, DataFusion 56.0.0, release wheel with fat LTO.
Measured on 2026-12-30 and 31 in a container on a shared Intel Core i7-8700K, on four physical cores (`--cpus 0,2,5,7`).
Suite `ordering`, version 1 (digest `65fee4d3bcc9`). The [current version](../benchmarks/crossver/suites/ordering.py) is 2:
[what changed](#what-version-2-changes) touches no number on this page. The harness is the one of
[BENCHMARK_CROSS_VERSION.md](BENCHMARK_CROSS_VERSION.md).

## Answers

| Issue | What the baseline shows |
|---|---|
| #646 | The redundant sort is real at every size measured. A `MemTable` with at least as many batches as target partitions loses its order **in the source**, when it is split. Reading the same rows as one stream, which avoids that sort and the merge after it, takes 0.35 to 0.53 times as long for `shift` and run counts, and costs an expensive filter nothing measurable. |
| #641 | Confirmed on 48.9M rows: `agg → sort → head` aggregates on one partition and takes 2.9 to 3.5 times as long as `agg → collect → sort → head`, materialization included. |
| #555 | SeqFrame's own `sort` is the largest gap: it plans its input separately and hands it over without an order, so the planner cannot elide or shorten a sort, whatever the input is known to be. |
| #531 | The first responsible operator is DataFusion's `SortExec`. Above 1 MiB of buffered input, a sort with more than one key merges one run per input batch, at a cost that grows with the square of the number of batches. One-row batches: 43 ms for 10,000 rows, 21.9 s for 20,000. |
| #558 | Of the expressions tried, only a widening cast carries an order through. `id + 1`, a truncated minute and a renamed column in `sort` are all sorted again. The overflow, month-end and time-zone counterexamples are sorted too, and must be. |
| #576 | A group window sorts the table twice, on every source. Neither sort is elided when the input is already in order. |

## How a sort is judged

A planner that knows too little and a planner that is right both print `SortExec`. So the suite states for each query
what is true of its input (`ORDER`), and the independent answer checks that statement against the data and refuses to
answer if it is false:

- **declared**: the needed order is the declared one. A sort is redundant.
- **derivable**: it follows from the declared one through an alias or an expression. Redundant, if the engine could prove it.
- **withheld**: the rows are in order, but the query does not say so. Redundant only in hindsight.
- **essential**: the rows are not in the needed order.
- **unordered**: the query needs none.

That is a statement about the query, so it judges a plan with one sort. Where a plan has several, `matrix.md` shows each with the place its order was lost, and
does not judge them one by one: under an essential sort, another can be redundant. Among the recorded runs these are `trace_zone_size_*` and the
windows by an expression that are sorted back (`image_window_id_plus_one`, `_overflow` and `_next_month`). What this page says of their sorts was read from their plans.

The exact plan of each of the 32 runs, and the digests of its files, are in
[`ordering_runs.json`](../benchmarks/crossver/ordering_runs.json). [Evidence](#evidence) says where the files are and how to check them, and
[Replay](#replay) measures a run again. Either way a run has a `matrix.md` with one row per query, followed by the order,
partitions and co-location each operator states, from the source to the result:

| Run | What it holds |
|---|---|
| `window`, `window-views`, `consumers` | Yellow 2023, 3.07M rows, from Parquet, memory and one stream: `shift` under select, alias, filter, derive and a repeated sort; run count, group window, terminal and an unordered aggregate |
| `arms`, `ties`, `ties-256-8` | The same trips in the original layout, with the order withheld, with only the zone declared, and with tied keys |
| `year-ordered`, `year-original` | Yellow 2025, 48.7M rows |
| `partitions-1`, `-2`, `-8` | The main queries at 1, 2 and 8 target partitions |
| `batches-*`: 375 of 1, 375 of 2, 375 of 4, 375 of 8, 4 of 4, 3 of 4 | Batches in memory against target partitions |
| `events`, `events-128` | GH Archive, 1.09M rows with wide strings, a regular-expression filter; batches of 8,192 and 128 rows |
| `views`, `views-8`, `first-last` | Six hours of Wikimedia, 48.9M rows: aggregate, sort, head |
| `fragments-BATCH-PARTITIONS`: 8192-1, 8192-4, 7-1, 7-4, 1-1, 1-2, 1-8, 1-8-100k | Sorts of small GH Archive slices in small batches |
| `images`, `files` | Generated: monotone expressions and their counterexamples; several files, disjoint and overlapping |

## Where order goes, step by step

At four partitions, for a declared order:

| Step | Parquet file | `MemTable` (`assume_sorted`) | One stream (`collect()`) |
|---|---|---|---|
| Source | split by byte ranges, order kept | split by batches, **order lost** if there are at least as many batches as partitions | not split, order kept |
| Select, alias, filter, derive | kept | nothing left to keep | kept |
| Repartition for parallel work above the source | none needed | none needed | round robin, order kept in each partition |
| Merge to one partition | order-preserving merge | `SortExec` per partition, then the same merge | the merge, only if repartitioned |
| `shift` or boundary window | one partition | one partition | one partition |
| `sort` by the declared keys | elided by SeqFrame | elided by SeqFrame | elided by SeqFrame |
| `sort` by anything else | full stable sort | full stable sort | full stable sort |
| Group window | hash exchange and two sorts | the same, after the first one | the same |

The verdict of a step does not depend on the size: 2025 has the plans of 2023.

## #646: the split source

Median wall milliseconds of the query, four partitions, batches of 8,192 rows:

| Query | Parquet | Memory | Stream | Stream / memory |
|---|--:|--:|--:|--:|
| `shift` on 2023 (`trace_lag_*`) | 239 | 246 | 130 | 0.53 |
| Run count on 2023 (`trace_runs_*`) | 343 | 403 | 199 | 0.49 |
| Boundaries on 2025 (`year_boundaries_*`) | 3,789 | 5,762 | 2,035 | 0.35 |
| Run count on 2025 (`year_runs_*`) | 5,010 | 7,021 | 3,085 | 0.44 |
| Run count on GH Archive (`events_runs_*`) | 128 | 142 | 73 | 0.52 |
| Regular-expression filter, rows (`events_match_rows_*`) | 107 | 32.3 | 33.5 | 1.04 |
| Regular-expression filter, count (`events_match_count_*`) | 38.3 | 22.2 | 24.2 | 1.09 |
| Unordered sum by zone, 2023 (`trace_totals_*`) | 27.2 | 7.1 | 8.3 | 1.17 |
| Unordered sum by zone, 2025 (`year_totals_*`) | 450 | 96.6 | 100.0 | 1.04 |

The last column compares two layouts, not one sort: the stream also has no `SortPreservingMergeExec`, and other operators above it can be spread
over partitions in another way. Loading the rows is not in these times. It is the setup, measured apart, and the stream's is
longer, because `collect()` reads the file in order:

| Setup, median ms | Memory | Stream |
|---|--:|--:|
| 2023 (`trace_runs_*`) | 115 | 175 |
| 2025 (`year_runs_*`) | 1,655 | 2,537 |
| GH Archive (`events_runs_*`) | 87 | 111 |

**The threshold is exact.** 375 batches at one partition, and 3 batches at four, are not split and not sorted. 4 batches
at four, and 375 at two, four or eight, are.

**The stream loses the parallel scan and little else.** Reading a batch in memory does no work, so there is nothing to
parallelize in the scan itself. DataFusion puts a round-robin exchange above the stream, and the filter and the partial
aggregate still run on four partitions: CPU over wall is 3.6 for the filter count on the stream and 3.8 in memory. What it costs is
1 ms on the short sum and 2 ms on the filter count, where two identical builds differ by up to 23% in one block.

**On Parquet the parallel scan does not pay for an ordered query.** `shift` takes 170 ms at one target partition and
239 ms at four, and the run count 241 against 343 ms. The window reads one partition, so the four are
merged row by row first, and decoding is too cheap to make up for it: the whole unordered sum takes 38 ms of CPU, decoding included.
That sum does gain from the parallel scan: 40 ms at one partition, 27 at four, 17 at eight. #646 does not change this; it is an input to #555 and #648.

**Small batches make the sort much dearer.** At batches of 128 rows the GH Archive run count takes 899 ms in memory and 149 ms on the stream, 6
times, where it was 1.9 times at 8,192 (`events-128`). That is #531 at work under #646.

**The peak memory** of the 2025 run count is 4.1 GiB in memory and 1.8 GiB on the stream, because the sort copies the table.

## #641: the aggregation under a sort

Wikimedia, top 100 by views, median wall and CPU milliseconds in the same run:

| Query | Alone | `sort`, head | `collect`, `sort`, head | Sort / collect |
|---|--:|--:|--:|--:|
| 14.8M titles (`titles_*`), wall | 2,758 | 8,480 | 2,956 | 2.9 |
| 14.8M titles, CPU | 10,080 | 8,467 | 10,718 | |
| 1,850 domains (`domains_*`), wall | 186 | 635 | 208 | 3.1 |
| 1,850 domains with `first` and `last` (`first_last_*`), wall | 1,303 | 4,425 | 1,306 | 3.4 |

The aggregation is planned as the input of the stable `sort`, at one target partition: `mode=Single` on one partition
with `sort`, `Partial` and `FinalPartitioned` on four with `collect()`. At eight target partitions the ratios are 3.1 and 3.5
(`views-8`). The sort is not the cost: the top-k over
14.8M titles computes for 0.06 s. Nothing spilled. The first output comes at the end in every form.

Two controls for a fix:

- `titles_tied_top` sorts by views alone, so ties decide which titles come back. Any fix has to say what happens to them.
  The suite accepts any correct choice among tied titles.
- `first_last_*` needs the declared input order. It keeps it on four partitions with `collect()`, with the right answers, so an
  order-sensitive aggregate does not by itself force one partition.

## #555: the order `sort` does not pass on

`sort` numbers its input rows to be stable. It plans the input on its own (`sort_input` in the plans) and reads
it through a `StreamingTableExec` that states no order. SeqFrame skips the sort only when its declared keys already
answer the request. In every other case the whole table is sorted:

| Case, 2023 | State of the rows | Sorted | Wall |
|---|---|--:|--:|
| `arm_original_2023` | not in order | 3,066,766 | 473 ms |
| `arm_withheld_2023` | in order, not said | 3,066,766 | 365 ms |
| `arm_prefix_2023` | in order, zone declared | 3,066,766 | 455 ms |
| `arm_manifest_2023` | in order, declared | none | 353 ms |

Declaring the leading key buys nothing: the input plan knows it is ordered by `PULocationID`, and the stream drops that. A
bounded prefix sort (apache/datafusion#9153, #673) can therefore not reach these queries until `sort` passes the order on.
On 2025 it is the same: 8.4 s withheld and 9.3 s with the prefix, against 12.5 s for rows really out of order.
The manifest arm declares all seven keys of the file, one of them a float whose order is an expression in the plan. The same
query with three declared keys (`trace_lag_parquet`) takes 239 ms, in another run.

## #531: small batches

Median wall time of `sort` by three keys (`fragments_*`), one target partition:

| Rows | Batches of 8,192 | Batches of 7 | Batches of 1 |
|--:|--:|--:|--:|
| 5,000 | 1.3 ms | 4.2 ms | 21 ms |
| 10,000 | 1.7 ms | 7.4 ms | 43 ms |
| 20,000 | 2.9 ms | 389 ms | 21.9 s |
| 40,000 | 4.9 ms | 1.57 s | 122.8 s |
| 100,000 | 9.6 ms | 20.1 s | not measured (58 s at eight partitions) |

`SortExec` accounts for all of it: 123.2 s of its own compute time at 40,000 one-row batches. Everything under it, single-row
batches included, takes milliseconds.

**The cause**, read from `datafusion-physical-plan` 56.0.0 and then tested:

1. **A size threshold.** Below `sort_in_place_threshold_bytes` (1 MiB) `ExternalSorter` concatenates what it buffered and sorts once.
   A buffer that several batches share is counted once, but whole. Slices of three `Int64` columns, a row position and the
   space for the sorted copy then come to 64 bytes a row on one partition, which puts the step at 16,384 rows. A probe outside the suite, at
   batches of 7, took 15 ms at 16,380 rows and 280 ms at 16,390. For one key the same count gives 32,768; it took 16 ms at 32,700 and
   525 ms at 32,800.
2. **One run per batch.** Above the threshold, a sort with one key first joins the batches into larger runs. A sort with several keys keeps every
   input batch as a run of its own. SeqFrame's `sort` always has several, because it adds the row's position. In the probe, 100,000 rows by one key
   took 5.6 s with `sort` and 0.11 s as a window's order, which has the key alone.
3. **A walk over all runs per output batch.** The merge emits batches of the session's size, and for each one `BatchBuilder` goes through every buffered
   batch. The work is the number of input batches times the number of output batches. At 40,000 rows, batches of 1 take 78 times as
   long as batches of 7; the square of 7 is 49.

**More partitions help less than they should.** Each sorter counts the shared source buffers in full, so eight partitions of 5,000 rows are
still over the threshold. 40,000 one-row batches take 49.0 s at two partitions and 7.7 s at eight, and 100,000 take 58 s at eight. 20,000 take 0.16 s at both, but one of the
twelve trials at two partitions took 12.6 s. The rows are not dealt out evenly (9,802 and 10,198 in the captured run), so the likely
reason is that one partition got enough to cross the threshold; that trial was not captured.

Batches that own their buffers behave the same: in a probe with batches of 7, one-row input batches took 41 ms as slices of one buffer
and 48 ms with a buffer each at 16,000 rows, and 2.2 and 2.4 s at 17,000.

`chunks_*` separates the two sides: one-row *input* batches at the default session batch size. 10,000 rows take 20 ms and 100,000
take 1.4 s, against 9.6 ms in normal batches. So a user can meet a smaller form of this with fragmented Arrow input and
default settings.

A table loaded by `read_parquet` or `read_csv` at the default batch size does not come near it.

## #558: monotone expressions

One million generated rows, declared in the order of `x`; the query needs the order of an expression of `x`.

| Expression | True order | `sort(expression)` | Window `.over(order_by=expression)` |
|---|---|---|---|
| alias of `id` | same | sorted | – |
| `id + 1` | same | sorted | sorted, and sorted back |
| `CAST(small AS BIGINT)` | same | – | not sorted, but sorted back |
| minute of a UTC timestamp | same, with ties | sorted | – |
| minute of a local time | **not the same** | sorted | – |
| `near_limit + 2^62` | **not the same**: it wraps around | sorted | sorted, and sorted back |
| `month_end + 1 month` | **not the same**: days clamp (apache/datafusion#28555) | sorted | sorted, and sorted back |

- `id + 1` is monotone only where it cannot overflow. Eliding its sort needs a bound on the values, not only the shape
  of the expression.
- "Sorted back": after a window with its own order SeqFrame restores the declared order. The plan then knows the order of
  the expression, and `x` does not follow from that unless the expression is strictly monotone. So a proof that removes
  the first sort does not remove the second.
- `late_inversion` has one inverted pair at the very end. It is sorted and correct. A check of a sample would have missed it.

## #576, and what else to know

**Group windows.** `trace_zone_size_*` takes 987, 1,024 and 979 ms from Parquet, memory and the stream. All three sort by
group after the hash exchange (3.07M rows, 0.17 s of compute) and then restore the table's order (0.14 s). The second one runs on a single partition,
under a `CoalescePartitionsExec` that has dropped what order was left. The input was in group order all along, each group one run of rows. Removing the source's sort (#646) does not show here.

**Four facts, not one** (#558, #555). The transitions tables list them apart: order in each partition, one global sequence,
rows of a key together, and the distribution the engine states. They come apart in the runs. Splitting a file by byte
ranges keeps the order in each partition and cuts zones in two; `trace_totals_parquet` reports `GroupClusteringMode` `Full` in each
partition, and still needs its final stage (260 partial groups, 257 zones). The split `MemTable` loses `Full` along with
the order and hashes; at 257 groups that costs nothing.

**For #648.** `trace_runs_stream` takes 199 ms and `trace_runs_memory` 403. The 204 ms between them are what the split layout costs, not a time of the
sort: the four sorts and the merge that follows them go away together, while the filter on boundaries and the partial count run on four partitions in both. The
199 ms that remain include the window on one partition, the exchange, the filter and the count. The direct Parquet reader did not run for these predicates (`not_eligible`: "the predicate has no fused form").

**Several files.** `files_disjoint_lag`, declared across disjoint files, needs no sort. Undeclared, `sort` reads disjoint and
overlapping files alike on one partition and sorts them all. These files are generated: the catalog has no such layout yet.

**Tied rows, and a warning for #646.** `ties_*` returns a column that differs among rows tied on the declared keys, so it checks their
order. At four partitions and batches of 8,192 rows every answer was right. At eight partitions and 256 rows, `ties_filter_stream` was wrong in all
its trials: a `filter` after `collect()` lets the round-robin exchange and the merge interleave tied rows. Only tied rows moved. A separate probe
of the same wheel, file and pins compared the rows under each full key: in eight of eight executions 12 of the kept rows were elsewhere, the first at the row the run
reported, and every key had its own rows. This is a [known limitation](reference/limitations.md#order-of-rows-tied-on-every-sort-key) (#572, #585), here on real data.
The split `MemTable` is not safe either, although it got the same rows right in these runs. On the 4,000 generated trips of the suite's tests, at 2, 4, 8 and 16 partitions
with batches of 64, 256, 256 and 7 rows, it moved tied rows with the filter (`ties_filter_memory`) and also in a plain read (`ties_declared_memory`), where the
stream kept them. So reading the table as one stream does not bring the risk to #646. It removes it from a plain read and leaves it under a `filter`,
which is #585. Both have to be checked with small batches. `matrix.md` shows no times for that query, because a wrong answer has none.

## Try it

The engine's own text for each kind of sort, on any build with the capture of #671:

```python
import pyarrow as pa
from seqframe import SeqFrame
from seqframe._testing import capture_execution, pinned_engine

n = 100_000
rows = pa.table({"id": range(n), "near_limit": [2**61 + i * (2**62 // n) for i in range(n)]})

def ran(query):
    with capture_execution() as captured:
        query.to_arrow()
    for execution in captured["executions"]:
        print(execution["site"], execution["physical_plan"], sep="\n")

with pinned_engine(target_partitions=4, batch_size=8192):
    memory = SeqFrame.from_arrow(rows).assume_sorted("id", "near_limit")
    stream = memory.collect()
    ran(memory.derive(previous=lambda r: r.id.shift(1)))           # redundant: the split source lost its order
    ran(stream.derive(previous=lambda r: r.id.shift(1)))           # the same rows from one stream: no sort
    ran(stream.derive(next=lambda r: r.id + 1).sort("next"))       # redundant: id + 1 is in the order of id
    ran(stream.derive(far=lambda r: r.near_limit + 2**62).sort("far"))  # essential: the sum wraps around
```

## Evidence

The files are too many for this repository. All 32 runs, with their samples, plans and matrices, are in commit
[`d26cf46`](https://github.com/seqframe/seqframe/tree/d26cf4644b07252de72a6518d8c503bf992bd90f/benchmarks/crossver/results), under `ordering-RUN`.
It is on no branch, and the tag `evidence/ordering-669` keeps it. Do not delete the tag before the files are in seqframe/benchmarks (seqframe/benchmarks#2), which names
this commit as their source. The digests in `ordering_runs.json` identify the files wherever they are.

To check that each run is complete, that its matrix is what its files give, and that together they cover the suite, with the tests of that commit:

```bash
git init evidence && cd evidence
git fetch --depth 1 https://github.com/seqframe/seqframe.git evidence/ordering-669 && git checkout FETCH_HEAD
PYTHON=path/to/a/python/with/seqframe/and/pytest
$PYTHON -m pytest --noconftest --import-mode=importlib py-seqframe/tests/test_crossver_ordering.py -k 'committed or counts_every_sort'
```

Those matrices name the source as the place where the order was lost for all three sorts of `trace_zone_size_memory`. That was a defect of `order_matrix.py`,
fixed since: the first sort answers for the source, the second one sorts by a group number that no order knows, and the last one answers for the
`CoalescePartitionsExec` above it. They also give all sorts of a plan one verdict, which today's tool does not. Made again from the same files, the 32 matrices change in
the first cell and in the verdicts of `trace_zone_size_*` and the three `image_window_*` queries with two sorts, and in no number.

`order_matrix.py` refuses a run of another version of the suite, whose claims about the rows can differ. So version 1 is read with the checkout of the tag `evidence/ordering-669`, which also has every matrix.
[`results/ordering`](../benchmarks/crossver/results/ordering) is one small run of version 2, kept as a fixture for the tests, not as a measurement.

## Replay

`order_replay.py` measures recorded runs again with their exact workloads, pins and repetitions, and writes the matrices.
Give a fresh directory outside the checkout, and `--cpus none` on a host without affinity (macOS), or that host's own CPUs:

```bash
C=e9dec2352f6f22a981335aa6863a8d0e08847fb4
python benchmarks/crossver/order_replay.py consumers --subject main=commit:$C --subject main-again=commit:$C --out "$(mktemp -d)"
```

To judge a change, put it beside `main` in the same run, and take every run that is evidence for its issue:

```bash
python benchmarks/crossver/order_replay.py --issue 646 --subject main=commit:$C --subject candidate=commit:SHA --out "$(mktemp -d)"
```

`--issue` takes 646, 641, 555, 531, 558, 576 and 648; `ordering_runs.json` says which runs that is. All 32 took 3.8 hours here, without the attempts
that were set aside.

### What version 2 changes

- `opposite_order` returned `total_amount`, which differs among tied trips, although only `ties_*` may depend on their order. It now returns the zone. Its
  answers were valid in version 1, and no number here comes from it.
- `files_*` wrote its four files in every process, just before the trials, and synced nothing. They are now written once on a host, beside the dataset,
  read-only, synced, with the digest of each file frozen in the suite and checked by every process, and by a process of their own, so that Arrow's memory and threads stay out of the measured one. The first measured process still waits for
  them, so its `setup_s` is longer: 1.6 to 1.7 s, where the others take 0.11 to 0.17 s, nearly all of it for the digests. Measured again with the plan of the run `files`,
  the medians are 88, 77 and 78 ms where they were 75, 77 and 81, with the same answers.
- `first_last_alone` is labelled declared, not unordered: `first` and `last` of a group go by the declared order.
- The independent answers sort with Arrow's stable sort, which takes keys of any type. On the 48.7M trips of 2025 it gives the same order as before.

## Limits

- **The host is shared.** The rule, set before the first run, was that at most 5% of a run's processes may run beside more than one
  core busy with something else. The 32 runs here have 29 such processes of 1,712. 34 attempts broke the rule and were set aside for
  that alone, whatever their ratios. Each matrix shows how far two copies of the same wheel differ.
- **Part of that disturbance was the harness's own**, and two plans were changed for it; the rule was not. The worker saves each trial's result, and the filesystem
  writes it out later. `window-views` returns 3M rows a trial and was set aside 21 times (three of them because two of these runs had been started at once),
  so it now has six blocks of one trial. With one trial, single blocks of the same build differ by up to 2.0 times; read its medians only.
  `events_match_rows_*` is left out of `events-128`: its string views make each small batch save the whole buffer it points into, 2.3 GB a trial.
  `window` was split from `window-views` to make both shorter.
- **The workloads of a run keep one order in every block**, so `trace_runs_stream` always ran after `trace_runs_memory`. Measured in runs of their own, where no other
  query ran before them, the stream and memory take 196 and 409 ms, and `trace_lag_*` 130 and 242. So do the other pairs behind the range of #646: `year_boundaries_*` takes
  2.0 and 5.7 s, `year_runs_*` 3.2 and 7.3 s and `events_runs_*` 73 and 142 ms, ratios of 0.35, 0.43 and 0.51 where the table has 0.35, 0.44 and 0.52. Their
  order does not make those five ratios. No other pair was measured alone.
- **`*_collect_top` executes its aggregation while the query is built**, because that is what `collect()` does. The run counts it as planning time. The wall times here include it.
- **An earlier set of runs was discarded.** Its filter on repository names matched no row, because the catalog replaces names by
  digests, so its answer checked nothing. The suite now refuses such a filter, and everything here was measured with the corrected suite.
- **Compute times are not shares of the wall time.** They come from one observed trial and are summed over partitions.
- **Not available**: what `DataSourceExec` reads from memory and `StreamingTableExec` returns are not counted by the engine
  (`?` in the matrices), nor how many of their partitions had rows. Sorts report no peak memory of their own; only the process has one.
- **Not measured**: one-row batches at 100,000 rows on one or two partitions, which would take more than ten minutes a trial;
  a larger machine; joins; `assume_sorted` with the validation of #500, which does not exist yet.
- **Spill**: no operator that counts spilled rows reported any. Full sorts and aggregates with keys count them; a top-k and a count without keys do not. No run had a memory limit, so nothing here says how these sorts behave under one.
