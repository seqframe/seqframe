# What the consumers of ordered boundaries cost today

This is B0 of #602: what every operation that needs to know where runs of equal keys start costs before the
ordered boundary kernel (#557) exists. It changes nothing in the engine. A change to one of
these operations is judged against it with the [replay](#replay) below.

Builds: `main` at `8bf664543477d4d71a5a36ee6b3bcbd33c76381f` (B0) and the tag `v0.3.0`, which is from before #644. Both are
release wheels with fat LTO, built by the harness with one compiler. Measured on 2027-01-01 in a container on a shared Intel Core i7-8700K, on four
physical cores (`--cpus 0,2,5,7`). Suite [`boundaries`](../benchmarks/crossver/suites/boundaries.py), [versions 1 and 2](#evidence). The harness is the one of
[BENCHMARK_CROSS_VERSION.md](BENCHMARK_CROSS_VERSION.md). All 1,134 measured processes gave the independent answer.

## Answers

- **The general path finds boundaries at about 15 million rows a second, from memory, on one thread.** One million rows
  are counted at 15.9 million a second where 1% of them start a run (`runs_uniform`) and at 15.7 million where all do (`runs_alternating`). The direct Parquet reader gives the same count 76 to 174 times faster, but only for a predicate written with `shift` on one sorted file.
- **For a run count, most of the time is the boundary window. For everything that returns rows it is not.** `first()` and the run
  aggregates spend most of theirs on group numbers, a second and third window and a sort. A faster boundary test alone cannot reach that.
- **#644 made two forms of one question trade places.** `group_ordered(r.key)` counts in 0.05 to 0.45 times its time in 0.3.0, and
  `group_ordered(r.key != r.key.shift(1))` off the direct reader takes 2.0 to 4.0 times as long. On `main` both take the same.
- **Small batches and dictionary keys are where the general path is weakest.** Batches of 0 to 16 rows make a run count 13 times slower.
  A dictionary key makes it 3.9 times slower than an `int64` key with the same runs, and a pattern count 8 times.

## Four questions that are easily taken for one

`A, B, A` has three runs and two groups. Each workload says which it asks for:

| Workload | Asks for | Query |
|---|---|---|
| `runs_*` | count of runs | `group_ordered(key).first().count()` |
| `predicate_*` | count of runs, with the boundary written out | `group_ordered(key != key.shift(1)).first().count()` |
| `first_*` | first row of each run | `group_ordered(key).first()` |
| `distinct_*` | stable distinct: the first row of each group | `distinct(key)` |
| `groups_*` | global group count | `agg(by=key, ...).count()` |
| `keys_*` | partition keys | `len(partition(key).keys())` |
| `partitions_*` | full partition: every row of every group | each `partition(key)` table, read, with the key it was returned under |
| `pattern_*` | neighbouring rows of one run that match two steps | `search_pattern_count(..., partition_by=key)` |
| `pipeline_*` | filter, runs, one row per run, the 100 longest | `filter → group_ordered → agg → sort → head` |

A count of runs answers for the groups only where every group is one run. The reports divide the two only there, and print the
reason for having no ratio everywhere else.

## Inputs

| Input | Rows | Runs | Groups | Mean run | Longest run | Rows that start a run |
|---|--:|--:|--:|--:|--:|--:|
| `events-ordered`, GH Archive by `actor_id` | 1,093,939 | 192,107 | 192,107 | 5.7 | 132,721 | 17.6% |
| `events-original`, the same rows | 1,093,939 | 1,042,794 | 192,107 | 1.0 | 33 | 95.3% |
| `trips-ordered`, Yellow 2023 by `PULocationID` | 3,066,766 | 257 | 257 | 11,933 | 160,030 | 0.0084% |
| `trips-original`, the same rows | 3,066,766 | 2,860,674 | 257 | 1.1 | 18 | 93.3% |
| `year-ordered`, Yellow 2025 by `PULocationID` | 48,722,602 | 262 | 262 | 185,964 | 2,125,560 | 0.00054% |

The public data is release `v0.2.0` of the catalog, pinned by commit and manifest digest. The stress inputs are separate and say nothing about real data: 1,000,000 rows each from
[`boundary_inputs.py`](../benchmarks/boundary_inputs.py) (#597), whose starts are known from how they are made. They are uniform, alternating, skewed, nullable, fragmented (124,744 batches of 0 to 16 rows),
nullable at odd bitmap offsets, and with string, dictionary and two-column keys. Three tiny ones are checked for correctness only: `A, B, A`; no rows; and one key
over three batches with an empty one between them.

The suite freezes the digest of every file, the facts in this table and the digest of every answer. The reference checks all three before it
judges a build. A full partition is right only if it has each input row once, under that row's own key.

**Sources.** `original` has no order a scan could declare. So both layouts are also read from memory, in file order, as one stream that needs no sort, and only those two rows
of a table compare layouts. `*_parquet` scans the ordered file. What the sort under a split `MemTable` costs is in [BENCHMARK_ORDERING.md](BENCHMARK_ORDERING.md).

## The baseline

Median wall milliseconds on `main`, four partitions, batches of 8,192 rows:

| Asks for | Events: Parquet | memory, ordered | memory, original | Trips: Parquet | memory, ordered | memory, original |
|---|--:|--:|--:|--:|--:|--:|
| Count of runs, `runs` | 124 | 71.1 | 78.2 | 341 | 197 | 196 |
| Count of runs, `predicate` | **1.6** | 74.8 | 72.1 | **2.0** | 195 | 204 |
| First row of each run | 399 | 378 | 879 | 843 | 795 | 2,581 |
| Stable distinct | 241 | 142 | 165 | 477 | 169 | 256 |
| Global group count | 16.6 | 5.4 | 8.5 | 12.8 | 4.7 | 4.9 |
| Partition keys | 133 | 85.1 | 89.4 | 144 | 4.7 | 4.7 |
| Full partition | – | – | – | 1,098 | 696 | 772 |
| Pattern within runs | **11.9** | 35.4 | 34.8 | **22.4** | 67.9 | 71.6 |
| Pipeline | 437 | 393 | 1,125 | 875 | 784 | 3,940 |

Bold: a direct Parquet reader answered, as the captured route of `main` says. Yellow 2025, 48.7M rows from Parquet: `runs` 5,373, `predicate` **56.9**, groups 173, pattern **482**, pipeline 15,107.

Throughput, setup, first output, CPU, peak RSS, routes and source splits of each workload are in the seven [reports](../benchmarks/crossver/results/boundaries).
Nothing here streams: where a query returns rows, its first batch comes after at least 96% of its wall time, in the median of every workload.

**Where the time goes**, from the operators' own compute times in one observed trial. They are summed over partitions, so they are not parts of the wall time:

| Workload | Wall ms | First window (boundary and row number) | Largest other operators |
|---|--:|--:|---|
| `runs_trips_parquet` | 341 | 206 | merge 52, scan 38 |
| `runs_year_parquet` | 5,373 | 3,117 | merge 785, scan 507 |
| `first_trips_parquet` | 843 | 230 | two later windows 519 and 85, sort 167, merges 76 and 53, scan 40 |
| `first_trips_original` | 2,581 | 259 | two later windows 645 and 5,824, filter 579, sorts 293 and 152, merges 102 and 71 |
| `pipeline_year_parquet` | 15,107 | 2,392 | two later windows 6,167 and 1,038, sort 3,484, scan 859, aggregate 360 |

**Runs against groups.** Where each group is one run, `runs` takes 7.5 (events), 27 (trips) and 31 times (2025) as long as the global group count on the same
file, and the direct reader 0.10, 0.15 and 0.33 times. So with long runs the hash-free route is worth having only if it is as
cheap as the reader. On `original` there is no such ratio: 1,042,794 runs are not 192,107 groups.

**Seams.** At four partitions the ordered files are cut into 4 byte ranges and read as 134 (events), 375 (trips) and 5,948 (2025) batches. The general path merges the ranges
back into one sequence before the boundary window. Every batch after the first is a seam. The engine does not count batches of an in-memory stream (`?` in the reports).

**Partition keys on an ordered file** take 144 ms where the group count over the same column takes 12.8. `keys()` asks for the table's order, so the four partitions are merged row by
row before they are aggregated. In memory there is nothing to merge: 4.7 ms.

## Stress inputs

One partition, so that a consumer meets the batches as they were made. Milliseconds for 1,000,000 rows:

| Input | Runs | `runs` | `predicate` | `first` | `distinct` | `groups` | `pattern` |
|---|--:|--:|--:|--:|--:|--:|--:|
| uniform | 10,000 | 62.8 | 67.6 | 321 | 135 | 4.4 | 45.2 |
| skewed | 61,002 | 65.2 | 69.0 | 379 | 128 | 4.4 | 46.9 |
| alternating | 1,000,000 | 63.7 | 64.4 | 1,526 | 146 | 4.8 | 45.3 |
| nullable | 10,000 | 64.7 | 70.6 | 323 | 142 | 4.7 | 47.7 |
| nullable, odd offsets | 10,000 | 65.9 | 71.6 | 329 | 135 | 4.6 | 46.9 |
| fragmented | 10,000 | 804 | 914 | 4,502 | 3,108 | 180 | 240 |
| string key, uniform | 10,000 | 115 | – | – | 160 | 12.5 | 42.2 |
| dictionary key, skewed | 61,002 | 255 | – | – | 160 | 12.1 | 381 |
| two-column key, uniform | 10,000 | 107 | – | – | 146 | 14.2 | – |

- Counting does not depend on density, NULLs or bitmap offsets. Returning rows does: a run per row makes `first` 4.8 times slower.
- On fragmented input the boundary window alone computes for 474 of the 804 ms. In `first` and `distinct` the sort dominates (2,439 and 2,088 ms), which is #531.

## Both sides of #644

Wall time of `main` over `v0.3.0`, interleaved in one run. Only `main` reports what it executed, so every route named on this page is one captured
on `main`. The routes of 0.3.0 are not known.

| | `group_ordered(r.key)` | `group_ordered(r.key != r.key.shift(1))` |
|---|--:|--:|
| Ordered Parquet file | 0.31, 0.41, 0.41 (events, trips, 2025) | 0.99, 1.01, 1.02: the direct reader on `main` |
| In memory, ordered | 0.20, 0.26 | 2.72, 2.79 |
| In memory, original | 0.10, 0.09 | 2.11, 2.19 |
| Stress inputs, `int64` | 0.05 to 0.21 | 2.02 to 3.95, the last on fragmented batches |
| String, dictionary key | 0.30, 0.45 | – |
| Two-column key | – | 3.79 |

That 0.3.0 also used its direct reader for the predicate on a sorted file is an inference from the equal times, not an observation.

#644 reported a cost of 1.9 to 2.6 times for the second form, in exchange for less memory. Here it goes higher, and the peak RSS is 0.76 to 0.98 times that of 0.3.0. On the first form the gain in memory is larger: 128 MiB against 5.3 GiB on 2025.
Nothing else moved by more than 11%. The largest are `groups_composite` and `keys_composite`, 1.11 and 1.10 times, and `distinct_utf8`, 0.90.

## What does not fit one contract

- **NULL keys.** `r.key != r.key.shift(1)` is NULL next to a NULL, and NULL starts a group, so the nullable input has 505,000 such groups, not 10,000. `predicate_nullable` and
  `predicate_offsets` have a contract of their own and no ratio to `runs`.
- **Full partition of `events`** is not measured. `partition()` runs one query per key. At the 2.7 ms per key of `partitions_trips_ordered` its 192,107 keys would take about nine minutes a trial.
- **Composite keys.** `group_ordered` and `agg` take one expression, so the run count needs the predicate form and the group count is `select(a, b).distinct().count()`. `search_pattern_count` takes one partition column and has no composite case.
- **`distinct` on a dictionary key** returns the payload without the key: the harness saves a result as an Arrow file, which cannot hold batches with different dictionaries.
- **Validation cost is none.** `assume_sorted` checks nothing in either build (#500). `Setup` in the reports is opening, loading and declaring.
- **#597's other layouts** are not separate cases, such as several partitions with empty ones between them.

## Evidence

[`results/boundaries`](../benchmarks/crossver/results/boundaries) has the report of each run. `evidence.tar.xz` beside them has every raw sample, plan, diff and host record, 21 MB unpacked.
[`boundary_runs.json`](../benchmarks/crossver/boundary_runs.json) has the digest of the archive, of each run and of its diagnostics, and the exact plan of
each. `test_crossver_boundaries.py` checks the digests and makes the diffs and reports again from the files.

**Two suite versions.** Version 1 compared the rows of a full partition with the input's and not which partition each was returned in, so a
build that put rows under the wrong key would have passed. Version 2 returns that key with every row and checks it. `partitions` and `edges`,
the two runs with a full partition, were measured again with version 2. The key column is part of their times: `partitions` took 4 to 11%
longer than with version 1, of which a part can be noise between the two runs. The other five runs are of version 1, whose contracts for their workloads are the same. The harness
compares two separate runs only if they have one suite digest, so the archive has the files of version 1 in `suite-1`.

| Run | What it holds | Partitions | Processes beside more than one busy core |
|---|---|--:|--:|
| `events`, `trips` | The public data, Parquet and both layouts in memory | 4 | 2 of 216, 1 of 216 |
| `partitions` | Full partition of the trips | 4 | 0 of 27 |
| `year` | Yellow 2025 | 4 | 1 of 45 |
| `made`, `fragmented` | The stress inputs | 1 | 0 of 423, 0 of 63 |
| `edges` | The three tiny inputs | 2 | 9 of 144: read its answers, not its times |

**Noise.** `main` was measured under two labels in every run. Outside `edges` the ratio of their medians is 0.90 to 1.11, and in single blocks 0.79 to 1.14. A smaller
difference than that is not a finding.

**Cross-revision replay.** `events` was measured again an hour later from its saved file, with the same wheels and plan (`events-replay` in the archive). The medians of `main` are within 4% of
the first run, except `runs_events_original` at 8%, and every ratio to 0.3.0 is within 0.1 of the first.

`events` is of version 1, so this puts the version 1 files over a copy of the committed harness, in a directory of its own. It writes nothing to the checkout:

```bash
COPY="$(mktemp -d)"
git archive HEAD benchmarks | tar -x -C "$COPY"
tar -xJf "$COPY/benchmarks/crossver/results/boundaries/evidence.tar.xz" -C "$COPY"
cp -r "$COPY/suite-1/." "$COPY/benchmarks/"
# The suite digest of the copy. It has to be that of version 1 in boundary_runs.json, cf21ef3b707b...
(cd "$COPY/benchmarks" && python -c "from crossver.order_matrix import suite_digest; print(suite_digest('boundaries'))")
# --repo is where the builds' commits are looked up, since the copy is not a repository.
python "$COPY/benchmarks/crossver/cli.py" --repo . run --like "$COPY/events/run.json" --out "$COPY/again"
python "$COPY/benchmarks/crossver/cli.py" compare "$COPY/again/run.json" --base-run "$COPY/events/run.json" --base main --candidate main
```

## Replay

To judge a change, measure B0 beside it in one run. Take every run that is evidence for its issue, or name the runs:

```bash
B0=8bf664543477d4d71a5a36ee6b3bcbd33c76381f
python benchmarks/crossver/order_replay.py --suite boundaries --issue 557 \
  --subject b0=commit:$B0 --subject b0-again=commit:$B0 --subject candidate=commit:SHA --out "$(mktemp -d)"
```

| Issue | Runs that `--issue` selects |
|---|---|
| #557 | all seven |
| #554, #648 | `events`, `trips`, `year` |
| #560, #561 | all but `year` |
| #235 | `events`, `trips` |

All seven runs took 65 minutes here for three builds. Use `--cpus` on another host, or `--cpus none` where there is no affinity.

If `main` changes what one of these queries means before #557 starts, B0 is stale: measure the new base with the same command and keep both.

## Limits

- **No kernel is measured**, scalar, bitmap or SIMD, because none exists.
- **The direct readers are not split.** Their 1.6 to 57 ms include opening the file and its footer. The capture has their tasks and threads, and no operator times.
- **A plan diff can say `unstable` for `pattern_*` without a change.** `search_pattern_count` projects its columns in an order that differs between calls. The partition queries do the same with their keys.
- **Four target partitions or one**, warm cache, one host. #681 owns the sweep over workers and chunk cuts, and #675 the native `GROUP BY` plans.
- **The workloads of a run keep one order in every block.**
