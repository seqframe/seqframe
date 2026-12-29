# Change-aware CI and the fail-closed gate

Issue #442 (CI-09 of EPIC #433) asked for two things: CI that runs less on
changes that cannot affect what it checks, with a conservative path
classification where anything unknown runs everything; and one gate check
that aggregates the jobs and fails closed. It also set the limit: no
skipping of #329's full suite on every pull request, or of another approved
gate, without the owner's explicit approval, and no change to required
checks or rulesets. If no safe skip policy exists, the issue asks for the
design and the evidence against adopting one.

This page records what was done, after the fact:

- `ci.yml` has a `ci-gate` job that passes only when every other job the
  change needs succeeded. Since 2026-12-17 it is the one check `main`
  requires ("Required" below).
- On 2026-12-26 the owner moved the macOS jobs out of `ci.yml`, and so out
  of the gate ("macOS runs outside the gate" below).
- Until 2026-12-28 no job was skipped on any change, because every job is an
  approved gate and the saving looked small. On that day the owner approved
  skipping them for changes to documentation alone, so that such pull
  requests merge sooner ("What a documentation change runs" below).
- `tools/ci_changes.py` holds the path rules that decide it, with tests, and
  measures them against `main`'s history. `tools/pytest_file_audit.py`
  checks them against the files the tests open, wherever CI runs the tests.

## The gate

`ci-gate` needs every other job but `ci-report`, runs with `if: always()`,
and hands GitHub's `needs` context to `tools/ci_gate.py` with the list of
jobs it expects and the jobs each decision of `changes` skips:

| A job's result | Gate |
| --- | --- |
| `success` | passes, if every other job passes too |
| `failure` | fails |
| `cancelled` | fails |
| `skipped` | passes only if `changes` succeeded and its decision skips this job (`--may-skip`), else fails |
| anything else, or none | fails |
| missing from `needs` | fails |
| in `needs` but not expected | fails: the gate's two lists disagree |

**Why `always()`.** GitHub reports a skipped job's check as successful, and
a skipped required check does not block a merge. Without `always()`, a
failure in any job the gate needs would skip the gate, and a required gate
would then read as passing. With it, the gate runs on every run, cancelled
ones included, and turns every result other than `success` into a failure, except
a skip the change's own decision allows.

**Why two lists.** `needs` decides what the gate waits for and what GitHub
reports to it; `--expect` is what the tool demands to see. A job added to
`ci.yml` but not to the gate would not be checked at all, so
`test_ci_gate.py` requires `needs` to name every other job of the workflow
and `--expect` to repeat it exactly. At run time, a job expected but absent
from `needs` fails the gate, and so does one present but not expected.

**What would hide a failure.** `continue-on-error` on a job makes its
failure read as success to the jobs that need it, and on a step makes the
job succeed. `ci.yml` uses neither, and `test_ci_gate.py` keeps it so.
`release.yml` used it for the non-gating abi3 experiment until #476 made
abi3 the release's only wheel; the gate still covers `ci.yml` only.

**A stable name.** The gate has no matrix and no display name, so its check
is named `ci-gate` and stays so. No existing job was renamed, removed or
changed, so every check name the repository had before is unchanged.

**What it costs.** One `ubuntu-latest` job per run that checks out the
repository and runs a standard-library script with the runner's own
`python3`; it was not timed on GitHub. GitHub documents that `always()`
runs a job even after its run is cancelled, so a run cancelled by a newer
push (#438) should still start the gate, which fails: a superseded commit
then shows a failed `ci-gate` beside its cancelled jobs. That is the price
of the `always()` above.

**Required.** When this page was written the repository had no rulesets
and `main` had no branch protection (#434's collection,
`docs/CI_CONCURRENCY.md`), so no check was required, and #433's guardrails
left requiring `ci-gate` to the owner. On 2026-12-17 the owner required it
alone, through the ruleset `main: require ci-gate` (id 29856371):

- it applies to the default branch and names `ci-gate` as reported by
  GitHub Actions, so a check of that name from another app does not count;
- it does not require a pull request's branch to be up to date with
  `main`;
- it has no bypass list, so an administrator cannot merge past a failing
  gate either. Merging anyway means disabling the ruleset for that merge.

A pull request merges only once `ci-gate` passes, and a direct push to
`main` is refused unless its commit already has a passing `ci-gate`. The
jobs' own checks are not required, so adding, removing or renaming a job
needs no ruleset change, only the gate's two lists.

## macOS runs outside the gate

Until 2026-12-26 `ci.yml` ran the suite on macOS on every pull request and
push to `main` (#329), and the gate required it. On that day the owner
decided that macOS runs only on a version tag and by hand. The jobs moved
to `macos.yml`. On 2026-12-28 the owner added a daily run on `main`, for days
with new commits ("The daily run" below).

**Why.** Of the 40 latest runs of `ci.yml` before the change, 6 failed. In 4
of those the only cause was that both `macos` jobs were cancelled after 15
minutes with no step run: GitHub had not given them a runner. The gate
counts a cancelled job as a failure, as it must, so each blocked a merge, or
left `main` red, until someone re-ran it.

**What is given up.** Of the other two, one failed on both platforms. In the
other (run 50863036550, for #582) four cases of `test_lazy_tail.py` failed on
macOS alone, the same four on both Python versions, all at a partition count
of twice the CPU count. That was no runner problem, and the pull request
would now merge with it. Such a failure is found by the next daily run, among
the commits merged since the one before it, or sooner by a manual run.

**The daily run.** It starts at 11:17 UTC on `main`'s latest commit. Its
`new-commits` job skips the suite when `macos.yml` already finished on that
commit, whatever started that run and whether it passed; a cancelled run does
not count. So a failure is reported once and re-run by hand, and a commit
tested by hand or by its tag is not tested again. The job asks about the
commit and not about the last 24 hours because GitHub can delay or drop a
scheduled run, and a time window would then miss merges. If the job itself
fails, the suite runs. GitHub disables the schedule of a public repository
after 60 days without activity in it.

A run still queued or in progress does not count either, so a commit is
tested twice when a tag or manual run overlaps the daily one. If it counted
and was then cancelled, the daily run that had skipped for it would count from
the next day on, and the commit would never be tested. Waiting for the other
run would avoid the second suite, but hold a runner for as long as that run
takes, for an overlap that should be rare.

Only a run's first attempt asks. A re-run is someone's request to test the
commit, and it would otherwise find the next day's run, which skipped the
suite because of the very failure being retried, and pass without testing.

Any commit counts as new, documentation included. This run is no gate, so
skipping documentation would risk little, but it would also save almost
nothing: from 2026-11-28 to 2026-12-28 `main` had new commits on 27 days,
counted from one 11:17 UTC to the next, and on none of them were all the
changes `docs-only` by the path rules below. It would also need a harder
question than whether this commit was tested: everything changed since the
last commit whose suite really ran, or code merged before a documentation
commit would be missed. Days with only documentation becoming common, or
macOS runners becoming scarce, would be a reason to look again.

**Why another workflow and not a skipped job.** With `--may-skip` the gate
would have to accept a `macos` job that did not run, which it exists to
refuse. A manual or tag run of `ci.yml` would also report a second
`ci-gate` on the commit, so a missing macOS runner could turn a pull
request's required check red again. `macos.yml` has no job of that name.

**What a tag does not wait for.** `release.yml` publishes after its own
tests, the suite on the macOS wheel among them, and not after `macos.yml`.
Clippy on the macOS-only code, the Rust tests on macOS and the skip
comparison are only in `macos.yml`, so it is run by hand on `main` before
tagging.

**The release rehearsal.** `release.yml` also runs on a pull request that
changes the packaging files it lists. It leaves macOS out there too, though
the gate never required it. A change to the build of the macOS wheel is
therefore rehearsed by a manual run of `release.yml` on its branch, which
builds and tests every platform and publishes nothing.

## What a documentation change runs

The owner approved this on 2026-12-28. The `changes` job sorts the changed
paths by the rules below, and its decision picks the jobs:

| Decision | When | Jobs beside `changes` and `ci-gate` |
| --- | --- | --- |
| `docs-only` | every path is documentation no check reads | none |
| `docs-checks` | every path is documentation, and tests read some of it or the change removes some of it | `docs-checks` |
| `full` | anything else, or anything unclear | `build-and-test`, `memory-harness` |

**Why a job for the middle case.** Half of the documentation pull requests
touch a page a test reads: the reference, the known limitations, the v0.5 proposal or
the README. Of the 73 commits on `main` from 2026-11-28 to 2026-12-28, 6 are
`docs-only` and 6 more `docs-checks`. Skipping only the first group would
leave half of these pull requests waiting for the whole suite, and skipping
the second without its tests would merge a stale generated page or a broken
README example. `docs-checks` builds the extension from `build-and-test`'s
cargo cache and runs the tests in `DOCS_TESTS` (`tools/ci_changes.py`), whose
440 tests take under 20 s locally with four workers. With a cold cache the
build still takes 10-15 minutes. A pull request that changes `README.md` also starts
`release.yml`, as before; the gate does not wait for it.

**How it fails closed.** An empty change, an unknown path, a diff git cannot
produce and any event other than a pull request or a push are `full`. If
`changes` itself fails, the jobs that need it are skipped and the gate,
which then allows no skip, fails. A pull request's diff is its merge commit
against the base it would merge into; a push to `main` is compared with the
commit before it, and a push of several commits is `full`, since the shallow
checkout lacks its base. Each skip is a job's `if`, never a `paths-ignore` on
the workflow: a workflow that does not run leaves a required check pending
forever.

**How the rules stay true.** A new test that reads a page would otherwise be
skipped, silently, by every later change to that page. So each full run
records which test opened which tracked file, and the audit after the suite
fails when a test read a page the rules call unread, or read a page they call
read without being in `DOCS_TESTS`. The pull request that adds such a test
fails there and updates the rules. The audit sees only Python's `open`: a
file a Rust test compiles in is found by `test_ci_changes.py` instead
(`trade-offs.md`, which `src/rule_inventory.rs` includes, is `full` for that
reason), and a page read only by a subprocess is still found by review alone.
`docs-checks` runs the same audit: an edit to a page the tests read can add a
link to an anchor of an unread page, which the link test then opens. Without
the audit that pull request would pass, and the next full run would fail.

**Removed pages.** The link test in `test_api_reference.py` only asks whether
a link's target exists, which opens nothing, so the audit cannot see that it
depends on a page such as `docs/USER_MODEL.md`. Removing a page no check
reads, or renaming it, is therefore `docs-checks` and not `docs-only`, linked
or not. Working out which pages are linked would let a few removals skip the
tests, but would repeat the test's link parsing in the rules, and removals
are rare: this rule changes the decision for none of the 73 commits above. A
new test outside
`DOCS_TESTS` that only asks whether a page exists is left to review.

**What is given up.** A documentation change is tested on Python 3.13 only,
and formatting, clippy, pyright, the tutorials and the memory harness do not
run on it. None of them reads the paths the rules call documentation.

A merge queue would need a `merge_group` trigger first: without one the
required `ci-gate` never reports for the queue. That fails closed, but it
blocks every merge.

## Why no job was skipped before

This section is the argument of 2026-12-08 against a skip, kept as it was
made. The owner's decision above replaces its conclusion; its warning about
misjudged documentation is why the audit now runs in CI.


The jobs and what approved them, when this was written; the two macOS rows
are in `macos.yml` now:

| Job | What it gates |
| --- | --- |
| `build-and-test` | formatting, clippy, Rust tests, pyright, the full Python suite on Linux for 3.13 and 3.14, the tutorials |
| `macos` | the full Python suite on macOS for 3.13 and 3.14, Rust tests (#329) |
| `platform-skips` | that macOS skips nothing Linux runs (#329) |
| `memory-harness` | the peak-memory budgets of contract row R3 (#274) |

Each is a gate the owner approved, and #329 runs the full suite on every
pull request. Skipping any of them on any change is therefore outside what
this issue may decide. The question the issue leaves open is whether a
policy would be worth asking for, and the evidence says not yet:

**How many changes would qualify.** `python tools/ci_changes.py history
cb73981` classifies every first-parent commit of `main` (every pull request
is squash-merged, so one commit is one pull request) with today's rules.
Of 243 commits from 2026-01-09 to 2026-12-08, 11 (4.5%) touch only
documentation no check reads; of the last 100, from 2026-10-11, 3 do. A
skip would save at most a whole run on each push to such a pull request:
about 162 Linux and 124 macOS runner minutes for one full run (#662,
`docs/CI_CONCURRENCY.md`). At the recent rate that is one or two such pull
requests a month, while every other pull request runs as it does now.

**How easily "documentation" is misjudged.** A naive rule that every
Markdown file or anything under `docs/` is documentation would have counted
8 more of those commits as documentation-only. One added Markdown under
`.opencode/`, a path no rule names. Each of the other 7 touched a file a
check reads today:

- three changed the v0.5 contract pages, which
  `py-seqframe/tests/literal_grid/test_contract.py` reads to grade the literal
  grid. One of them, `2c2a810` (#405, 2026-11-15), landed after that test
  (`a649a23`, 2026-11-11), so a skip would have skipped the check of
  exactly what it changed. The other two predate the test;
- four changed `README.md`, which is the package's long description, and
  whose Installation line `test_release_tools.py` and `release.yml`'s
  Quickstart run. These four predate those checks.

So the rules change as checks are added, which is the risk a skip policy
carries: a new test that reads a page the rules call documentation makes
every later change to that page skip the test that reads it, silently.

## The path rules

`tools/ci_changes.py` sorts each path by the first rule it matches:

- **Documentation no check reads**: Markdown under `docs/` except the pages
  below and under `skills/`, `CHANGELOG.md`, `CONTRIBUTING.md`,
  `CODE_OF_CONDUCT.md`, `SECURITY.md`, `AGENTS.md`, `CLAUDE.md`, and the
  issue forms in `.github/ISSUE_TEMPLATE/`.
- **Documentation tests read**: `docs/proposals/v0.5/` (the literal grid's
  contract test, the API inventory `tools/api_reference.py` reads, and the
  anchors `docs/api.md` links to), `docs/reference/` (the generated API
  reference and support matrix and the known limitations, #327),
  `docs/api.md`, `docs/api.cn.md` and `docs/README.md` (their links are
  checked), `docs/archive/` (checked to stay frozen) and `README.md`
  (Quickstart, Installation line, links).
- **Everything else** (`full`): source, the Python package and its stubs
  and tests, `Cargo.toml`, `pyproject.toml`, `pyrightconfig.json`, both
  lockfiles, workflows, `tools/` (CI runs them and tests load them),
  `tutorials/` (executed, and their Markdown checked), `benchmarks/`,
  `examples/` and `data/` (tests load or run them, some of their Markdown
  included), `LICENSE` (packaged),
  `docs/proposals/v0.5/review/trade-offs.md` (compiled into a Rust test),
  and any path no rule names, such as a new top-level file or a non-Markdown
  file under `docs/`.

A change is `docs-only` only when every path is in the first group, and
`docs-checks` when every path is in the first two, or when all are in the
first and the change removes one. A
change with no paths, one with any other path, or a diff git cannot produce (an all-zero
base, as a new branch's push has, or a commit the checkout lacks) is
`full`. The diff splits renames (`--no-renames`), so moving a source file
into `docs/` counts the source path it removes, and renaming a page counts
as removing its old name. Paths are read
NUL-separated, so a name with quotes or tabs is read whole.

**How the documentation dependencies were audited.** By reading: every
test, tool and workflow was searched for paths into `docs/`, the top-level
files, `benchmarks/`, `examples/`, `data/` and `tutorials/`. And by
running: `tools/pytest_file_audit.py` records every tracked file a test
process opens through Python, and `ci_changes.py audit` fails if any of
them is on the documentation list.

The first such run, before CI made one on every full run: the whole Python suite (`pytest py-seqframe/tests/
-n 6`, the memory harness deselected as by default) and `pytest
tutorials/`, on Linux with Python 3.13, on 2026-12-08, at `cb73981` with
this change applied. Its processes opened 391 tracked files. The only
documentation among them is what the rules already run in full: the 16
pages of `docs/proposals/v0.5/contract/`, `review/impact-map.md` and
`README.md`. Nothing on the documentation list was opened, and
`ci_changes.py audit` passed. The rest were the package and its tests,
`src/` (tests that scan the Rust source), the two workflows, `Cargo.toml`,
`pyproject.toml`, five tools, benchmark scripts, `examples/country.py` and
the 56 notebooks.

#327 added `test_api_reference.py`, which reads `docs/reference/`, the API
entry pages, `docs/README.md`, the archives and the pages of
`docs/proposals/v0.5/` whose anchors those pages link to; the rules above
moved them to `full` in the same change. That test alone, run under the hook
at `e5ca1f0` with the change applied, opened 55 tracked files, and
`ci_changes.py audit` passed. The whole suite was not rerun for this.

The hook sees only Python's `open`. Arrow, DataFusion and the extension
read data files natively, and a subprocess (a notebook kernel, an example
script a test runs) is not hooked; all of those read paths outside the
documentation list today, which the reading audit covers.

## Faster feedback without skipping

The first signal a pull request gets today is the first job that fails.
Formatting is checked early in `build-and-test` (after the toolchain and the
cargo cache are set up), but pyright, the suite and the tutorials come
after the extension is built. A job meant to fail within minutes, without
building the extension, could run `cargo fmt --check`,
`tutorials/render_markdown.py --check` and the tests of the CI tools and
workflows, whose subjects need no extension (they would have to run
without the suite's `conftest.py`, which imports it). It is not added here:
as an extra job it adds runner minutes, against #434's target of no
increase per run, and moving those checks out of `build-and-test` changes
what an approved job checks. Neither was measured; the gain is the time
from a push to a formatting or workflow failure, which #434's baseline can
measure once someone proposes the job.

## Not yet observed on GitHub

- The skip itself: how long a `docs-only` and a `docs-checks` run take, and
  that the gate passes on each. GitHub documents that a job's `if` is
  evaluated before its matrix, so a skipped `build-and-test` should be one
  skipped job rather than one per Python version.
- The gate's behaviour on a real run: passing on a green run, failing on a
  run where a job failed or was cancelled. GitHub's `needs` for a matrix
  job is one result for all its entries (`failure` if any failed); that is
  GitHub's documented behaviour, not seen here.
- How a required `ci-gate` treats a cancelled run, a re-run and a
  close-and-reopen. Now that it is required, any pull request can test this
  with the steps in `docs/CI_CONCURRENCY.md` ("Required checks").

## Decisions for the owner

1. Whether to require `ci-gate`, alone or beside the jobs' own checks. As
   the only required check it lets jobs be added or renamed without a
   ruleset change, because the gate's lists move with the workflow.
   Decided on 2026-12-17: `ci-gate` alone ("Required" above).
2. Whether any job may skip on a documentation-only change. The
   recommendation was no, for the reasons under "Why no job was skipped
   before". Decided on 2026-12-28: skip them ("What a documentation change
   runs").
