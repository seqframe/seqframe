# Agent Skill for SeqFrame

`seqframe/` is a Skill that teaches a coding agent to write SeqFrame queries: it reads `SKILL.md` first and the files in `references/` when it needs them. `evals/` holds twelve tasks that measure whether the Skill helps.

To use it, copy `skills/seqframe` to `~/.claude/skills/seqframe`, or to `.claude/skills/seqframe` in a project.

The Skill states the behavior of the installed package, 0.3.0, not of the v0.5 contract. [One evaluation](#results) found that the Skill saves an agent work; it could not show that it makes answers more often right.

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

| Measure | From |
|---|---|
| Right on the first script, and which known mistake was made | `check.py` |
| Rounds until right | session transcript |
| Names used that do not exist | transcript: `AttributeError`, "not yet supported" |
| Query executions and displays | `<task>.json.stats.json`, written by `run.py` |

The Skill and the tasks have one author and cover the same patterns. A good score shows that the Skill can be applied, not that it covers what users ask.

## Results

2026-12-27, Claude Haiku, SeqFrame 0.2.1 (the same code as 0.3.0), 12 tasks, three sessions per task with the Skill and three without:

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
- The last three rows cover 68 sessions; usage was not kept for the first four.
- Sessions with the Skill were told to read it, so this does not test whether its description makes an agent open it.
- Sessions without it could inspect the installed package. They were told to stay in their own directory, but session transcripts were not available to confirm that they did.
