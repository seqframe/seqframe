# Scheduled performance regression check

`benchmark-regression.yml` compares `main` with a promoted baseline once a week
and says whether it got slower or needs more memory (#600). The limits it uses
are measured on the machine of that run. Nobody chose them, and they are not
release budgets. It approves nothing, blocks no pull request and no release,
and replaces no correctness test.

It is built on the [cross-version benchmarks](BENCHMARK_CROSS_VERSION.md), which
build the revisions, measure them in alternation and check every result.

```bash
gh workflow run benchmark-regression.yml -f candidate=REV     # on GitHub
python benchmarks/crossver/regression_job.py --candidate commit:REV --controls --cpus 0,2,5,7 --out DIR   # the same here
```

`--workload GLOB` measures less. The controls are judged on `filter_project`, `group_sum` and `window_lag` at both sizes, so
`--controls` with a selection that lacks one of them ends with exit status 2 before anything is built.

It needs what the cross-version benchmarks need: git, uv, Python 3.13 or later
and cargo.

## What a run does

Everything happens in one job on one machine, in this order:

1. **Build** the baseline, the baseline's source twice more with other code
   placements, and the candidate. All are release builds.
2. **Calibrate**: three separate runs of the baseline, the baseline again and the
   two other placements.
3. **Check**: one run of the baseline, the baseline again and the candidate, and
   the [diagnostics](BENCHMARK_CROSS_VERSION.md#what-each-build-executed) of that run.
4. **Controls** (always when scheduled): builds and inputs with a known fault,
   to show that this very calibration would have noticed one.

The suite is `foundation`, in the equivalent lane. `regression_policy.json` holds
the plan, so suites that land later join by an edit there.

## How a limit is measured

Three things make a build look slower although its source is not:

- **Noise.** The baseline against itself shows it.
- **Code placement.** In #677, two builds differed by 7% to 12% in CPU time in functions
  with the same machine code at other addresses ([the experiment](https://github.com/seqframe/seqframe/pull/677#issuecomment-8213343502)).
  The same binary run twice never shows that. So the calibration also measures the baseline's source built with
  `-align-all-functions` at 32 and at 64 bytes: the same source, at other addresses.
- **Another machine.** Nothing measured on one says anything about another.

For each workload and metric (wall time, CPU time, peak RSS), the calibration
takes the ratio to the baseline in every block of every run. The **limit** is the
largest deviation among them in either direction, squared as a ratio: if the
worst block was off by 1.05, the limit is 1.1025.

The square is a setting of this check, not a budget. The largest of a few
deviations is no bound on the next one, so some margin is needed. It was tried on
data that it was not made from: two archived runs of #602, `events` and its replay, 24 workloads
with the same build twice. Limits from one run were held against the other, both ways, 144
comparisons in all:

| Rule | False alarms |
|---|---|
| Largest deviation of a run's ratio, squared | 48 |
| Largest deviation of a block's ratio | 24 |
| Largest deviation of a block's ratio, squared (used) | 3 |

That is with one calibration run of three blocks and no other placement. A check
has three runs of four blocks, with three pairs of builds in each.

**A metric stays advisory** if there were fewer than three calibration runs, if
no other placement was measured, or if any block of the calibration gave no ratio for it. Its
ratio is shown and never fails the check. If nothing could be calibrated, the verdict is
`advisory` and not `pass`.

**`check` makes the limits itself, from the calibration runs.** It takes their `run.json` files and no summary of them. `calibration.json` and
`calibration.md`, which `calibrate` writes, are reports: no verdict reads them. A calibration run that is missing, damaged or not
whole ends the check with `unreadable_input`, so lost evidence cannot turn a regression into an advisory. A workload that the calibration runs did not
measure is new, and advisory.

**Limits are used only between runs that can be compared.** [`compare`](BENCHMARK_CROSS_VERSION.md) decides that, on the baseline of both: for every two calibration
runs, and for each of them with the checked run. Where it refuses a ratio because of what the two runs are, no limit holds either. It refuses one for another suite, machine, Python or
dependency, engine layout or data, and for answers that contradict each other (within a workload's float tolerance, different results do not). Calibration runs that differ so are
`unreadable_input`, and a checked run that does is `incompatible_inputs`. The regression check adds only what a limit needs and a ratio does not:
the same number of blocks and the same baseline wheel. [Another store](BENCHMARK_CROSS_VERSION.md#peak-rss-and-storage), or one that is not
known, moves the peak RSS alone. Calibration runs that differ in it give no limit for the peak RSS. A checked run that differs in it is `incompatible_inputs` for
each calibrated peak RSS, and its timings are still judged.

The pilot's 3% and 5% ([BENCHMARK_AUTORESEARCH.md](BENCHMARK_AUTORESEARCH.md)) and the 20% once
suggested for CI are not used anywhere here.

## The verdict

A metric regressed if its ratio, the median over the blocks, is beyond the limit **and** every block is slower or larger than
the baseline's. A candidate that is merely no faster passes. That needs the ratio of every planned block, for the candidate and for the baseline against itself.
If one is missing, as when a CPU time is too short for the clock, a metric with a limit is `missing_metrics`, whatever the other blocks say.

`verdict.json` and `verdict.md` hold the decision, every ratio with its limit, and the digests of the run and
the calibration runs it came from. The first row that applies decides, and `problems` lists the others too:

| `reason_code` | Verdict | Exit | Meaning |
|---|---|---|---|
| `unreadable_input` | invalid | 2 | A file is missing or damaged, a calibration run is incomplete, the calibration runs cannot be compared with each other, or an option is wrong |
| `incompatible_inputs` | invalid | 1 | The run [could not be compared](#how-a-limit-is-measured) with those of the calibration, or has another baseline. `problems` says what differs and, if it is the store, that only the peak RSS was not judged |
| `invalid_baseline` | invalid | 1 | The baseline failed or gave a wrong result |
| `correctness_failure` | fail | 1 | The candidate gave a wrong result |
| `infra_failure` | fail | 1 | The candidate crashed, timed out or could not be installed |
| `missing_workloads` | fail | 1 | A calibrated workload was not measured |
| `unvalidated_workload` | fail | 1 | The candidate no longer answers a calibrated workload's question, or its record is incomplete |
| `missing_metrics` | fail | 1 | A calibrated metric lacks the ratio of a block, for the candidate or for the baseline against itself |
| `performance_regression` | fail | 1 | The median of the block ratios is beyond the limit, and every block is above 1. A single block may be within the limit |
| `budget_exceeded` | fail | 1 | Beyond an [approved budget](#approved-budgets) |
| `noisy_run` | invalid | 1 | The baseline is beyond its own limit, the blocks disagree, or the noise is larger than a budget |
| `advisory_only` | advisory | 0 | Nothing is calibrated |
| `no_regression` | pass | 0 | |

The names and the exit statuses are those of the pilot's gate where the meaning is the same. That gate has not changed.
A wrong result or a crash counts for every workload, calibrated or not.

**No old success survives.** `check` deletes the two verdict files before it reads anything, and writes an `invalid` one
if it cannot go on. The exception is a command line that cannot be parsed: it ends with exit status 2 and touches nothing. So decide by the
exit status. The job refuses an output directory that is not empty, and its artifact has the run and the attempt in its name.

**Plans are advisory.** The verdict lists the workloads whose
[plan or route](BENCHMARK_CROSS_VERSION.md#plan-diffs) changed (#671), and that never decides anything. The `plan` control shows the two
apart: another plan, and no regression.

## Approved budgets

The owner approved what some v0.5 features may cost, against the same build with the feature off
([Deliverable U](proposals/v0.5/review/history/m0-budget-closure.md), which applies D9; #528 has the open ones).
`regression_policy.json` lists those that are a ratio between two builds.

**None applies to the scheduled check**: none of these features is built yet, and no workload of the suite prices one. To judge a pull
request that adds one, compare it with its parent on a workload that exercises it, and name the budget:

```bash
python benchmarks/crossver/cli.py check DIR/run.json --base parent --again parent-again --candidate feature \
  --calibration DIR/calibration-{1,2,3}/run.json --placed placed-32 --placed placed-64 --budget M4-rolling-sum=rolling_sum --out DIR
```

The calibration runs have the baseline under the same two labels as the checked run.

The budget then replaces the limit on wall time for that workload. It is held against the ratio of the median times over all trials,
which is how Deliverable U states it. Everything else, the noise of the baseline included, is the median of the ratios of
the blocks. The two differ when blocks differ in speed, so the verdict names the one it used and shows both for a budget. CPU time and memory keep their measured limits.
Only the names in the file are accepted. If the noise is larger than the budget, the answer is `noisy_run`.

Three are left out because they are not a ratio of this kind: exact `quantile` is held to `percentile_cont`, rows that need 256 bits raise an
error today, and errors without failing rows must stay within noise, which the measured limit already says.

## Runner isolation

- **One job, one machine.** GitHub's hosted runners differ in CPU from job to job. So the calibration is made by the job that
  uses it and is not carried over, and `check` refuses one from another environment.
- **One at a time.** The workflow never runs beside itself, and nothing else runs in the job while it measures.
- **Never on a pull request or a push.** It has no secret and a read-only token.
- **A hosted runner is a virtual machine on a shared host.** Expect wide limits there. They are honest: a limit of 1.3 means
  that a slowdown of 20% cannot be seen on that runner. `other_cpu_cores` in the run shows only the load inside the machine.
- **For narrower limits** use a machine of its own, idle, with `--cpus` on separate physical cores. Do not attach a self-hosted runner to
  a public repository for this without deciding who may start jobs on it.

## Baseline and artifacts

The baseline is a commit, not a set of stored timings. Each run builds and measures it again beside the candidate, so the
machine, the compiler and the dependencies are the same for both. `regression_policy.json` names the commit, and its `baselines` list
is the history, the last entry being current.

**To promote a baseline**, open a pull request that appends an entry with the commit, the date and the reason. Put the verdict of the new commit against the old
baseline in its description.

- Promote after a release, or when a regression was accepted. Then name the issue that accepted it.
- Promote when the baseline no longer builds or no longer answers the suite.
- Never promote to turn a failed check green. Small regressions that each stay within the limit add up, and only an old baseline shows them.

**Artifacts** are kept for 90 days, also when the check fails. `regression/` has every run with its raw samples, the calibration, diagnostics, verdicts,
controls and build records. `store/wheels/` has every wheel that was measured, those of the controls included, each under the digest that the runs
state for it. Copy what an issue relies on into the repository or a release before then.

```bash
RUN=ARTIFACT/regression   # where the artifact was unpacked
# The verdict again, from its runs
python benchmarks/crossver/cli.py check $RUN/check/run.json --base base --again base-again --candidate candidate \
  --calibration $RUN/calibration-{1,2,3}/run.json --placed placed-32 --placed placed-64 --diagnostics $RUN/check/diagnostics.json --out AGAIN
# The report of the limits again
python benchmarks/crossver/cli.py calibrate $RUN/calibration-{1,2,3}/run.json --base base --again base-again \
  --placed placed-32 --placed placed-64 --out AGAIN
# The same wheels measured again, here those of the controls
python benchmarks/crossver/cli.py --store ARTIFACT/store run --like $RUN/controls/run/run.json --out AGAIN-controls
```

Name every calibration run, as here. A pattern such as `calibration-*` would pass over one that is gone, and fewer than three give no limit.

[`run --like`](BENCHMARK_CROSS_VERSION.md#replaying) takes each wheel from the store by its digest, and the unpacked `store` is one. The committed evidence of the local
run has no wheels, so only its verdicts can be made again.

## When a check fails

Start with `reason_code` in the job summary.

1. **The summary says not to use the verdict.** A control was not judged as it should be, so the check could not have been trusted to notice a fault either.
   Look at that control first. `clean` with `noisy_run` means a busy machine: run it again.
2. **`unreadable_input`, or no verdict.** An input cannot be used, or a step before the check failed. Read `problems` or the log; nothing was decided.
3. **`incompatible_inputs`.** `problems` names what differs. Calibrate again on this machine, with this Python and this store. The reason comes before all others, so look in `problems`
   for a wrong result or a regression too. If the answers contradict each other, one of the two runs has a wrong one: find out which before you calibrate again.
4. **`correctness_failure` or `infra_failure`.** Stop looking at timings. Find out why the result is wrong, and treat a silent wrong
   result as a [release blocker](reference/limitations.md) (#321).
5. **`invalid_baseline`, `unvalidated_workload`.** Did an API change on purpose? Then the suite needs an adapter or a new contract, and perhaps the baseline
   has to move.
6. **`noisy_run`.** Look at `other_cpu_cores` in the run and start the workflow again. If it repeats, the machine is not fit for this workload.
7. **`performance_regression`.** Do not start with a bisection:
   1. Run it again. A real regression returns on the same workload with about the same ratio.
   2. Did the plan change too? Then `diff` under `check/plans-candidate.md` says how, and that is the first suspect.
   3. Same plan, and only peak RSS? Look at what the operators hold, and at the
      [limits of a peak RSS ratio](BENCHMARK_CROSS_VERSION.md#peak-rss-and-storage).
   4. Same plan, and a tight per-row loop a little beyond its limit? Suspect placement. Two alignments are a sample and not every
      placement. Profile both wheels: if the extra time is in functions that did not change, say so in the issue and do not call it a regression.
   5. Otherwise bisect with `regression_job.py --candidate commit:REV --workload NAME`.
   6. Open an issue with the verdict, both commits, the artifact and the command. Whoever accepts the regression promotes the baseline.

## Evidence

Measured on 2027-01-01 in an LXC container on an i7-8700K that it shares with others, on four CPUs, with
`regression_job.py`, which is also what the workflow runs. Of its 1,059 processes, 19 ran beside more than one busy core. The
files are in [`crossver/results/regression`](../benchmarks/crossver/results/README.md#regression-the-scheduled-check-and-its-controls),
and `test_crossver_regression.py` makes the limits and verdicts again from them. The limits and verdicts were written again from the same raw
runs when the format and the controls of inputs changed in review. No limit, ratio or decision about a build changed.

**Noise.** [The calibration](../benchmarks/crossver/results/regression/job/calibration.md) of `8bf6645` gave 36 limits, from 1.058 to 1.805 with a median
of 1.213. Peak RSS mostly has the narrowest, and wall and CPU time of the 10,000-row workloads have the widest. So on this machine the check finds
any workload that takes twice as long, and hardly any that takes 10% longer.

**A neutral candidate passes.** `e9dec23` has the same package source as the baseline, built separately.
[All 36 metrics](../benchmarks/crossver/results/regression/job/verdict.md) are within their limits.

**[The controls](../benchmarks/crossver/results/regression/job/controls.md)**, each started beside the verdict of a check that had passed:

| Control | What is wrong with it | Judged |
|---|---|---|
| `clean` | nothing, in another wheel | pass |
| `slow` | `agg` runs twice | `performance_regression`: `group_sum` at 2.08 and 1.85 times the wall time, and nothing else |
| `memory` | holds 128 MiB more | `performance_regression`: peak RSS of `window_lag` at 2.15 and 2.62 times, no timing |
| `plan` | a filter that every row meets | pass, with two changed plans listed |
| `wrong` | other rows | `correctness_failure` |
| `dependencies` | cannot be installed | `infra_failure` |
| `missing-run`, `truncated-run` | the file of the run | `unreadable_input`, exit 2 |
| `missing-calibration`, `truncated-calibration`, `incomplete-calibration` | the file of one calibration run, or one process in it | `unreadable_input`, exit 2 |
| `incomplete-run` | one process is missing | `unvalidated_workload` |
| `incompatible-run` | another batch size and number of blocks | `incompatible_inputs` |
| `other-answer` | every build gives a result that the calibration runs contradict | `incompatible_inputs` |
| `unmeasured-blocks` | `slow` again, without a CPU time in three of four blocks | `missing_metrics` |
| `uncalibrated` | `slow` again, with one calibration run | advisory, exit 0 |

The `plan` control is not free: its filter costs 1.05 to 1.11 times the time, which is inside the noise.

**The case of #677** is `857a7f9` against `da9813d` on `pattern_count`, the accepted slowdown that placement explained.
The branch took [1.083 times the CPU time](../benchmarks/crossver/results/regression/case-677/verdict.md) at 1,000,000 rows. The source of `857a7f9` itself, only aligned to 32 bytes, took 1.10 to 1.13 times in
three runs, while the same wheel twice stayed within 1% (medians of a run; single blocks spread further). The check passes it. Without the aligned build, the limit for CPU time would have been
1.196, which also passes, but the peak RSS at 10,000 rows (1.026) would have been beyond its limit of 1.011: two wheels
differ in the library pages they map, and one wheel twice does not show that either.

## Limits

- **The workflow has not run on GitHub.** It can be started only once it is on `main`. The limits on a hosted runner, and how long a run takes
  there, are unknown. Here a release build took 12 to 14 minutes with two at a time, and everything after the four builds 13.
- **Two alignments are not all placements.** A third could be slower than both.
- **Six questions at two sizes**, warm cache, one layout. `ordering` and `boundaries` are not in the scheduled plan. The upgrade replay list of #675 is not in the
  repository yet; when it is, it joins through `regression_policy.json`.
- **36 metrics are tested at once.** Each may be a false alarm, so a failure asks for a second run before anything else.
- **The limits are only as good as the calibration is quiet.** A busy machine gives wide limits and then passes a slowdown. Read the limits with the verdict.
