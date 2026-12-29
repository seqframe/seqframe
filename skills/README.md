# Agent Skill for SeqFrame

`seqframe/` is a Skill that teaches a coding agent to write SeqFrame queries: it reads `SKILL.md` first and the files in `references/` when it needs them. `evals/` holds 30 tasks that measure whether the Skill helps. 13 to 30 are the harder ones; 25 to 30 take their setting, not their data or rules, from [tutorials](../tutorials) 04, 09, 17, 19, 21 and 27.

To use it, copy `skills/seqframe` to `~/.claude/skills/seqframe`, or to `.claude/skills/seqframe` in a project. Codex reads `.agents/skills/seqframe` in a project.

The Skill states the behavior of the installed package, 0.3.0, not of the v0.5 contract. [Evaluations](#results) with Claude Haiku, Sonnet and Opus found that the Skill saves an agent work; none could show that it makes answers more often right.

## Keeping it right

```bash
python tools/check_skill.py   # runs every example and compares its output
python tools/skill_api.py     # rewrites references/api.md after docs/reference/api.md changed
```

Neither runs in CI. v0.5 changes names the examples use, such as `count_if`, `power`, string `concat` and the one-lambda form of `group_ordered(...).agg`; `check_skill.py` then fails until the Skill is updated.

## Running the evaluation

Needs `seqframe`, `numpy` and `pyarrow`.

```bash
cd skills/evals
python make_data.py /tmp/seqeval/data
python private/oracle.py /tmp/seqeval/data /tmp/seqeval/private
python prompt.py 03-rebound     # the text to give to the agent
python run.py solution.py /tmp/seqeval/data /tmp/seqeval/results/03-rebound.json
python check.py /tmp/seqeval/private/answers.json /tmp/seqeval/results
```

`private/oracle.py` computes the answers in plain Python, without SeqFrame, so an error in the package cannot hide. It also computes what each usual mistake would give, so `check.py` can name the mistake. `private/solutions/` has a SeqFrame solution for each task.

Give a fresh agent session the prompt and the data directory only. It must not see `evals/private`, the answers or a checkout of this repository. Run its first script unchanged, then let it correct itself and count the rounds. Compare the same model with and without the Skill, at least three times per task, because single runs vary.

An agent that can run its script repairs it until it is right, so on tasks like these the final answer does not separate the two groups. To measure how often a script is right as first written, give the agent file tools only, a description of the input files with a few rows, and the Python source of the package; then run its script once.

| Measure | From |
|---|---|
| Right on the first script, and which known mistake was made | `check.py` |
| Rounds until right | session transcript |
| Names used that do not exist | transcript: `AttributeError`, "not yet supported" |
| Query executions and displays | `<task>.json.stats.json`, written by `run.py` |

The Skill and the tasks have one author and cover the same patterns. A good score shows that the Skill can be applied, not that it covers what users ask.

## Results

Every evaluation ran three sessions per task with the Skill and three without. The first two used Claude Haiku, the last one Haiku 5.5, Sonnet 5.6 and Opus 5.6. In all of them, the sessions with the Skill were told to read it, so none tests whether its description makes an agent open it.

### One attempt, tasks 13 to 30

2026-12-28, SeqFrame 0.3.0, with the Skill before three explanations that these failures led to: where to import `concat_ws`, the type names `cast` takes, and `is None` in a function that a lambda calls. What a `right` or `full` join does with its key and `references/application.md` were added too. None of this has been evaluated. The conditions are those of [the evaluation below](#one-attempt-tasks-13-to-24).

Each cell gives the sessions with the Skill, then those without. Calls, time and tokens are medians per session.

| | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| Script ran and was right, of 54 | 51, 45 | 54, 52 | 53, 53 |
| Tasks 13 to 24, of 36 | 35, 32 | 36, 34 | 35, 35 |
| Tasks 25 to 30, new, of 18 | 16, 13 | 18, 18 | 18, 18 |
| Tool calls | 8, 16 | 10, 14 | 13, 17 |
| Time | 64 s, 84 s | 30 s, 36 s | 37 s, 43 s |
| Tokens | 54,000, 99,000 | 64,000, 112,000 | 87,000, 137,000 |

- The Skill saves calls, time and tokens with every model (p < 0.001 for each, permutation within tasks). It has not been shown to raise correctness with any (Fisher's exact test, p = 0.12, 0.50 and 1.00).
- Sonnet and Opus solve almost all of these tasks without the Skill, so the tasks cannot show a gain in correctness for them. The room for one is with the smaller model.
- The four failures with Sonnet and Opus all came from a wrong use of SeqFrame. Two scripts, one of them written with the Skill, tested a Python value with `is None` in a function that a lambda calls, which SeqFrame refuses. The others were a join collision and `concat_ws` imported from `seqframe`.
- Compare the groups within a model, not the times of different models: Haiku ran in separate batches from the other two.

With Haiku:

- Before this evaluation the Skill gained four explanations: constant columns, name collisions in repeated joins, functions that refuse a window result, and the direction of `rename`. No session with the Skill failed on any of them. Three without it did: one on a constant column, two on a collision.
- The three failures with the Skill: `concat_ws` imported from `seqframe` instead of `seqframe.expr`, `cast(int)` instead of `cast("int64")`, and a wrong number. That script, for task 13, counted a signal on the first day that has an average, which the task rules out.
- The nine without it: three imports of `concat_ws`, two join collisions, a constant column, a `seqframe.read_parquet` that does not exist, `first()` without a declared order, and an expression around aggregates.
- The reference solution of task 27 needs a constant column, so that task favors a Skill that explains one.
- Both groups could see the request for this evaluation. It names the four gaps only as such, except `rename`, and lists the settings of the new tasks. The Sonnet and Opus sessions saw only a request to test those models too.

### One attempt, tasks 13 to 24

2026-12-28, SeqFrame 0.3.0, with the Skill before the four explanations above were added. The agent could read and edit files but run nothing, and its script was run once afterwards.

| | With the Skill | Without |
|---|---|---|
| Script ran and was right | 32 of 36 | 29 of 36 |
| Script failed on a wrong use of SeqFrame | 4 | 6 |
| Script ran, result did not match | 0 | 1 |
| Median tool calls per session | 9 | 16 |
| Median time per session | 77 s | 102 s |
| Median tokens per session | 65,000 | 104,000 |

- 32 against 29 is within chance (Fisher's exact test, p = 0.51). The saving in calls, time and tokens is not (p < 0.001 for each, permutation within tasks).
- The one result that did not match had every number right. It gave the month as 1 instead of 2026-01, which the task did not specify; the task text now does. No script computed a wrong number.
- The four failures with the Skill: a constant column, `derive(k=lambda r: 1)`; a join after an `asof_join`, which had already left a `<key>_right` column; a window result inside `coalesce()` in the same `derive`; and `rename(new="old")`, where the keyword form is `rename(old="new")`. The Skill mentioned the first only under whole-table aggregation and explained none of the other three.
- The six without it: two such join collisions, two expressions around aggregates that `agg` refuses, `.over()` on `max()`, and an import of `concat_ws` from `seqframe`, which does not export it.
- Both groups could see the request that led to this evaluation, which names whole-table aggregation and one-column window order as gaps in the Skill. The Skill had been corrected on both before these sessions.
- 36 earlier sessions were discarded, because their agents had more tools than intended. In a trial without the Skill in which agents could run their scripts, 12 of 12 ended right, 4 of them on the first script.

### Free to run and correct, tasks 1 to 12

2026-12-27, SeqFrame 0.2.1 (the same code as 0.3.0), with the Skill as it was before whole-table aggregation and one-column window order were added:

| | With the Skill | Without |
|---|---|---|
| Right in the end | 36 of 36 | 36 of 36 |
| First submitted script ran and was right | 29 of 36 | 26 of 36 |
| First script failed on a wrong use of SeqFrame | 4 | 8 |
| Mean tool calls per session | 8 | 13 |
| Mean time per session | 28 s | 42 s |
| Mean tokens per session | 56,000 | 63,000 |

- The tasks are too easy for this model to separate the two on correctness: no submitted script gave a wrong answer, and 4 against 8 failures is within chance. Only the saving in calls, time and tokens is clear.
- The other five first failures, three of them with the Skill, came from an ambiguous input path in the task text, not from SeqFrame.
- The last three rows cover 68 sessions, 33 with the Skill and 35 without; usage was not kept for the first four.
- Sessions without it could inspect the installed package. They were told to stay in their own directory, but session transcripts were not available to confirm that they did.
