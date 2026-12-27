"""Run every Python block of the Skill and compare its output with the text block below it.

    python tools/check_skill.py [skills/seqframe]

Blocks of one file share a namespace, in order. Exits 1 on any difference.
"""
import contextlib
import io
import pathlib
import re
import sys

BLOCK = re.compile(r"^```python\n(.*?)^```\n(?:\s*^```text\n(.*?)^```\n)?", re.M | re.S)

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "skills/seqframe")
failed = ran = 0
for path in sorted(root.rglob("*.md")):
    text, scope = path.read_text(encoding="utf-8"), {}
    for match in BLOCK.finditer(text):
        ran += 1
        where = f"{path}:{text[:match.start()].count(chr(10)) + 1}"
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                exec(compile(match[1], where, "exec"), scope)
        except Exception as error:  # report it and go on to the next block
            failed += 1
            print(f"{where}: {type(error).__name__}: {error}")
            continue
        if match[2] is not None and out.getvalue().strip() != match[2].strip():
            failed += 1
            print(f"{where}: printed\n{out.getvalue()}expected\n{match[2]}")
print(f"{ran} blocks, {failed} failed")
sys.exit(bool(failed) or not ran)
