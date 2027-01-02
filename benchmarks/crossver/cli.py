"""Cross-version benchmarks of SeqFrame builds (#599). Needs git and uv, and cargo to build a revision.

    python benchmarks/crossver/cli.py run --subject old=tag:v0.1.0 --subject new=commit:HEAD --out DIR
    python benchmarks/crossver/cli.py compare DIR/run.json --base old --candidate new
    python benchmarks/crossver/cli.py baseline save NAME DIR/run.json --subject old --reason "first"
    python benchmarks/crossver/cli.py export DIR/run.json
    python benchmarks/crossver/cli.py diagnose DIR/run.json --out DIR
    python benchmarks/crossver/cli.py plans DIR/diagnostics.json --base old --candidate new
    python benchmarks/crossver/cli.py calibrate AA*/run.json --base old --again old-again --placed moved --out DIR
    python benchmarks/crossver/cli.py check DIR/run.json --base old --again old-again --candidate new --calibration AA*/run.json --placed moved --out DIR

The controller uses the standard library only and never imports a build.
docs/BENCHMARK_CROSS_VERSION.md describes the method, the statuses and how
to choose and replace a baseline, docs/BENCHMARK_REGRESSION.md the last two
commands.

Exit status: 0 when the command did its work, whatever the ratios are; 1 when
``compare --check`` finds another diff or ``check`` a regression, a bad result
or a run it cannot judge; 2 when an input cannot be used.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import os
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    # This directory holds modules named like common packages; only its parent is needed.
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [entry for entry in sys.path if entry != here]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from crossver import api, baselines, compare, diagnostics, host, output, record, regression, runner, subjects
else:
    from . import api, baselines, compare, diagnostics, host, output, record, regression, runner, subjects

REPO = Path(__file__).resolve().parents[2]


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def default_store() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or "~/.cache") / "ltseq-bench"


def default_dataset_cache() -> Path:
    """The default of the catalog's own command, so that both use one download."""
    return Path(os.environ.get("XDG_CACHE_HOME") or "~/.cache") / "ltseq-benchmark-datasets"


def parse_cpus(text: str) -> list[int]:
    """``0-3,6`` as a list of CPU numbers."""
    cpus: set[int] = set()
    for part in text.split(","):
        first, separator, last = part.partition("-")
        start, end = int(first), int(last if separator else first)
        if end < start or end > 2**20:
            raise ValueError(text)
        cpus.update(range(start, end + 1))
    if not cpus:
        raise ValueError(text)
    return sorted(cpus)


def diff_files(stem: Path) -> tuple[Path, Path]:
    return stem.with_name(stem.name + ".json"), stem.with_name(stem.name + ".md")


def write_diff(diff: dict[str, Any], stem: Path) -> None:
    as_json, as_markdown = diff_files(stem)
    output.write_new({as_json: output.to_json(diff), as_markdown: compare.render(diff).encode()})


def make_plan(args: argparse.Namespace, suite: api.Suite) -> dict[str, Any]:
    patterns = args.workload or ["*"]
    for pattern in patterns:  # Each, or a misspelled one would go unmeasured without a word.
        if not any(fnmatch.fnmatch(w.name, pattern) for w in suite.workloads):
            raise subjects.InvalidInput(f"no workload of {suite.id} matches {pattern}")
    names = [w.name for w in suite.workloads if any(fnmatch.fnmatch(w.name, p) for p in patterns)]
    return {
        "lanes": list(dict.fromkeys(args.lane or record.LANES)),
        "workloads": names,
        "blocks": args.blocks or 4,
        "warmups": args.warmups or 2,
        "trials": args.trials or 5,
        "pin": {"target_partitions": args.target_partitions or 4, "batch_size": args.batch_size or 8192},
        "cpus": args.cpus,
    }


def saved_subjects(store: subjects.Store, run: record.Run) -> tuple[list[str], dict[str, str | None]]:
    """How to ask for a saved run's builds again: its exact wheels where the store has them, else their commits."""
    texts = [
        f"{label}=commit:{s['commit']}"
        if s["commit"] and not store.has_wheel(s["wheel_sha256"])
        else f"{label}=wheel-sha256:{s['wheel_sha256']}"
        for label, s in run["subjects"].items()
    ]
    return texts, {label: s["commit"] for label, s in run["subjects"].items()}


def run(args: argparse.Namespace) -> int:
    store = subjects.Store(args.store)
    texts = args.subject or []
    plan = None
    commits: dict[str, str | None] = {}
    suite = args.suite or "foundation"
    if args.like:
        for key in ("suite", "workload", "lane", "blocks", "warmups", "trials", "target_partitions", "batch_size", "cpus"):
            if getattr(args, key) is not None:
                raise subjects.InvalidInput(f"--like supplies the plan; omit --{key.replace('_', '-')}")
        before = baselines.read_run(args.like)
        suite, plan = before["suite"]["id"], before["plan"]
        texts, commits = saved_subjects(store, before)
    host.check_cpus(plan["cpus"] if plan else args.cpus)
    out = args.out / "run.json"
    output.require_new([out])  # Before the builds and the measurement, not after them.
    labels = [subjects.parse(text)[0] for text in texts]
    if not labels or len(set(labels)) != len(labels):
        raise subjects.InvalidInput("give at least one --subject, each with a label of its own")
    for candidate in labels[1:]:
        output.require_new(diff_files(args.out / f"diff-{candidate}"))
    args.out.mkdir(parents=True, exist_ok=True)
    with output.temporary(args.out, b"probe"):
        pass
    data = runner.DataOptions(args.catalog, args.dataset_cache, args.offline)
    with closing(runner.Session(suite, store, args.repo, args.timeout)) as session:
        plan = plan or make_plan(args, session.suite)
        if unknown := set(plan["workloads"]) - {w.name for w in session.suite.workloads}:
            raise subjects.InvalidInput(f"the current suite lacks workloads {sorted(unknown)}")
        resolved = subjects.resolve_all(store, args.repo, texts, log, commits)
        result = runner.execute(session, resolved, plan, log, data)
    output.write_new({out: result.data})
    log(f"run: {out}")
    for candidate in labels[1:]:
        diff = compare.compare(result, labels[0], result, candidate)
        write_diff(diff, args.out / f"diff-{candidate}")
        print(compare.render(diff))
    return 0


def write_plan_diff(diff: dict[str, Any], stem: Path) -> None:
    as_json, as_markdown = diff_files(stem)
    output.write_new({as_json: output.to_json(diff), as_markdown: diagnostics.render(diff).encode()})


def diagnose(args: argparse.Namespace) -> int:
    saved = baselines.read_run(args.run)
    store = subjects.Store(args.store)
    host.check_cpus(saved["plan"]["cpus"])
    out = args.out / "diagnostics.json"
    labels = list(saved["subjects"])
    # Before the builds and the processes, not after them.
    output.require_new([out, *(f for label in labels[1:] for f in diff_files(args.out / f"plans-{label}"))])
    data = runner.DataOptions(args.catalog, args.dataset_cache, args.offline)
    with closing(runner.Session(saved["suite"]["id"], store, args.repo, args.timeout)) as session:
        diagnostics.require_pairable(session, saved)
        texts, commits = saved_subjects(store, saved)
        resolved = subjects.resolve_all(store, args.repo, texts, log, commits)
        result = diagnostics.collect(session, saved, resolved, log, data)
    output.write_new({out: result.data})
    log(f"diagnostics: {out}")
    for candidate in labels[1:]:
        diff = diagnostics.compare_plans(result, labels[0], result, candidate)
        write_plan_diff(diff, args.out / f"plans-{candidate}")
        print(diagnostics.render(diff))
    return 0


def compare_plans(args: argparse.Namespace) -> int:
    candidate = diagnostics.read(args.diagnostics)
    base = diagnostics.read(args.base_diagnostics) if args.base_diagnostics else candidate
    diff = diagnostics.compare_plans(base, args.base, candidate, args.candidate)
    if args.out:
        write_plan_diff(diff, args.out)
    print(diagnostics.render(diff))
    return 0


def compare_runs(args: argparse.Namespace) -> int:
    if args.check and args.out:
        raise subjects.InvalidInput("--check and --out cannot be used together")
    if args.baseline and (args.base or args.base_run):
        raise subjects.InvalidInput("--baseline cannot be used with --base or --base-run")
    if args.root and not args.baseline:
        raise subjects.InvalidInput("--root requires --baseline")
    candidate_run = baselines.read_run(args.run)
    if args.baseline:
        base_run, base = baselines.load(args.root or args.store / "baselines", args.baseline)
    elif args.base:
        base_run = baselines.read_run(args.base_run) if args.base_run else candidate_run
        base = args.base
    else:
        raise subjects.InvalidInput("name the base with --base or --baseline")
    diff = compare.compare(base_run, base, candidate_run, args.candidate)
    if args.check:
        same = json.loads(args.check.read_text()) == diff
        print(f"{args.check} {'is' if same else 'is NOT'} what these runs give")
        return 0 if same else 1
    if args.out:
        write_diff(diff, args.out)
    print(compare.render(diff))
    return 0


def calibrate(args: argparse.Namespace) -> int:
    runs = [baselines.read_run(path.expanduser()) for path in args.runs]
    calibration = regression.calibrate(runs, args.base, args.again, args.placed or [])
    stem = args.out / "calibration"
    as_json, as_markdown = diff_files(stem)
    text = regression.render_calibration(calibration)
    output.write_new({as_json: output.to_json(calibration), as_markdown: text.encode()})
    print(text)
    return 0


def check(args: argparse.Namespace) -> int:
    """Judge a run. The verdict files are this command's own, so an earlier verdict goes before anything can fail."""
    files = diff_files(args.out / "verdict")
    args.out.mkdir(parents=True, exist_ok=True)
    for path in files:
        path.unlink(missing_ok=True)
    try:
        pairs = [text.partition("=") for text in args.budget or []]
        if not all(name and pattern for name, _, pattern in pairs) or len({name for name, _, _ in pairs}) != len(pairs):
            raise subjects.InvalidInput("give each --budget once, as NAME=WORKLOAD")
        verdict = regression.check(
            baselines.read_run(args.run), args.base, args.again, args.candidate,
            [baselines.read_run(path.expanduser()) for path in args.calibration], args.placed or [],
            budgets={name: pattern for name, _, pattern in pairs},
            approved=regression.read_policy()["budgets"],
            observed=diagnostics.read(args.diagnostics) if args.diagnostics else None,
        )  # fmt: skip
    except (subjects.InvalidInput, OSError, ValueError) as error:
        log(f"error: {error}")
        verdict = regression.unreadable(error)
    text = regression.render(verdict)
    output.write_new(dict(zip(files, (output.to_json(verdict), text.encode()), strict=True)))
    print(text)
    return regression.exit_status(verdict)


def baseline(args: argparse.Namespace) -> int:
    root = args.root or args.store / "baselines"
    if args.action == "save":
        entry = baselines.save(root, args.name, args.run, args.subject, reason=args.reason, replace=args.replace)
        print(json.dumps(entry, indent=1))
    else:
        entries = baselines.history(root, args.name)
        if not entries:
            raise subjects.InvalidInput(f"there is no baseline {args.name} under {root}")
        print(json.dumps(entries, indent=1))
    return 0


def export(args: argparse.Namespace) -> int:
    print(json.dumps(compare.flatten(baselines.read_run(args.run)), indent=1))
    return 0


def resolve(args: argparse.Namespace) -> int:
    subject = subjects.resolve(subjects.Store(args.store), args.repo, args.subject, log)
    print(json.dumps({k: v for k, v in subject.items() if k != "files"}, indent=1))
    return 0


def positive(text: str) -> int:
    if (value := int(text)) < 1:
        raise ValueError(text)
    return value


def timeout(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("expected a finite, positive number of seconds")
    return value


def data_arguments(p: argparse.ArgumentParser) -> None:
    """The options of a command that starts processes on a suite's data."""
    p.add_argument("--catalog", type=Path, metavar="CLONE", help="take the pinned catalog commit from this clone, not the network")
    p.add_argument("--dataset-cache", type=Path, default=default_dataset_cache(), help="the dataset catalog's cache")
    p.add_argument("--offline", action="store_true", help="fetch no catalog commit, source file or preparation tool")
    p.add_argument("--timeout", type=timeout, default=600, help="seconds one process may take")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--store", type=Path, default=default_store(), help="builds, environments and datasets")
    parser.add_argument("--repo", type=Path, default=REPO, help="the repository revisions are resolved in")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("run", help="measure subjects against each other; the first is the base")
    p.add_argument("--suite", help="suite to measure (default: foundation)")
    given = p.add_mutually_exclusive_group(required=True)
    given.add_argument("--subject", action="append", metavar="LABEL=KIND:VALUE", help="commit:, tag:, wheel: or wheel-sha256:")
    given.add_argument("--like", type=Path, metavar="RUN", help="measure a saved run's builds again with its plan")
    p.add_argument("--workload", action="append", metavar="GLOB")
    p.add_argument("--lane", action="append", choices=record.LANES)
    p.add_argument("--blocks", type=positive, help="repetitions of the whole schedule")
    p.add_argument("--warmups", type=positive, help="untimed executions in each process")
    p.add_argument("--trials", type=positive, help="timed executions in each process")
    p.add_argument("--target-partitions", type=positive, help="of the equivalent lane")
    p.add_argument("--batch-size", type=positive, help="of the equivalent lane")
    p.add_argument("--cpus", type=parse_cpus, help="CPUs measured processes may use, such as 0-3 (Linux)")
    data_arguments(p)
    p.add_argument("--out", type=Path, required=True, help="a directory without a run.json or these diffs")
    p.set_defaults(action_of=run)

    p = commands.add_parser("compare", help="diff two subjects of saved runs")
    p.add_argument("run", type=Path, help="the candidate's run")
    p.add_argument("--candidate", required=True)
    p.add_argument("--base", help="a subject of the same run, or of --base-run")
    p.add_argument("--base-run", type=Path)
    p.add_argument("--baseline", help="a saved baseline")
    p.add_argument("--root", type=Path, help="where baselines are (default: in the store)")
    p.add_argument("--out", type=Path, help="write OUT.json and OUT.md, neither of which may exist")
    p.add_argument("--check", type=Path, metavar="DIFF", help="check that DIFF is what these runs give")
    p.set_defaults(action_of=compare_runs)

    p = commands.add_parser("baseline", help="save a baseline or list its history")
    actions = p.add_subparsers(dest="action", required=True)
    q = actions.add_parser("save")
    q.add_argument("name")
    q.add_argument("run", type=Path)
    q.add_argument("--subject", required=True)
    q.add_argument("--reason", required=True)
    q.add_argument("--replace", action="store_true")
    q.add_argument("--root", type=Path)
    q = actions.add_parser("history")
    q.add_argument("name")
    q.add_argument("--root", type=Path)
    p.set_defaults(action_of=baseline)

    p = commands.add_parser("export", help="print one flat record per subject, lane and workload")
    p.add_argument("run", type=Path)
    p.set_defaults(action_of=export)

    p = commands.add_parser("diagnose", help="observe what the builds of a saved run execute, and diff their plans")
    p.add_argument("run", type=Path, help="a run of this machine, suite and dependency lock")
    data_arguments(p)
    p.add_argument("--out", type=Path, required=True, help="a directory without a diagnostics.json or these diffs")
    p.set_defaults(action_of=diagnose)

    p = commands.add_parser("plans", help="diff the plans of two subjects of saved diagnostics; advisory")
    p.add_argument("diagnostics", type=Path, help="the candidate's diagnostics")
    p.add_argument("--candidate", required=True)
    p.add_argument("--base", required=True, help="a subject of the same diagnostics, or of --base-diagnostics")
    p.add_argument("--base-diagnostics", type=Path)
    p.add_argument("--out", type=Path, help="write OUT.json and OUT.md, neither of which may exist")
    p.set_defaults(action_of=compare_plans)

    p = commands.add_parser("calibrate", help="measure the noise limits of a runner from runs of builds that should perform alike")
    p.add_argument("runs", type=Path, nargs="+", metavar="RUN", help="separate runs with one plan, each with all the labels below")
    p.add_argument("--base", required=True)
    p.add_argument("--again", required=True, help="the base's wheel under another label")
    p.add_argument("--placed", action="append", metavar="LABEL", help="a build of the base's source with another code placement")
    p.add_argument("--out", type=Path, required=True, help="a directory without a calibration.json or calibration.md")
    p.set_defaults(action_of=calibrate)

    p = commands.add_parser("check", help="hold a candidate to calibrated limits; exit 1 on a regression")
    p.add_argument("run", type=Path, help="a run with the base twice and the candidate")
    p.add_argument("--base", required=True)
    p.add_argument("--again", required=True, help="the base's wheel under another label")
    p.add_argument("--candidate", required=True)
    p.add_argument(
        "--calibration", type=Path, nargs="+", required=True, metavar="RUN",
        help="the runs the limits are made from, as for calibrate; what calibrate wrote is not read",
    )  # fmt: skip
    p.add_argument("--placed", action="append", metavar="LABEL", help="in the calibration runs, as for calibrate")
    p.add_argument("--budget", action="append", metavar="NAME=WORKLOAD", help="this run prices an approved budget on these workloads")
    p.add_argument("--diagnostics", type=Path, help="of the same run: list the plans that differ; advisory")
    p.add_argument("--out", type=Path, required=True, help="directory for verdict.json and verdict.md, which are replaced")
    p.set_defaults(action_of=check)

    p = commands.add_parser("resolve", help="build or store one subject and print its identity")
    p.add_argument("subject", metavar="LABEL=KIND:VALUE")
    p.set_defaults(action_of=resolve)

    args = parser.parse_args(argv)
    try:
        for key, value in vars(args).items():
            if isinstance(value, Path):
                setattr(args, key, value.expanduser())
        return args.action_of(args)
    except (subjects.InvalidInput, output.OutputExists, OSError, ValueError) as error:
        log(f"error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
