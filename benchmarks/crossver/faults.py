"""Wheels broken on purpose, to show that the harness refuses or reports them.

    python benchmarks/crossver/faults.py GOOD.whl OUT_DIR

Each variant is a copy of a good wheel, with a RECORD that matches its files
except where the variant is about that:

- ``behaviour``: a build whose calls go wrong. ``agg`` raises, ``filter`` keeps
  the wrong rows, ``group_ordered`` is gone, and so is ``tail``, which another
  adapter replaces.
- ``dependencies``: a build that needs a pyarrow the locked environment lacks.
- ``record``: a wheel whose package file was edited after it was built.
- ``truncated``: a wheel cut short.

``controls`` makes the builds of the regression controls (#600), each with one
known difference from the good wheel. ``regression_job.py`` runs them.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import zipfile
from collections.abc import Callable
from pathlib import Path

BEHAVIOUR = b'''

def _break(table):
    keep = table.filter

    def agg(self, *args, **kwargs):
        raise RuntimeError("broken on purpose")

    table.agg = agg
    table.filter = lambda self, predicate: keep(self, lambda r: r.value > 400)
    for name in ("group_ordered", "tail"):
        for base in table.__mro__:
            if name in vars(base):
                delattr(base, name)


_break(globals().get("SeqFrame") or globals()["LTSeq"])
del _break
'''

# One difference each. ``filter`` is left alone on tables without these columns, as in the worker's first query.
_TABLE = b"""

def _control(table):
    agg, derive, keep, held = table.agg, table.derive, table.filter, []

    def on_events(change):
        return lambda self, predicate: change(self, predicate) if "value" in self.columns else keep(self, predicate)

"""
_END = b"""

_control(globals().get("SeqFrame") or globals()["LTSeq"])
del _control
"""
CONTROLS = {
    # Another wheel that does the same.
    "clean": b"\n# The regression control that changes nothing.\n",
    # Runs the aggregation once more for nothing, so its time and CPU time double.
    "slow": _TABLE + b"    table.agg = lambda self, *a, **k: (agg(self, *a, **k).to_arrow(), agg(self, *a, **k))[1]\n" + _END,
    # Holds 128 MiB from the first warm-up on, so no trial spends time on it.
    "memory": _TABLE
    + b"    table.derive = lambda self, *a, **k: (held or held.append(bytearray(b'.') * (128 << 20)), derive(self, *a, **k))[1]\n"
    + _END,
    # A condition every row meets: another plan, the same rows.
    "plan": _TABLE + b"    table.filter = on_events(lambda self, p: keep(self, lambda r: p(r) & (r.id >= 0)))\n" + _END,
    "wrong": _TABLE + b"    table.filter = on_events(lambda self, p: keep(self, lambda r: r.value > 400))\n" + _END,
}


def rewrite(good: Path, target: Path, suffix: str, edit: Callable[[bytes], bytes], *, fix_record: bool = True) -> None:
    """Copy ``good`` with the member whose name ends in ``suffix`` edited."""
    with zipfile.ZipFile(good) as source:
        members = {info.filename: source.read(info) for info in source.infolist() if not info.is_dir()}
    member = next(n for n in members if n.endswith(suffix))
    edited = edit(members[member])
    if edited == members[member]:
        raise SystemExit(f"{good.name}: nothing to edit in {member}")
    members[member] = edited
    if fix_record:
        record = next(n for n in members if n.endswith(".dist-info/RECORD"))
        digest = base64.urlsafe_b64encode(hashlib.sha256(edited).digest()).decode().rstrip("=")
        lines = [
            f"{member},sha256={digest},{len(edited)}" if line.startswith(f"{member},") else line
            for line in members[record].decode().splitlines()
        ]
        members[record] = ("\n".join(lines) + "\n").encode()
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as wheel:
        for filename, data in members.items():
            wheel.writestr(filename, data)


def package_file(good: Path) -> str:
    """The package's ``__init__.py`` in the wheel."""
    with zipfile.ZipFile(good) as wheel:
        return next(n for n in wheel.namelist() if n in ("seqframe/__init__.py", "ltseq/__init__.py"))


def controls(good: Path, out: Path) -> dict[str, Path]:
    """Write the wheel of every control under ``out``, where none may exist, and return their paths."""
    paths = {name: out / name / good.name for name in CONTROLS}
    for name, path in paths.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        rewrite(good, path, package_file(good), lambda data, added=CONTROLS[name]: data + added)
    return paths


def make(good: Path, out: Path) -> dict[str, Path]:
    """Write every variant under ``out``, where none may exist, and return their paths."""
    paths = {name: out / name / good.name for name in ("behaviour", "dependencies", "record", "truncated")}
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    package = package_file(good)
    metadata = ".dist-info/METADATA"
    needs = b"\nRequires-Dist: pyarrow>=999\nRequires-Dist:"
    rewrite(good, paths["behaviour"], package, lambda data: data + BEHAVIOUR)
    rewrite(good, paths["dependencies"], metadata, lambda data: data.replace(b"\nRequires-Dist:", needs, 1))
    rewrite(good, paths["record"], package, lambda data: data + b"\n# edited\n", fix_record=False)
    data = good.read_bytes()
    with paths["truncated"].open("xb") as file:
        file.write(data[: len(data) // 2])
    return paths


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("good", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        variants = make(args.good, args.out)
    except (OSError, ValueError, StopIteration, zipfile.BadZipFile) as error:
        parser.error(str(error) or "missing required wheel member")
    for variant, path in variants.items():
        print(f"{variant}: {path}")
