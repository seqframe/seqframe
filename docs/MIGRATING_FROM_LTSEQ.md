# Migrating from LTSeq to SeqFrame

[中文版](MIGRATING_FROM_LTSEQ.cn.md)

SeqFrame is the new name of LTSeq. This page is for code written against `ltseq` 0.1.0, the only LTSeq release on PyPI. The rename needs only edits to names; the few behavior changes made since 0.1.0 are [listed separately](#what-else-changed-since-010).

SeqFrame has no release yet: 0.3.0 Public Preview will be the first. Until then, [build it from source](../README.md#installation).

## What to change

| | LTSeq 0.1.0 | SeqFrame |
|---|---|---|
| Distribution | `pip install ltseq` | `pip install seqframe` |
| pandas extra | `ltseq[pandas]` | `seqframe[pandas]` |
| Import package | `import ltseq` | `import seqframe` |
| Table class, also in annotations | `LTSeq` | `SeqFrame` |
| Base exception | `LTSeqError` | `SeqFrameError` |
| Repository | `github.com/Lychee-Technology/ltseq` | `github.com/seqframe/seqframe` |

Every other public name is the same, including `NestedTable`, `LinkedTable`, `PartitionedTable`, `SortRequiredError`, `SchemaMismatchError` and `ColumnNotFoundError`. Import them from `seqframe`.

```python
# Before
from ltseq import LTSeq, LTSeqError

def load(path: str) -> LTSeq: ...

# After
from seqframe import SeqFrame, SeqFrameError

def load(path: str) -> SeqFrame: ...
```

In a git checkout with no uncommitted changes, this command makes the edits in Python files. Review the diff afterwards:

```bash
git grep -lzE 'LTSeq|ltseq' -- '*.py' '*.pyi' '*.ipynb' \
  | xargs -0 perl -pi -e 's/\bLTSeq/SeqFrame/g; s/\bltseq\b/seqframe/g'
```

It leaves `to_ltseq()` alone on purpose, because that method was removed rather than renamed (see below). Change your dependency files by hand: a pin such as `ltseq==0.1.0` has no `seqframe` counterpart, since SeqFrame's versions start at 0.3.0.

## Install it in place of `ltseq`

Installing `seqframe` does not remove or upgrade `ltseq`. Uninstall the old package once nothing imports it:

```bash
pip uninstall ltseq
```

There are no aliases, so `import ltseq` fails after that. The two packages can be installed and imported side by side while you migrate, but they do not work together:

- `except LTSeqError` does not catch SeqFrame's errors, nor the reverse. The same holds for the errors whose names did not change: `ltseq.SortRequiredError` and `seqframe.SortRequiredError` are different classes.
- `isinstance(table, SeqFrame)` is false for an `LTSeq` table, and `join`, `union` and the like raise `TypeError` when given one.
- To hand a table over, go through Arrow, which executes the query and loads the result into memory. The new table does not know its order, so declare it again:

  ```python
  new = SeqFrame.from_arrow(old.to_arrow()).assume_sorted("ts")
  ```

## Less visible names

- **Pickles.** Tables could never be pickled. A pickled LTSeq exception or class reference loads only where `ltseq` is installed, so load it there and save what you need in another form. Data files such as Parquet and CSV are not affected.
- **Text output.** A table's `repr` starts with `SeqFrame`, and the engine's working columns in query plans start with `__seqframe_`. This matters only if you compare such text, for example in snapshot tests.
- **Temporary files.** The writers' temporary files start with `.seqframe-` instead of `.ltseq-`. Update any cleanup rule for files left by a killed process.

## Your clone of the repository

GitHub redirects git operations from the old address, but update the remote so you do not depend on that:

```bash
git remote set-url origin https://github.com/seqframe/seqframe.git
```

Links to old pull requests, commits and files redirect. Links to individual issues did not when checked signed out on 2026-12-26; replace `Lychee-Technology/ltseq` with `seqframe/seqframe` in the address.

The package's sources moved from `py-ltseq/ltseq` to `py-seqframe/seqframe`. In an existing checkout, rebuild with the commands in [CONTRIBUTING.md](../CONTRIBUTING.md); the ignored files left in `py-ltseq/` are old build output.

## What else changed since 0.1.0

These changes are not part of the rename. Two can break working code:

- **`search_pattern()` and `search_pattern_count()` need a declared order.** They raise `SortRequiredError` on an unsorted table instead of matching rows in whatever order they were read. Call `sort(...)` first, or `assume_sorted(...)` on data already in order.
- **`LinkedTable.to_ltseq()` is removed.** Usually you can delete the call, because `filter`, `select`, `sort` and the other transforms already return a `SeqFrame`. Where you need the joined table itself, call `linked.derive()` without arguments.

`tail()` and `pivot()` also do less work at the call, so some errors now appear when the result is read. The [changelog](../CHANGELOG.md) has the details and the other fixes.

The [v0.5 API](api.md) is a later, separate migration with breaking changes of its own. Nothing on this page prepares for it.
