# Agent Skill for SeqFrame

`seqframe/` is a Skill that teaches a coding agent to write SeqFrame queries: it reads `SKILL.md` first and the files in `references/` when it needs them. `evals/` holds twelve tasks that measure whether the Skill helps.

To use it, copy `skills/seqframe` to `~/.claude/skills/seqframe`, or to `.claude/skills/seqframe` in a project.

The Skill states the behavior of the installed package, 0.2.1, not of the v0.5 contract. No agent has been evaluated with it yet, so whether it helps is not known.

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
