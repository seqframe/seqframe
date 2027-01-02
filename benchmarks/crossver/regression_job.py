"""The scheduled regression check (#600), the same on a runner and by hand.

    python benchmarks/crossver/regression_job.py --out DIR [--candidate commit:REV] [--controls] [--cpus 0-3]

On one machine and in one go it builds the promoted baseline, the same source
with other code placements, and the candidate; measures the noise; checks the
candidate; and with ``--controls`` shows that the check notices builds with a
known fault. ``regression_policy.json`` holds the baseline and the plan.
Everything it read and decided is in DIR, which must be new.

Exit status: that of ``cli.py check``, and 2 as well when a step could not run or
a control was not judged as it should be, since the verdict is then worth nothing.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import shutil
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

if __package__ in (None, ""):
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [entry for entry in sys.path if entry != here]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from crossver import cli, faults, output, regression, subjects
else:
    from . import cli, faults, output, regression, subjects

BASE, AGAIN, CANDIDATE = "base", "base-again", "candidate"


class StepFailed(Exception):
    """A step that the verdict depends on did not do its work."""


class Expected(NamedTuple):
    """What a control has to give. ``hits`` are the cells the verdict must name, and no other may regress."""

    exit: int
    reason_code: str
    hits: tuple[str, ...] = ()
    plans: str | None = None  # The workloads whose plans differ, and no others.


# Controls that are builds. Each is checked as a candidate in one run with the base.
BUILDS = {
    "clean": Expected(0, "no_regression"),
    "slow": Expected(1, "performance_regression", ("*/group_sum/wall_s", "*/group_sum/cpu_s", "*/group_sum_10k/wall_s")),
    "memory": Expected(1, "performance_regression", ("*/window_lag/peak_rss_bytes", "*/window_lag_10k/peak_rss_bytes")),
    "plan": Expected(0, "no_regression", plans="filter_project*"),
    "wrong": Expected(1, "correctness_failure", ("*/filter_project", "*/filter_project_10k")),
    "dependencies": Expected(1, "infra_failure", ("*/filter_project",)),
}
# Controls that are inputs, made from the run and the calibration runs of the others.
INPUTS = {
    "missing-run": Expected(2, regression.UNREADABLE),
    "truncated-run": Expected(2, regression.UNREADABLE),
    "missing-calibration": Expected(2, regression.UNREADABLE),
    "truncated-calibration": Expected(2, regression.UNREADABLE),
    "incomplete-calibration": Expected(2, regression.UNREADABLE),
    "incomplete-run": Expected(1, "unvalidated_workload", ("*/group_sum",)),
    "incompatible-run": Expected(1, "incompatible_inputs"),
    "other-answer": Expected(1, "incompatible_inputs"),
    "unmeasured-blocks": Expected(1, "missing_metrics", ("*/group_sum/cpu_s",)),
    # The slow build again, where the noise is not known well enough.
    "uncalibrated": Expected(0, "advisory_only"),
}

# The workloads that the controls are judged on. ``Job.controls`` makes its inputs from these too.
JUDGED_ON = sorted({pattern.split("/")[1] for expected in (*BUILDS.values(), *INPUTS.values()) for pattern in expected.hits})


def without_a_process(run: dict[str, Any], subject: str) -> dict[str, Any]:
    """The run without the first process of a subject on ``group_sum``. A build that could not be installed has none to lose."""
    gone = next((o for o in run["observations"] if (o["subject"], o["workload"]) == (subject, "group_sum")), None)
    return {**run, "observations": [o for o in run["observations"] if o is not gone]}


def with_changed(run: dict[str, Any], workload: str, change: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """The run with every process on a workload changed."""
    return {**run, "observations": [{**o, **change(o)} if o["workload"] == workload else o for o in run["observations"]]}


def another_answer(o: dict[str, Any]) -> dict[str, Any]:
    """Another digest for each result. Every build and the reference still agree, so only another run can contradict it."""
    return {"results": [{**r, "sha256": r["sha256"][::-1]} for r in o["results"]]} if "results" in o else {}


def unmeasured(o: dict[str, Any]) -> dict[str, Any]:
    """The slow build too fast for the clock in all blocks but the first. A process that crashed has no samples to change."""
    if o["subject"] != "slow" or o["block"] == 0 or "samples" not in o:
        return {}
    return {"samples": {**o["samples"], "cpu_s": [0.0] * len(o["samples"]["cpu_s"])}}


def deviations(expected: Expected, status: int, verdict: dict[str, Any]) -> list[str]:
    """How a control was judged otherwise than it has to be. Any verdict that ``check`` can write may come, an invalid one too."""
    found = []
    if (status, verdict["reason_code"]) != (expected.exit, expected.reason_code):
        found.append(f"exit {status} with {verdict['reason_code']}")
    places = [p["where"] for p in verdict["problems"] if p["reason_code"] == expected.reason_code and p["where"]]
    found += [f"{pattern} is not named" for pattern in expected.hits if not fnmatch.filter(places, pattern)]
    if expected.reason_code == "performance_regression":
        stems = tuple({pattern.split("/")[1].removesuffix("_10k") for pattern in expected.hits})
        metrics = {pattern.split("/")[2] for pattern in expected.hits}
        found += [
            f"{place} regressed too"
            for place in places
            if not (place.split("/")[1].startswith(stems) and place.split("/")[2] in metrics)
        ]
    if expected.plans:
        # None when the runs could not be compared, and absent when an input could not be read.
        plans = verdict.get("plans")
        changed = [row["workload"] for row in plans or () if row["status"] == "plan_changed"]
        if plans is None:
            found.append("no plans were compared")
        elif not changed or fnmatch.filter(changed, expected.plans) != changed:
            found.append(f"the plans that differ are those of {changed}")
    return found


class Job:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args, self.out = args, args.out.expanduser()
        self.policy = regression.read_policy()
        self.store = subjects.Store(args.store)
        self.placed: dict[str, str] = {}

    def command(self, *arguments: str | Path, allowed: tuple[int, ...] = (0,)) -> int:
        command = ["--store", str(self.store.root), "--repo", str(self.args.repo), *map(str, arguments)]
        cli.log(f"+ cli.py {' '.join(command[4:])}")
        status = cli.main(command)
        if status not in allowed:
            raise StepFailed(f"cli.py {arguments[0]} ended with {status}")
        return status

    @property
    def workloads(self) -> list[str]:
        """The patterns that select what is measured."""
        return self.args.workload or self.policy["plan"]["workloads"]

    def require_judgeable(self) -> None:
        """Refuse controls without the workloads that show them, before the hours of builds and measurements."""
        if missing := [w for w in JUDGED_ON if not any(fnmatch.fnmatch(w, pattern) for pattern in self.workloads)]:
            raise StepFailed(f"--controls also needs the workloads {', '.join(missing)}; select them too, or leave out --controls or --workload")

    def plan(self, **changed: Any) -> list[str]:
        plan = {**self.policy["plan"], "workloads": self.workloads, **changed}
        workloads = [text for pattern in plan.pop("workloads") for text in ("--workload", pattern)]
        options = [text for key, value in plan.items() for text in (f"--{key.replace('_', '-')}", str(value))]
        return [*options, *workloads, *(("--cpus", self.args.cpus) if self.args.cpus else ())]

    def measure(self, name: str, labelled: dict[str, str], **changed: Any) -> Path:
        given = [text for label, subject in labelled.items() for text in ("--subject", f"{label}={subject}")]
        self.command("run", *self.plan(**changed), *given, "--out", self.out / name)
        return self.out / name / "run.json"

    @property
    def placements(self) -> dict[str, int]:
        """The label of each other placement and its power of two."""
        return {f"placed-{2**power}": power for power in self.policy["placements"]}

    def noise_of(self, calibration: Sequence[Path]) -> list[str | Path]:
        return [*calibration, "--base", BASE, "--again", AGAIN, *(text for label in self.placements for text in ("--placed", label))]

    def check(self, run: Path, candidate: str, calibration: Sequence[Path], out: Path, *more: str | Path) -> tuple[int, dict[str, Any]]:
        given = ("--candidate", candidate, "--calibration", *self.noise_of(calibration))
        status = self.command("check", run, *given, "--out", out, *more, allowed=(0, 1, 2))
        return status, json.loads((out / "verdict.json").read_text())

    # --- The steps ---

    def build(self) -> None:
        """Build everything before anything is measured, and keep what each wheel was built from."""
        commit = self.args.base or self.policy["baselines"][-1]["commit"]
        resolved = subjects.resolve_commit(self.args.repo, "commit", commit)
        self.base = f"commit:{resolved['commit']}"
        records = {BASE: subjects.build(self.store, self.args.repo, resolved, cli.log)}
        for label, power in self.placements.items():
            # Every function starts at a multiple of 2**power bytes, so the code is the same and its addresses are not.
            flags = f"-C llvm-args=-align-all-functions={power}"
            records[label] = subjects.build(self.store, self.args.repo, resolved, cli.log, flags)
            self.placed[label] = f"wheel-sha256:{records[label]['wheel_sha256']}"
        candidate = subjects.resolve(self.store, self.args.repo, f"{CANDIDATE}={self.args.candidate}", cli.log)
        self.candidate = f"wheel-sha256:{candidate['wheel_sha256']}"
        records[CANDIDATE] = {"requested": candidate["requested"], "commit": candidate["commit"], "build": candidate["build"]}
        self.out.mkdir(parents=True, exist_ok=True)
        output.write_new({self.out / "builds.json": output.to_json(records)})

    def calibrate(self) -> list[Path]:
        builds = {BASE: self.base, AGAIN: self.base, **self.placed}
        runs = [self.measure(f"calibration-{i + 1}", builds) for i in range(self.policy["calibration_runs"])]
        self.command("calibrate", *self.noise_of(runs), "--out", self.out)
        return runs

    def judge(self, calibration: Sequence[Path]) -> int:
        run = self.measure("check", {BASE: self.base, AGAIN: self.base, CANDIDATE: self.candidate})
        self.command("diagnose", run, "--out", run.parent)
        status, _ = self.check(run, CANDIDATE, calibration, run.parent, "--diagnostics", run.parent / "diagnostics.json")
        return status

    def controls(self, calibration: Sequence[Path]) -> list[dict[str, Any]]:
        good = self.store.wheel_path(subjects.resolve(self.store, self.args.repo, f"{BASE}={self.base}", cli.log)["wheel_sha256"])
        wheels = self.store.root / "tmp" / f"controls-{self.out.name}"
        shutil.rmtree(wheels, ignore_errors=True)
        made = {**faults.controls(good, wheels), "dependencies": faults.make(good, wheels / "faults")["dependencies"]}
        builds = {BASE: self.base, AGAIN: self.base, **{name: f"wheel:{made[name]}" for name in BUILDS}}
        run = self.measure("controls/run", builds)
        shutil.rmtree(wheels)
        self.command("diagnose", run, "--out", run.parent)
        again = {BASE: self.base, AGAIN: self.base, "clean": self.base}
        other = self.measure("controls/incompatible", again, workloads=["group_sum"], batch_size=1024, blocks=1)
        return self.judge_controls(run, other, calibration)

    def judge_controls(self, run: Path, other: Path, calibration: Sequence[Path]) -> list[dict[str, Any]]:
        """Judge the builds in ``run`` and the inputs made here. ``other`` is a run of another layout. Nothing is measured."""
        root = self.out / "controls"
        observed = ("--diagnostics", run.parent / "diagnostics.json")
        inputs = root / "inputs"
        inputs.mkdir()
        saved, noise = (json.loads(path.read_text()) for path in (run, calibration[1]))

        def truncated(name: str, whole: Path) -> Path:
            (inputs / name).write_bytes(whole.read_bytes()[: whole.stat().st_size // 2])
            return inputs / name

        def written(name: str, changed: dict[str, Any]) -> Path:
            (inputs / name).write_bytes(output.to_json(changed))
            return inputs / name

        def spoiled(instead: Path) -> list[Path]:
            return [calibration[0], instead, *calibration[2:]]

        given: dict[str, tuple[Path, str, Sequence[Path]]] = {
            "missing-run": (inputs / "no-such-run.json", "clean", calibration),
            "truncated-run": (truncated("truncated-run.json", run), "clean", calibration),
            "missing-calibration": (run, "slow", spoiled(inputs / "no-such-calibration.json")),
            "truncated-calibration": (run, "slow", spoiled(truncated("truncated-calibration.json", calibration[1]))),
            "incomplete-calibration": (run, "slow", spoiled(written("incomplete-calibration.json", without_a_process(noise, BASE)))),
            "incomplete-run": (written("incomplete-run.json", without_a_process(saved, "clean")), "clean", calibration),
            "incompatible-run": (other, "clean", calibration),
            "other-answer": (written("other-answer.json", with_changed(saved, "filter_project", another_answer)), "clean", calibration),
            "unmeasured-blocks": (written("unmeasured-blocks.json", with_changed(saved, "group_sum", unmeasured)), "slow", calibration),
            "uncalibrated": (run, "slow", calibration[:1]),
        }
        rows = []
        for name, expected in {**BUILDS, **INPUTS}.items():
            out = root / name
            out.mkdir()
            if name != "clean":
                # Each starts beside a verdict that passed, which must not survive it.
                for file in ("verdict.json", "verdict.md"):
                    shutil.copy(root / "clean" / file, out / file)
            where = given.get(name, (run, name, calibration))
            status, verdict = self.check(*where, out, *(observed if name in BUILDS else ()))
            rows.append(
                {
                    "control": name,
                    "expected": expected._asdict(),
                    "exit": status,
                    "verdict": verdict["verdict"],
                    "reason_code": verdict["reason_code"],
                    "deviations": deviations(expected, status, verdict),
                }
            )
        output.write_new({root / "controls.json": output.to_json(rows), root / "controls.md": render_controls(rows).encode()})
        return rows

    def run(self) -> int:
        if self.out.exists() and any(self.out.iterdir()):
            raise StepFailed(f"{self.out} is not empty")
        if self.args.controls:
            self.require_judgeable()
        self.build()
        calibration = self.calibrate()
        status = self.judge(calibration)
        parts = [self.out / "check" / "verdict.md", self.out / "calibration.md"]
        failed: list[str] = []
        if self.args.controls:
            failed = [row["control"] for row in self.controls(calibration) if row["deviations"]]
            parts.insert(1, self.out / "controls" / "controls.md")
        notice = f"**Do not use this verdict.** Controls that were not judged as they should be: {', '.join(failed)}.\n\n" if failed else ""
        summary = notice + "\n".join(part.read_text() for part in parts)
        output.write_new({self.out / "summary.md": summary.encode()})
        return 2 if failed else status


def render_controls(rows: list[dict[str, Any]]) -> str:
    lines = ["# Controls", "", "| Control | Exit | Verdict | Reason | As expected |", "|---|---|---|---|---|"]
    for row in rows:
        as_expected = "yes" if not row["deviations"] else f"**no**: {'; '.join(row['deviations'])}"
        lines.append(f"| {row['control']} | {row['exit']} | {row['verdict']} | `{row['reason_code']}` | {as_expected} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="a new directory")
    parser.add_argument("--candidate", default="commit:HEAD", metavar="KIND:VALUE", help="as for cli.py run (default: commit:HEAD)")
    parser.add_argument("--base", metavar="REV", help="another base than the promoted baseline")
    parser.add_argument("--controls", action="store_true", help="also check builds and inputs with known faults")
    parser.add_argument("--workload", action="append", metavar="GLOB", help="of the policy's suite (default: the policy's); --controls needs those it is judged on")
    parser.add_argument("--cpus", help="CPUs measured processes may use, such as 0-3")
    parser.add_argument("--store", type=Path, default=cli.default_store(), help="as for cli.py")
    parser.add_argument("--repo", type=Path, default=cli.REPO, help="as for cli.py")
    args = parser.parse_args(argv)
    try:
        return Job(args).run()
    except (StepFailed, subjects.InvalidInput, output.OutputExists, OSError, ValueError) as error:
        cli.log(f"error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
