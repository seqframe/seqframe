# 从 LTSeq 迁移到 SeqFrame

[English](MIGRATING_FROM_LTSEQ.md)

SeqFrame 是 LTSeq 的新名字。本页面向基于 `ltseq` 0.1.0 编写的代码，它是 LTSeq 在 PyPI 上唯一的版本。改名本身只需要替换名称；0.1.0 之后的少数行为变化[单独列出](#010-之后的其他变化)。

SeqFrame 尚未发布，首个版本将是 0.3.0 Public Preview。在此之前请[从源码构建](../README.md#installation)。

## 需要改什么

| | LTSeq 0.1.0 | SeqFrame |
|---|---|---|
| 发行包 | `pip install ltseq` | `pip install seqframe` |
| pandas 附加依赖 | `ltseq[pandas]` | `seqframe[pandas]` |
| 导入包 | `import ltseq` | `import seqframe` |
| 表类，包括类型标注 | `LTSeq` | `SeqFrame` |
| 异常基类 | `LTSeqError` | `SeqFrameError` |
| 仓库 | `github.com/Lychee-Technology/ltseq` | `github.com/seqframe/seqframe` |

其他公开名称都不变，包括 `NestedTable`、`LinkedTable`、`PartitionedTable`、`SortRequiredError`、`SchemaMismatchError` 和 `ColumnNotFoundError`，改为从 `seqframe` 导入即可。

```python
# 之前
from ltseq import LTSeq, LTSeqError

def load(path: str) -> LTSeq: ...

# 之后
from seqframe import SeqFrame, SeqFrameError

def load(path: str) -> SeqFrame: ...
```

在没有未提交改动的 git 仓库里，下面的命令会改好 Python 文件。改完请检查 diff：

```bash
git grep -lzE 'LTSeq|ltseq' -- '*.py' '*.pyi' '*.ipynb' \
  | xargs -0 perl -pi -e 's/\bLTSeq/SeqFrame/g; s/\bltseq\b/seqframe/g'
```

它有意不改 `to_ltseq()`，因为这个方法是被删除，而不是改名（见下文）。依赖文件请手工修改：`ltseq==0.1.0` 这样的版本约束没有对应的 `seqframe` 版本，SeqFrame 的版本从 0.3.0 开始。

## 替换已安装的 `ltseq`

安装 `seqframe` 不会删除或升级 `ltseq`。确认没有代码再导入旧包后，把它卸载：

```bash
pip uninstall ltseq
```

旧名称没有别名，卸载后 `import ltseq` 会失败。迁移期间两个包可以同时安装、同时导入，但不能混用：

- `except LTSeqError` 捕获不到 SeqFrame 的异常，反过来也一样。名称没变的异常同样如此：`ltseq.SortRequiredError` 和 `seqframe.SortRequiredError` 是两个不同的类。
- 对 `LTSeq` 表，`isinstance(table, SeqFrame)` 为假；把它传给 `join`、`union` 等方法会抛出 `TypeError`。
- 要把表交给另一个包，请经过 Arrow。这会执行查询，并把结果载入内存。新表不知道原来的顺序，需要重新声明：

  ```python
  new = SeqFrame.from_arrow(old.to_arrow()).assume_sorted("ts")
  ```

## 不太显眼的名称

- **Pickle。** 表对象从来不能 pickle。已 pickle 的 LTSeq 异常或类引用，只能在装有 `ltseq` 的环境里加载；请在那里加载，再把需要的内容存成其他格式。Parquet、CSV 等数据文件不受影响。
- **文本输出。** 表的 `repr` 以 `SeqFrame` 开头，查询计划中引擎的工作列以 `__seqframe_` 开头。只有比较这类文本时才需要注意，例如快照测试。
- **临时文件。** 写文件时的临时文件以 `.seqframe-` 开头，不再是 `.ltseq-`。如果有规则清理进程被杀后留下的文件，请一并更新。

## 本地克隆的仓库

GitHub 会重定向旧地址上的 git 操作，但最好更新远程地址，不要依赖重定向：

```bash
git remote set-url origin https://github.com/seqframe/seqframe.git
```

旧的 pull request、commit 和文件链接会重定向。单个 issue 的链接不会（2026-12-26 未登录检查），请把地址中的 `Lychee-Technology/ltseq` 换成 `seqframe/seqframe`。

包的源码从 `py-ltseq/ltseq` 移到了 `py-seqframe/seqframe`。已有的检出请按 [CONTRIBUTING.md](../CONTRIBUTING.md) 中的命令重新构建；`py-ltseq/` 里剩下的被忽略文件是旧的构建产物。

## 0.1.0 之后的其他变化

这些变化不属于改名。其中两项可能让原本能运行的代码出错：

- **`search_pattern()` 和 `search_pattern_count()` 要求已声明顺序。** 对未排序的表，它们现在抛出 `SortRequiredError`，不再按读到的顺序匹配。请先调用 `sort(...)`，数据本来有序时用 `assume_sorted(...)`。
- **`LinkedTable.to_ltseq()` 已删除。** 多数情况下直接去掉这个调用即可，因为 `filter`、`select`、`sort` 等变换本来就返回 `SeqFrame`。需要 join 后的表本身时，调用不带参数的 `linked.derive()`。

`tail()` 和 `pivot()` 在调用时做的工作也减少了，因此有些错误会推迟到读取结果时才出现。细节和其他修复见[变更日志](../CHANGELOG.md)（英文）。

[v0.5 API](api.cn.md) 是之后另一次独立的迁移，有自己的破坏性变更。本页的内容不涉及它。
