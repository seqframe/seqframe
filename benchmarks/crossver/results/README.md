# Committed runs

Evidence for #599, #616 and #671, not a baseline and not a performance claim about a release.
Each directory holds a run with every raw sample, and the diffs computed from
it; `test_crossver_benchmark.py` checks that the diffs are what the runs give.
How to read them: [BENCHMARK_CROSS_VERSION.md](../../../docs/BENCHMARK_CROSS_VERSION.md).

`executed`, `executed-public` and `storage-*` were measured with the current worker. The other raw files
retain the earlier worker digests (`a5295552f38f5e36` for foundation, `8820f38503608923` for public). That worker digested each result
between trials, so later RSS peaks can include memory retained by validation.
It also timed grouped scalar planning inside execution, let a probe run before
`setup_s` in some builds only, and accepted float sums within 1e-9 where the
suites now ask for 1e-11. The reports were
regenerated using paired block ratios; the samples were not remeasured.
Remeasure with the current worker before using these builds as baselines.

Measured on 2026-12-24, unless a section says otherwise, in an LXC container
with 8 of the CPUs of an Intel Core i7-8700K. The container shares its host, so
expect more noise than on a machine of its own.

## `revisions`: the same build twice, and two revisions

`v0.1.0`, `v0.1.0` again and `main` at `062b840`, interleaved in one run of
6 blocks, so the A/A pair shows the noise of the comparison beside it.

- [A/A](revisions/diff-v0.1.0-again.md): identical builds differ by up to 9.6% in
  paired wall time (`group_sum`, equivalent lane), and by up to 1.24 times
  in one block (`group_sum`).
- [`v0.1.0` against `main`](revisions/diff-main.md): `sort_tail` takes 0.08 times
  as long at 1,000,000 rows, and 0.40 times at
  10,000, which is what #582 changed. The other wall ratios of the equivalent
  lane are within 10% of 1, about what the A/A shows. In the defaults lane
  `session_count` has 1.075, but its blocks range from 0.81 to 1.31, so it shows
  nothing; `pattern_count` has no ratio: since #573 the call needs a declared
  order, so the two builds answer different contracts.

```bash
python benchmarks/crossver/cli.py run --subject v0.1.0=tag:v0.1.0 --subject v0.1.0-again=tag:v0.1.0 \
  --subject main=commit:062b84045a8116339e57978762e7bb3aa70601ef --blocks 6 --out OUT
```

## `public-data`: the dataset catalog

[`v0.1.0` against `main`](public-data/diff-main.md) on New York's yellow taxi
trips of January 2023, from release `v0.1.0` of the catalog, pinned to its commit
and manifest digest. Measured on 2026-12-25. The catalog's tool downloaded the
prepared files from the release, and they have the digests the manifest states.
The upstream file was in the cache and was checked as well. Paired wall ratios differ
from 1 by up to 8%. The run has no A/A pair, so it cannot say whether any of that is more than
noise.

Release `v0.2.0` of the catalog has since replaced `v0.1.0`, and the suite pins it. The
prepared files are the same, byte for byte, but the pin is part of a run, so this
one is not comparable with later runs.

It is the second run on this data. The first was set aside for its
`other_cpu_cores`, not its ratios: something else on the host used more than one
core beside 22 of its 96 processes, up to 7.4. Here the most was 0.7.

The float sums of `zone_totals` came out with two to five different last digits
among the five trials of each process. Each of those results was judged.

```bash
python benchmarks/crossver/cli.py run --suite public --subject v0.1.0=tag:v0.1.0 \
  --subject main=commit:062b84045a8116339e57978762e7bb3aa70601ef --out OUT
```

The same data then worked with `--offline`. Changed or missing data stopped the
command before any measurement, with exit status 2 (paths and digests
shortened; the last line is from the preparation step alone, with an empty store):

```text
error: taxi-small-ordered: the prepared file in the cache has the digest d9c2331d…, but the pinned manifest states 7f699902…: …
error: taxi-small-ordered: the source yellow_tripdata_2023_01 in the cache has the digest 40120d30…, but the pinned manifest states 32df6f67…: …
error: taxi-small-ordered: the catalog's tool refused: CACHE_MISSING_OFFLINE: Prepared variant 'original' missing locally in offline mode: …
error: taxi-small-ordered: the store lacks the catalog commit 9aaaeba4717dbabde67416efc0062de1c9bd22b1; name a clone with --catalog
```

## `storage-*`: one wheel on two filesystems

The published 0.3.0 wheel, twice in each of three runs (#616), measured on
2026-12-29 one after the other on the same four CPUs with the current worker. The
A/A diffs beside each run have peak RSS ratios within 2% of 1. Across the
runs the peaks differ by up to 1.51 times:

- `storage-zfs`: the store on ZFS, after its libraries were dropped from the page
  cache with `posix_fadvise`.
- `storage-zfs-cached`: the same store, measured earlier, when another process
  had mapped every page of the dependencies.
- `storage-tmpfs`: the store on tmpfs.

Their `host.storage.store` was read from the store's own directory. Later runs
read it from the environments in it, which could be elsewhere.

What follows from them is in
[Peak RSS and storage](../../../docs/BENCHMARK_CROSS_VERSION.md#peak-rss-and-storage).

```bash
python benchmarks/crossver/cli.py --store STORE run --subject v0.3.0=wheel:WHEEL --subject v0.3.0-again=wheel:WHEEL \
  --workload filter_project --workload group_sum --workload session_count --workload filter_project_10k \
  --lane equivalent --cpus 0,2,4,5 --blocks 4 --out OUT
python benchmarks/crossver/cli.py compare storage-tmpfs/run.json --base-run storage-zfs/run.json --base v0.3.0 --candidate v0.3.0
```

## `executed`: what each build ran

Evidence for #671, measured on 2026-12-30: `main` at `857a7f9`, the same build again, the branch of #671 at
`da9813d` and `v0.1.0`, in 4 blocks of the foundation suite. `run.json` has the raw samples and
`diagnostics.json` the plans, routes and operator metrics of the same wheels, taken next to it. Every result
is valid, except that `pattern_count` of `v0.1.0` in the defaults lane is unverified: its contract
defines no single answer. `test_crossver_diagnostics.py` checks that the plan diffs are what the diagnostics give.

- **Only the branch can say what it executed.** All 24 of its records are `captured`, and the
  fingerprints of the trials agree in each. The other three builds have no capture: 16 records each hold the plan
  they show for a stream, and the 8 of `session_count` and `pattern_count` are `unavailable`.
- **[Plans of `main` against `v0.1.0`](executed/plans-v0.1.0.md)**: only `sort_tail` differs. Both sort the
  whole input once. `v0.1.0` does it as a `TopK` with a fetch of every row and skips to the last 5 with `GlobalLimitExec`;
  `main` keeps the last 5 with `TailExec`, whose sorted input has no fetch. That is what #582 changed.
  **[Against the branch](executed/plans-branch.md)** no plan of a stream differs.
- **Requested is not observed.** Pinned to 4 partitions, `pattern_count` ran 10 tasks on 8 threads:
  its direct reader uses the whole pool. The default layout asks for 8, and `group_sum_10k` returned rows from 2 at most.
- **Aggregation.** `group_sum` runs as `Partial` and `FinalPartitioned` with a hash exchange between them. At 4 partitions
  the partial stage turned 1,000,000 rows into 20 for 5 groups, since each worker has its own. No row was
  skipped and nothing spilled. [What that says about a strategy](../../../docs/BENCHMARK_CROSS_VERSION.md#what-the-counters-say-about-an-aggregation-strategy).
- **Capturing** changed the median wall time by -13% to +17%, which is mostly noise.

What it does not show:

- **The host was busy.** Other processes used up to 3.7 cores, so distrust small ratios.
  [The same build twice](executed/diff-main-again.md) differs by up to 12% in paired wall time.
- **`pattern_count` took [1.087 and 1.076 times](executed/diff-branch.md) as long on the branch** as on `main` at
  1,000,000 rows, in the equivalent and the defaults lane, against 0.979 and 1.008 for the same build twice. The cause is not established.
- The capture is newer than `main` and `v0.1.0`, so their direct readers and metrics are not known.
- **The diagnostics were taken before `diagnose` compared the interpreter with the run's**, here and in `executed-public`. The run
  records Python 3.13.18, numpy 2.4.4 and pyarrow 26.0.1 for all four builds. The observed processes ran the same wheels with the same
  lock on the same host minutes later, but which Python and packages they had was not kept, so it cannot be checked now.

```bash
python benchmarks/crossver/cli.py run --subject main=commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2 \
  --subject main-again=commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2 \
  --subject branch=commit:da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7 --subject v0.1.0=tag:v0.1.0 --blocks 4 --out OUT
python benchmarks/crossver/cli.py diagnose OUT/run.json --out OUT
# The committed diffs again, from the committed files
python benchmarks/crossver/cli.py plans benchmarks/crossver/results/executed/diagnostics.json --base main --candidate branch
```

## `executed-public`: what each build ran on public data

The public half of the evidence for #671, measured on 2026-12-30 with the same four wheels as `executed`, in 4 blocks
of the public suite. The data is release `v0.2.0` of the catalog at the commit the suite pins; the prepared files were
downloaded from the release and have the digests its manifest states. All 192 results are valid.

- **`zone_runs` does not use the direct reader.** On the branch the route `parquet_group_count` is `not_eligible`
  ("the predicate has no fused form") in all 4 records. A window in one partition reads the file through a
  `SortPreservingMergeExec` that takes the order `assume_sorted` declares; nothing sorts. The file is sorted and the
  query is a group count, so neither says which route ran.
- **`zone_runs` takes [2.6 to 3.2 times](executed-public/diff-v0.1.0.md) as long on `v0.1.0`** as on `main`, and up to
  4.1 times the peak RSS at 3,066,766 rows. #578 replaced the evaluator in between, which fits, but neither build can say
  what it executed, so the diagnostics do not show it. The other wall ratios are within 9% of 1.
- **[The branch](executed-public/diff-branch.md) is within 5% of `main`**, as is [the same build twice](executed-public/diff-main-again.md).
- **[No plan of a stream differs](executed-public/plans-v0.1.0.md)** between `main`, the branch and `v0.1.0`, compared as text.
  The 12 records of the branch are `captured`, with one fingerprint per record; of the others,
  the 12 of `zone_runs` are `unavailable`.
- **Aggregation.** At 4 partitions the partial stage of `zone_totals_large` turned 3,066,766 rows into 991 for 257 zones, and
  at 8 into 1,932: the zones straddle the workers. No row was skipped and nothing spilled.
- **Capturing** changed the median wall time by -6% to +5%.

It is the second run. The first was set aside for its `other_cpu_cores`, not its ratios: something else on the host used
up to 7.3 cores for most of its last two blocks. The rule for the next one was fixed before it started: at most 5% of
the processes beside more than one busy core. It had none, and at most 0.9.

The capture is newer than `main` and `v0.1.0`, so their routes and metrics are not known here either.

```bash
python benchmarks/crossver/cli.py run --suite public --subject main=commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2 \
  --subject main-again=commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2 \
  --subject branch=commit:da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7 --subject v0.1.0=tag:v0.1.0 --blocks 4 --out OUT
python benchmarks/crossver/cli.py diagnose OUT/run.json --out OUT
```

## `ordering`: a small run for the tests

Four workloads of the `ordering` suite, version 2, on `main` at `e9dec23`, twice, with two blocks of one trial at 8 partitions and batches of 256
rows (#669). `test_crossver_ordering.py` makes `matrix.md` again from it. It is too short to compare times.
The measurements are in [BENCHMARK_ORDERING.md](../../../docs/BENCHMARK_ORDERING.md).

`ties_filter_stream` is wrong on purpose: `filter` after `collect()` does not keep the order of tied rows (#585), and a wrong
answer has no time. An edit of the suite does not call for a new run here, because the tests take the run's own digest for the current one.

```bash
python benchmarks/crossver/cli.py run --suite ordering --subject main=commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4 \
  --subject main-again=commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4 --lane equivalent --cpus 0,2,5,7 \
  --blocks 2 --warmups 1 --trials 1 --target-partitions 8 --batch-size 256 --workload trace_zone_size_memory \
  --workload ties_filter_stream --workload opposite_order --workload files_overlapping_sort --out OUT
python benchmarks/crossver/cli.py diagnose OUT/run.json --out OUT
python benchmarks/crossver/order_matrix.py OUT --out OUT/matrix.md
```

## `boundaries`: the consumers of ordered boundaries

B0 of #602, measured on 2027-01-01: `main` at `8bf6645`, the same build again and `v0.3.0`, in seven runs of the `boundaries` suite on public and
made-up inputs. `partitions` and `edges` are of version 2 of the suite, the others of version 1. All 1,134 processes gave the independent answer. What the numbers say is in
[BENCHMARK_BOUNDARIES.md](../../../docs/BENCHMARK_BOUNDARIES.md).

Each directory has the report of one run. The raw samples, diagnostics, plans and diffs of all seven, and of a replay of `events`, and the files of suite version 1 are in
`evidence.tar.xz`, because they are 21 MB unpacked. `test_crossver_boundaries.py` checks the archive against the digests in
[`boundary_runs.json`](../boundary_runs.json) and makes the diffs and reports again from it.
`edges` is there for its answers: 9 of its 144 processes ran beside more than one busy core, so do not read its times.

```bash
python benchmarks/crossver/order_replay.py --suite boundaries edges events trips partitions year fragmented made \
  --subject main=commit:8bf664543477d4d71a5a36ee6b3bcbd33c76381f \
  --subject main-again=commit:8bf664543477d4d71a5a36ee6b3bcbd33c76381f --subject v0.3.0=tag:v0.3.0 --out OUT
```

## `regression`: the scheduled check and its controls

Evidence for #600, measured on 2027-01-01. What it shows is in
[BENCHMARK_REGRESSION.md](../../../docs/BENCHMARK_REGRESSION.md#evidence).

- `job`: one whole run of `regression_job.py` with the baseline `8bf6645` and the candidate `e9dec23`: the limits, the verdict and the 16 controls.
- `case-677`: `857a7f9` against `da9813d` on `pattern_count`, with `857a7f9` aligned to 32 bytes as the other placement.

The raw runs, diagnostics, build records and every verdict are in `evidence.tar.xz`. `test_crossver_regression.py` makes the limits, verdicts and
reports again from it, and judges every control again. The reports of the limits are in version 4 of their format and verdicts in version 3, made from the raw runs of that day,
which are as they were measured. The controls that are inputs are made from those runs, so they were made again too.

```bash
python benchmarks/crossver/regression_job.py --candidate commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4 --controls --cpus 0,2,5,7 --out OUT
```

## `broken-inputs`: wheels, good and broken

`v0.1.0` against three wheel files, at 10,000 rows. The broken ones are made
from the good one with `faults.py`.

- [A good wheel](broken-inputs/diff-main-wheel.md): compared like a revision. Its
  commit is known because the same store built it.
- [Broken behaviour](broken-inputs/diff-broken-behaviour.md): a wrong result, a
  failure, an unsupported workload and an equivalent adapter, side by side. Only
  the last and the untouched workloads have ratios.
- [Impossible dependencies](broken-inputs/diff-broken-dependencies.md): the
  environment cannot be made, so nothing was measured.

```bash
python benchmarks/crossver/faults.py GOOD.whl FAULTS
python benchmarks/crossver/cli.py run --subject v0.1.0=tag:v0.1.0 --subject main-wheel=wheel:GOOD.whl \
  --subject broken-behaviour=wheel:FAULTS/behaviour/GOOD.whl \
  --subject broken-dependencies=wheel:FAULTS/dependencies/GOOD.whl --workload '*_10k' --blocks 2 --out OUT
```

Inputs that name no usable build stop the command before any measurement, with
exit status 2:

```text
error: ltseq-0.1.0-cp313-abi3-linux_x86_64.whl: ltseq/__init__.py does not match the wheel's RECORD
error: ltseq-0.1.0-cp313-abi3-linux_x86_64.whl is not a readable wheel: File is not a zip file
error: the repository has no tag v9.9
```

With the checkout's `py-ltseq` added to a measured environment through a `.pth`
file, every process refused to run and reported an environment mismatch:
`sys.path entry $REPO/py-ltseq also holds an ltseq`.
