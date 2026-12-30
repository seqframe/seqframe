"""What each build of a saved run executed: collected next to the run, never inside it (#671).

A run's timings come from processes that observe nothing. ``collect`` asks the
same builds the same questions again in observed processes and writes a record
of its own, which names the run by digest. So a run needs no diagnostics, an
old run reads as it always did, and no observed time gets into a ratio.

A record of one subject, lane and workload is one of:

- ``captured``: the plans and direct readers that ran, with their metrics;
- ``planned``: only the plan the build makes, since it cannot say what it runs;
- ``unpaired``: the process did not do what the run's did, so it explains nothing;
- ``unavailable``: there is nothing, with the reason.

``compare_plans`` diffs two subjects. It is advice for whoever reads a ratio:
it holds no timing and no threshold, and a changed plan is not a regression.
"""

from __future__ import annotations

import datetime
import difflib
import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from statistics import median
from typing import Any

from . import compare, host, plans, runner
from .output import keep
from .record import (
    AMOUNT,
    COUNT,
    CPUS,
    DIGEST,
    ENGINE,
    EQUIVALENT,
    FLAG,
    INDEX,
    LANES,
    LAYOUT,
    NULL,
    OBJECT_ID,
    POSITIVE,
    TEXT,
    VALID,
    Check,
    IncompatibleRun,
    Run,
    _by,
    _fields,
    _is_moment,
    _list,
    _map,
    _maybe,
    _object,
    _one_of,
    _that,
)
from .stats import ratio
from .subjects import EnvironmentMismatch, InvalidInput, environment, sha256_file

SCHEMA = "ltseq-crossver-diagnostics/1"
PLAN_DIFF_SCHEMA = "ltseq-crossver-plan-diff/1"
COLLECTOR = "diagnose.py"
KINDS = ("plain", "captured")

CAPTURED, PLANNED, UNPAIRED, UNAVAILABLE = "captured", "planned", "unpaired", "unavailable"
TIMES = ("plan_s", "execute_s", "wall_s", "cpu_s", "first_output_s")


class Unpairable(IncompatibleRun):
    """A run that diagnostics taken here and now would not explain."""


# --- The definition -----------------------------------------------------------


def _metric(kind: str) -> Check:
    """A metric, whose pairs have a second number if its kind has one and ``null`` if not."""
    second = INDEX if kind in plans.PAIRS else NULL

    def pair(value: Any, path: str) -> Iterator[str]:
        if not isinstance(value, list) or len(value) != 2:
            yield f"{path} is not a pair"
            return
        yield from INDEX(value[0], f"{path}[0]")
        yield from second(value[1], f"{path}[1]")

    combined = NULL if plans.COMBINED[kind] is None else pair
    return _fields({"kind": TEXT, "by_partition": _map(pair), "combined": combined})


KEYS = _list(_fields({"expr": TEXT, "descending": _maybe(FLAG), "nulls_first": _maybe(FLAG)}), empty=True)
METRIC = _by("kind", {kind: _metric(kind) for kind in plans.COMBINED})
NODE = _fields(
    {
        **dict.fromkeys(("name", "display", "partitioning"), TEXT),
        "parent": _maybe(INDEX),
        "held": FLAG,
        "partitions": INDEX,
        "output_ordering": KEYS,
        "required_ordering": _list(_maybe(_fields({"hard": FLAG, "alternatives": _list(KEYS)})), empty=True),
        "required_distribution": _list(TEXT, empty=True),
        "maintains_order": _list(FLAG, empty=True),
        "fetch": _maybe(INDEX),
        "details": _map(TEXT, empty=True),
        "metrics": _maybe(_map(METRIC, empty=True)),
        "rows_in": _maybe(INDEX),
        "active_partitions": _maybe(INDEX),
    }
)
EXECUTION = _fields(
    {
        "site": TEXT,
        "target_partitions": INDEX,
        "batch_size": INDEX,
        "options": _map(_maybe(_that(lambda v: isinstance(v, str), "a string")), empty=True),
        "physical_plan": TEXT,
        "nodes": _list(NODE),
        "fingerprint": DIGEST,
    }
)
ROUTE = _fields(
    {
        "route": TEXT,
        "outcome": _one_of("ran", "declined", "not_eligible", "failed"),
        "reason": _maybe(TEXT),
        **dict.fromkeys(("tasks", "threads", "pool"), _maybe(INDEX)),
    }
)
KEY = {
    **dict.fromkeys(("subject", "suite", "lane", "workload", "dataset"), TEXT),
    "wheel_sha256": DIGEST,
    "commit": _maybe(OBJECT_ID),
    "dataset_sha256": DIGEST,
}
# As a run's samples: only a first output can be missing. ``_trial_problems`` says when.
SERIES = _fields(
    {
        **dict.fromkeys(("plan_s", "execute_s", "cpu_s"), _list(AMOUNT)),
        "wall_s": _list(POSITIVE),
        "first_output_s": _list(_maybe(POSITIVE)),
    }
)
PAIRED = {
    **KEY,
    "status": TEXT,
    "adapter": TEXT,
    "contract": TEXT,
    # What was asked for: the plan's pin, or the build's own default.
    "engine": ENGINE,
    # The digests of the results of each kind of trial, all judged by the reference as the run's were.
    "results": _fields({"plain": _list(DIGEST, unique=True), "captured": _maybe(_list(DIGEST, unique=True))}),
    "same_digests_as_run": FLAG,
    "timings": _fields({"plain": SERIES, "captured": _maybe(SERIES)}),
    # Medians of wall time: the run's own trials, and each kind of trial here over what it is read against.
    "run_wall_s": AMOUNT,
    "plain_over_run": _maybe(AMOUNT),
    "captured_over_plain": _maybe(AMOUNT),
    "missing": _map(TEXT, empty=True),
}
RECORD = _by(
    "status",
    {
        CAPTURED: _fields(
            {
                **PAIRED,
                "engine_version": TEXT,
                "fingerprint": DIGEST,
                # One per captured trial, in order; what is stored below is the last one's.
                "trial_fingerprints": _list(DIGEST),
                "text_fingerprint": _maybe(DIGEST),
                "executions": _list(EXECUTION, empty=True),
                "routes": _list(ROUTE, empty=True),
                "parallelism": _that(lambda v: isinstance(v, dict), "an object"),
                "aggregations": _list(_that(lambda v: isinstance(v, dict), "an object"), empty=True),
            }
        ),
        PLANNED: _fields({**PAIRED, "hook": TEXT, "physical_plan": TEXT, "text_fingerprint": DIGEST}),
        UNPAIRED: _fields({**KEY, "status": TEXT, "reasons": _list(TEXT)}),
        UNAVAILABLE: _fields({**KEY, "status": TEXT, "reasons": _list(TEXT)}),
    },
)
DIAGNOSTICS = _fields(
    {
        "schema": _one_of(SCHEMA),
        "started": _that(_is_moment, "a time with its zone"),
        "run_sha256": DIGEST,
        "suite_sha256": DIGEST,
        "collector_sha256": DIGEST,
        "warmups": COUNT,
        "trials": COUNT,
        "cpus": CPUS,
        "records": _list(RECORD),
    }
)


# Why the parts a reader would look for are not in a ``planned`` record.
NOT_OBSERVED = {
    "executions": "the build has no execution capture (seqframe._testing.capture_execution), so what ran is not known",
    "metrics": "the plan was made to be shown and did not run",
    "routes": "the build does not say whether a direct reader ran",
}


def _missing(executions: list[dict[str, Any]], routes: list[dict[str, Any]]) -> dict[str, str]:
    """Why the parts a reader would look for are not in a ``captured`` record."""
    missing = {}
    if not executions:
        missing["executions"] = "no plan was executed: a direct reader answered"
        missing["metrics"] = "a direct reader counts its tasks and threads only"
    if not routes:
        missing["routes"] = "no direct reader exists for what ran"
    return missing


def _overhead(timings: dict[str, Any], run_wall_s: float) -> dict[str, float | None]:
    """What each kind of trial took over what it is read against, by median wall time."""
    walls = {kind: median(timings[kind]["wall_s"]) if timings[kind] else None for kind in KINDS}
    return {
        "plain_over_run": ratio(walls["plain"], run_wall_s),
        "captured_over_plain": ratio(walls["captured"], walls["plain"]),
    }


def _derived(executions: list[dict[str, Any]], routes: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything of a captured record that follows from its plans and routes, so that nobody has to believe it."""
    # A stream's plan is what ``explain`` shows of the same table; a scalar's is inside its call.
    shown = next((e["physical_plan"] for e in executions if e["site"] == "arrow_stream"), None)
    return {
        "fingerprint": plans.fingerprint(executions, routes),
        "text_fingerprint": shown and plans.text_fingerprint(shown),
        "parallelism": plans.parallelism(executions, routes),
        "aggregations": [{"execution": i, **a} for i, e in enumerate(executions) for a in plans.aggregations(e)],
        "missing": _missing(executions, routes),
    }


def _trial_problems(r: dict[str, Any], trials: int) -> Iterator[str]:
    """Why a record does not have what each of its trials left, once.

    A short series would hide the trials it lacks: with one fingerprint left of
    five, a plan that changed between trials reads as a stable one.
    """
    series = {
        f"timings.{kind}.{name}": values for kind in KINDS if r["timings"][kind] for name, values in r["timings"][kind].items()
    }
    if r["status"] == CAPTURED:
        series["trial_fingerprints"] = r["trial_fingerprints"]
    if other := [f"{len(values)} of {name}" for name, values in series.items() if len(values) != trials]:
        yield f"it has {', '.join(other)}, not one for each of the {trials} trials"
        return
    for kind in KINDS:
        if len(r["results"][kind] or ()) > trials:
            yield f"its {trials} {kind} trials have {len(r['results'][kind])} different results"
    firsts = [first for name, values in series.items() if name.endswith(".first_output_s") for first in values]
    # They answered one question, so either all of them had a first batch or none did.
    if None in firsts and any(first is not None for first in firsts):
        yield "only some of its trials have a first output"
    for kind in KINDS:
        times = r["timings"][kind]
        for trial in range(trials) if times else ():
            wall, first = times["wall_s"][trial], times["first_output_s"][trial]
            if not math.isclose(times["plan_s"][trial] + times["execute_s"][trial], wall, rel_tol=1e-6):
                yield f"the parts of {kind} trial {trial} do not add up to its wall time"
            if first is not None and first > wall:
                yield f"{kind} trial {trial} has a first output after its end"


def _record_problems(r: dict[str, Any], trials: int) -> Iterator[str]:
    """What a record states and its own measurements do not give."""
    if r["status"] in (CAPTURED, PLANNED):
        if any((r[part]["captured"] is None) == (r["status"] == CAPTURED) for part in ("results", "timings")):
            yield f"its captured trials do not fit a {r['status']} record"
            return
        if problems := list(_trial_problems(r, trials)):
            yield from problems
            return
        overhead = _overhead(r["timings"], r["run_wall_s"])
        yield from (f"its {name} does not follow from its timings" for name in overhead if r[name] != overhead[name])
    if r["status"] == CAPTURED:
        for i, e in enumerate(r["executions"]):
            parents = [node["parent"] for node in e["nodes"]]
            if parents[0] is not None or any(p is None or p >= n for n, p in enumerate(parents) if n):
                yield f"execution {i} is not a tree"
                return
            if problems := list(plans.misshapen(e["nodes"])):  # What follows from a plan needs its inputs.
                yield from (f"execution {i} is not whole: {why}" for why in problems)
                return
            if e["fingerprint"] != plans.plan_fingerprint(e["nodes"]):
                yield f"the fingerprint of execution {i} is not its plan's"
            yield from (f"{what} in execution {i} does not follow from its metrics" for what in plans.underived(e["nodes"]))
        if not r["executions"] and not r["routes"]:
            yield "it holds nothing that ran"
        derived = json.loads(json.dumps(_derived(r["executions"], r["routes"])))
        yield from (f"its {name} does not follow from its plans" for name in derived if r[name] != derived[name])
        stream = next((e["nodes"] for e in r["executions"] if e["site"] == "arrow_stream"), None)
        first = r["timings"]["captured"]["first_output_s"][-1]
        if first is not None and stream is None:
            yield "its trials have a first output, and nothing it ran is a stream"
        elif first is None and stream and plans.rows_out(stream, 0):
            yield "its trials have no first output, and its stream returned rows"
        if r["trial_fingerprints"][-1] != r["fingerprint"]:
            yield "its fingerprint is not its last trial's"
    elif r["status"] == PLANNED and r["text_fingerprint"] != plans.text_fingerprint(r["physical_plan"]):
        yield "its text_fingerprint is not its plan's"
    elif r["status"] == PLANNED and r["missing"] != NOT_OBSERVED:
        yield "its missing is not that of a plan that was only shown"


def _identity_problems(records: list[dict[str, Any]]) -> Iterator[str]:
    """The records that are of another build than the first one under their subject's label."""
    first: dict[str, dict[str, Any]] = {}
    for r in records:
        known = first.setdefault(r["subject"], r)
        for name in ("wheel_sha256", "commit"):
            if r[name] != known[name]:
                yield (
                    f"{r['subject']}, {r['lane']}, {r['workload']}: its {name} is {r[name]}, "
                    f"but {known[name]} in {known['lane']}, {known['workload']}, and a subject is one build"
                )


class Diagnostics:
    """Diagnostics that were checked. There is no other way to make them."""

    def __init__(self, data: bytes) -> None:
        try:
            value = json.loads(data, object_pairs_hook=_object)
        except (ValueError, RecursionError) as error:
            raise IncompatibleRun(f"these are no readable diagnostics: {error}") from error
        if isinstance(value, dict) and value.get("schema") != SCHEMA:
            raise IncompatibleRun(f"the diagnostics have the schema {value.get('schema')!r}, not {SCHEMA!r}")
        problems = list(DIAGNOSTICS(value, ""))
        problems += [] if problems else _identity_problems(value["records"])
        self._records: dict[tuple[str, str, str], dict[str, Any]] = {}
        for r in value["records"] if not problems else ():
            key = r["subject"], r["lane"], r["workload"]
            problems += [f"{', '.join(key)}: {why}" for why in _record_problems(r, value["trials"])]
            problems += [f"{', '.join(key)} is there twice"] if key in self._records else []
            self._records[key] = r
        if problems:
            raise IncompatibleRun(f"the diagnostics are not whole: {'; '.join(problems[:5])}")
        self.data = data
        self.sha256 = hashlib.sha256(data).hexdigest()
        self._value = value

    def __getitem__(self, name: str) -> Any:
        return self._value[name]

    @property
    def subjects(self) -> list[str]:
        return list(dict.fromkeys(r["subject"] for r in self["records"]))

    def of(self, label: str) -> dict[tuple[str, str], dict[str, Any]]:
        """The records of one subject, by lane and workload."""
        if label not in self.subjects:
            raise IncompatibleRun(f"the diagnostics have no subject {label!r}, only {', '.join(self.subjects)}")
        return {(lane, workload): r for (subject, lane, workload), r in self._records.items() if subject == label}


def read(path: Path) -> Diagnostics:
    try:
        return Diagnostics(path.read_bytes())
    except OSError as error:
        raise InvalidInput(f"{path} are no readable diagnostics: {error}") from error


# --- Collecting ---------------------------------------------------------------


def require_pairable(session: runner.Session, run: Run) -> None:
    """Refuse a run whose suite, locked dependencies or machine are not the ones here, before anything is built."""
    machine = host.describe(run["plan"]["cpus"])
    here = {
        "the suite and the harness files it runs with": (session.suite_sha256, run["suite"]["sha256"]),
        "the locked dependencies": (sha256_file(session.requirements), run["requirements_sha256"]),
        **{f"host.{name}": (machine.get(name), run["host"][name]) for name in run["host"]},
    }
    if differing := [name for name, (now, then) in here.items() if now != then]:
        raise Unpairable(
            f"diagnostics taken here would not explain this run: {', '.join(differing)} changed since. "
            "The run itself stays valid; measure it again to pair it"
        )


def _series(trials: list[dict[str, Any]]) -> dict[str, list[Any]]:
    return {name: [t[name] for t in trials] for name in TIMES}


def _runtime(interpreter: dict[str, Any]) -> dict[str, str]:
    """What a process ran with, one entry for each thing that can change on its own."""
    installed = {f"dependency {name}": version for name, version in interpreter["dependencies"].items()}
    return {"Python": interpreter["python"], "implementation": interpreter["implementation"], **installed}


def _pairing(o: dict[str, Any], mine: list[dict[str, Any]], interpreter: dict[str, Any]) -> list[str]:
    """Why an observed process did not do what the run's processes did, with the ``interpreter`` they had.

    The lock being the same does not settle the last: an environment is used
    again as it is, whatever was installed into it since, and one that is made
    again can get another patch release of Python.

    Both kinds of its trials are judged: a time next to a wrong result is no
    measure of what the capture costs.
    """
    then = mine[0]
    found = [
        f"its {name} is {o.get(name)}, the run's {then.get(name)}"
        for name in ("adapter", "contract", "engine")
        if o.get(name) != then.get(name)
    ]
    if "interpreter" in o:  # A process that died could not say, and its failure is the reason then.
        now, before = _runtime(o["interpreter"]), _runtime(interpreter)
        found += [
            f"its {name} is {now.get(name, 'not installed')}, the run's {before.get(name, 'not installed')}"
            for name in sorted(now.keys() | before.keys())
            if now.get(name) != before.get(name)
        ]
    sides = {f"its {kind} trials are": j for kind, j in o["judged"].items()} if "judged" in o else {"it is": o}
    for what, side in sides.items():
        if side["status"] != then["status"]:
            found.append(f"{what} {side['status']}, the run {then['status']}: {side.get('reason') or 'no reason was given'}")
    return found


def _observed(
    o: dict[str, Any], mine: list[dict[str, Any]], inputs: list[str], scrub: Callable[[Any], Any]
) -> dict[str, Any]:
    """The record of a process that answered as the run's did."""
    before = {r["sha256"] for other in mine for r in other["results"]}
    timings = {kind: _series(o["timings"][kind]) if o["timings"][kind] else None for kind in KINDS}
    results = {kind: [r["sha256"] for r in o["results"][kind]] if kind in o["results"] else None for kind in KINDS}
    run_wall = median(v for other in mine for v in other["samples"]["wall_s"])
    record = {
        **{name: o[name] for name in ("adapter", "contract", "engine")},
        "results": results,
        "same_digests_as_run": all(digest in before for found in results.values() for digest in found or ()),
        "timings": timings,
        "run_wall_s": run_wall,
        **_overhead(timings, run_wall),
    }
    if o["captures"]:
        trials = [
            ([plans.normalized(e, inputs, scrub) for e in seen["executions"]], seen["routes"]) for seen in o["captures"]
        ]
        executions, routes = trials[-1]
        return {
            "status": CAPTURED,
            **record,
            "engine_version": o["captures"][-1]["engine"],
            "trial_fingerprints": [plans.fingerprint(*trial) for trial in trials],
            "executions": executions,
            "routes": routes,
            **_derived(executions, routes),
        }
    if o["explained"] is None:
        why = (
            "the build has no hook that shows a plan"
            if o["terminal"] == "stream"
            else "a scalar plans and runs inside its call, and the build has no execution capture"
        )
        return {"status": UNAVAILABLE, "reasons": [why]}
    text = scrub(plans.normalizer(inputs)(o["explained"]["physical_plan"])).rstrip()
    return {
        "status": PLANNED,
        **record,
        "missing": NOT_OBSERVED,
        "hook": o["explained"]["hook"],
        "physical_plan": text,
        "text_fingerprint": plans.text_fingerprint(text),
    }


def collect(
    session: runner.Session,
    run: Run,
    subjects: list[dict[str, Any]],
    log: Callable[[str], None],
    data: runner.DataOptions = runner.DataOptions(),
) -> Diagnostics:
    """Observe every subject, lane and workload of ``run`` that has a result there."""
    plan, suite, store = run["plan"], session.suite, session.store
    started = datetime.datetime.now(datetime.UTC)
    if other := [s["label"] for s in subjects if s["wheel_sha256"] != run.subject(s["label"])["wheel_sha256"]]:
        raise Unpairable(f"{', '.join(other)} could only be built again, and not as the wheel the run measured")
    collector = (runner.HERE / COLLECTOR).read_bytes()
    # Next to the suite's own files, but not in their digest: it does not change what the run's processes did.
    with (session.directory / "crossver" / COLLECTOR).open("xb") as file:
        file.write(collector)
    reference = environment(store, None, session.requirements)
    used = {suite.workload(name).dataset for name in plan["workloads"]}
    files, descriptions, _ = runner.prepare(session, reference, suite, used, data, log)
    recorded = run["suite"]["datasets"]
    if changed := [name for name in used if descriptions[name]["sha256"] != recorded[name]["sha256"]]:
        raise Unpairable(f"the data of the run is not the data here: {', '.join(sorted(changed))}")

    pythons: dict[str, Path] = {}
    unusable: dict[str, str] = {}
    for subject in subjects:
        try:
            pythons[subject["label"]] = environment(store, subject["wheel_sha256"], session.requirements)
        except EnvironmentMismatch as error:
            unusable[subject["label"]] = str(error)

    records: list[dict[str, Any]] = []
    pending: list[tuple[int, dict[str, Any], list[dict[str, Any]], list[str]]] = []
    for name in plan["workloads"]:
        log(f"observing {name}")
        for lane in plan["lanes"]:
            for subject in subjects:
                label, workload = subject["label"], suite.workload(name)
                source = files[workload.dataset]
                key = {
                    "subject": label,
                    "wheel_sha256": subject["wheel_sha256"],
                    "commit": run.subject(label)["commit"],
                    "suite": f"{suite.id}/{suite.version}",
                    "lane": lane,
                    "workload": name,
                    "dataset": workload.dataset,
                    "dataset_sha256": recorded[workload.dataset]["sha256"],
                }
                outcome = compare.side(run, label, lane, name)
                if outcome["status"] not in compare.SUMMARIZED or label in unusable:
                    why = unusable.get(label) or f"the run has no timing to explain: it is {outcome['status']}"
                    records.append({**key, "status": UNAVAILABLE, "reasons": [why, *outcome["reasons"]]})
                    continue
                export = session.directory / f"observed-{len(records)}.arrow"
                exports = {kind: f"{export}.{kind}" for kind in KINDS}
                request = {**runner.question(session, subject, name, lane, plan, source, export), "exports": exports}
                answer = session.call(pythons[label], COLLECTOR, request)
                mine = run.observations(label, lane, name)
                if answer["status"] == "measured":
                    judged = {
                        kind: {"workload": name, "contract": answer["contract"], "export": exports[kind], "results": results}
                        for kind, results in answer["results"].items()
                    }
                    observed = {**answer, "judged": judged}
                    # DataFusion gives paths absolute; the store may be reached through a link.
                    pending.append((len(records), observed, mine, [str(source), str(source.resolve())]))
                    records.append(key)
                else:
                    reasons = _pairing(answer, mine, run.subject(label)["interpreter"])
                    records.append({**key, "status": UNPAIRED, "reasons": reasons})
    runner.validate(session, reference, files, [j for _, observed, _, _ in pending for j in observed["judged"].values()])
    for index, observed, mine, inputs in pending:
        if reasons := _pairing(observed, mine, run.subject(records[index]["subject"])["interpreter"]):
            records[index] |= {"status": UNPAIRED, "reasons": reasons}
        else:
            records[index] |= _observed(observed, mine, inputs, session.scrub)
    value = {
        "schema": SCHEMA,
        "started": started.isoformat(timespec="seconds"),
        "run_sha256": run.sha256,
        "suite_sha256": session.suite_sha256,
        "collector_sha256": hashlib.sha256(collector).hexdigest(),
        **{name: plan[name] for name in ("warmups", "trials", "cpus")},
        "records": records,
    }
    result = Diagnostics((json.dumps(session.scrub(value)) + "\n").encode())
    keep(store.root / "diagnostics" / f"{result.sha256}.json", result.data)
    return result


# --- Comparing ----------------------------------------------------------------

SAME, PLAN_CHANGED, ROUTE_CHANGED = "same_plan", "plan_changed", "route_changed"
UNSTABLE, NOT_COMPARABLE = "unstable", "not_comparable"


def _operators(executions: list[dict[str, Any]]) -> Counter[str]:
    return Counter(node["name"] for e in executions for node in e["nodes"])


def _layout(r: dict[str, Any], prefix: str = "") -> dict[str, int | None]:
    """The layout a record ran at, or with ``default_`` the one its build has by itself."""
    return {name: r["engine"] and r["engine"][prefix + name] for name in LAYOUT}


def _changed_fields(base: list[dict[str, Any]], candidate: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """What differs in each operator, where both sides have the same operators in the same places."""
    shapes = [[(e["site"], [(n["name"], n["parent"]) for n in e["nodes"]]) for e in side] for side in (base, candidate)]
    if shapes[0] != shapes[1]:
        return None
    return [
        {"execution": i, "node": n, "name": a["name"], "field": field, "base": a[field], "candidate": b[field]}
        for i, (before, after) in enumerate(zip(base, candidate, strict=True))
        for n, (a, b) in enumerate(zip(before["nodes"], after["nodes"], strict=True))
        for field in plans.structure(a)
        if a[field] != b[field]
    ]


def _plan_text(r: dict[str, Any]) -> list[str]:
    if r["status"] == PLANNED:
        return r["physical_plan"].splitlines()
    return [line for e in r["executions"] for line in (f"-- {e['site']}", *e["physical_plan"].splitlines())]


def _changes(base: dict[str, Any], candidate: dict[str, Any], *, text_only: bool) -> dict[str, Any]:
    if text_only:  # The one plan both can show.
        shown = [next(e for e in r["executions"] if e["site"] == "arrow_stream") if r["status"] == CAPTURED else r for r in (base, candidate)]
        texts = [s["physical_plan"].splitlines() for s in shown]
        names = [plans.text_operators(s["physical_plan"]) for s in shown]
        routes = fields = None
    else:
        texts = [_plan_text(r) for r in (base, candidate)]
        names = [_operators(r["executions"]) for r in (base, candidate)]
        taken = [plans.taken(r["routes"]) for r in (base, candidate)]
        routes = {"base": taken[0], "candidate": taken[1]} if taken[0] != taken[1] else None
        fields = _changed_fields(base["executions"], candidate["executions"])
    before, after = names
    operators = None
    if before is not None and after is not None:
        operators = {"added": dict(sorted((after - before).items())), "removed": dict(sorted((before - after).items()))}
    return {
        "operators": operators,
        "routes": routes,
        "fields": fields,
        "text": list(difflib.unified_diff(*texts, "base", "candidate", n=1, lineterm="")),
    }


def _compare_records(base: dict[str, Any], candidate: dict[str, Any], differing: list[str]) -> dict[str, Any]:
    def ended(status: str, reasons: list[str]) -> dict[str, Any]:
        return {"status": status, "basis": None, "reasons": reasons, "changes": None}

    sides = (("base", base), ("candidate", candidate))
    if lacking := [f"{name}: {why}" for name, r in sides if r["status"] in (UNPAIRED, UNAVAILABLE) for why in r["reasons"]]:
        return ended(UNAVAILABLE, lacking)
    differing = [*differing, *(f"{name} differs" for name in ("dataset_sha256", "contract") if base[name] != candidate[name])]
    if base["lane"] == EQUIVALENT:  # The pin is part of the question, and what a build would do without it is not.
        pins = [{f"pinned {name}": value for name, value in _layout(r).items()} for r in (base, candidate)]
        differing += compare.differences(*pins)
    if differing:
        return ended(NOT_COMPARABLE, differing)
    if unstable := [name for name, r in sides if r["status"] == CAPTURED and len(set(r["trial_fingerprints"])) > 1]:
        return ended(UNSTABLE, [f"the {name}'s trials did not all run the same plan" for name in unstable])
    notes = []
    if base["adapter"] != candidate["adapter"]:
        notes.append(f"the base ran {base['adapter']}, the candidate {candidate['adapter']}")
    if base["engine"] != candidate["engine"]:
        defaults = [{f"default {name}": value for name, value in _layout(r, "default_").items()} for r in (base, candidate)]
        notes += compare.differences(*defaults)
    if base["status"] == candidate["status"] == CAPTURED:
        if base["engine_version"] != candidate["engine_version"]:
            notes.append(f"the engine is {base['engine_version']} against {candidate['engine_version']}")
        if base["fingerprint"] == candidate["fingerprint"]:
            return {"status": SAME, "basis": "execution", "reasons": notes, "changes": None}
        changes = _changes(base, candidate, text_only=False)
        sites = [[e["site"] for e in r["executions"]] for r in (base, candidate)]
        status = ROUTE_CHANGED if changes["routes"] or sites[0] != sites[1] else PLAN_CHANGED
        return {"status": status, "basis": "execution", "reasons": notes, "changes": changes}
    texts = [r["text_fingerprint"] for r in (base, candidate)]
    if None in texts:
        return ended(UNAVAILABLE, ["one build only shows a plan, and the other has no plan of that kind"])
    notes.append("only the text of the plans was compared: a build cannot say what it executed")
    same = texts[0] == texts[1]
    return {
        "status": SAME if same else PLAN_CHANGED,
        "basis": "text",
        "reasons": notes,
        "changes": None if same else _changes(base, candidate, text_only=True),
    }


def compare_plans(base_of: Diagnostics, base: str, candidate_of: Diagnostics, candidate: str) -> dict[str, Any]:
    """How the plans of two subjects differ. Pure, and without a word on which is faster."""
    if base_of.sha256 == candidate_of.sha256 and base == candidate:
        raise IncompatibleRun("a subject's plans cannot be compared with themselves")
    before, after = base_of.of(base), candidate_of.of(candidate)
    differing = ["the suites differ"] if base_of["suite_sha256"] != candidate_of["suite_sha256"] else []

    def describe(source: Diagnostics, label: str, records: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
        first = next(iter(records.values()))
        return {
            "label": label,
            "commit": first["commit"],
            "wheel_sha256": first["wheel_sha256"],
            "diagnostics_sha256": source.sha256,
            "run_sha256": source["run_sha256"],
        }

    return {
        "schema": PLAN_DIFF_SCHEMA,
        "advisory": True,
        "base": describe(base_of, base, before),
        "candidate": describe(candidate_of, candidate, after),
        "rows": [
            {"lane": lane, "workload": workload, **_compare_records(before[lane, workload], after[lane, workload], differing)}
            for lane in LANES
            for lane_of, workload in before
            if lane_of == lane and (lane, workload) in after
        ],
    }


def _in_short(row: dict[str, Any]) -> str:
    changes = row["changes"]
    if not changes:
        return ""
    if operators := changes["operators"]:
        parts = [f"+{n} {name}" for name, n in operators["added"].items()]
        parts += [f"-{n} {name}" for name, n in operators["removed"].items()]
    else:
        parts = ["operators not counted, see the text"]
    if routes := changes["routes"]:
        spell = (", ".join(f"{route} {outcome}" for route, outcome, _ in routes[side]) or "none" for side in ("base", "candidate"))
        parts.append(f"readers: {' to '.join(spell)}")
    parts += sorted({f"{f['name']}.{f['field']}" for f in changes["fields"] or ()})
    return "; ".join(parts) or "see the text"


def render(diff: dict[str, Any]) -> str:
    """The plan diff as Markdown."""
    sides = [diff[name] for name in ("base", "candidate")]
    lines = [
        f"# Plans of `{sides[0]['label']}` against `{sides[1]['label']}`",
        "",
        *(
            f"- {name.title()} `{s['label']}`: {'commit `' + s['commit'] + '`' if s['commit'] else 'commit not recorded'}, "
            f"wheel `{s['wheel_sha256'][:16]}`; run `{s['run_sha256'][:16]}`, diagnostics `{s['diagnostics_sha256'][:16]}`"
            for name, s in zip(("base", "candidate"), sides, strict=True)
        ),
        "",
        "Advisory. A changed plan is not a regression, and an unchanged one does not explain a ratio away.",
        "",
        "| Lane | Workload | Status | Compared | Changes |",
        "|---|---|---|---|---|",
    ]
    for row in diff["rows"]:
        cells = (row["lane"], row["workload"], row["status"].replace("_", " "), row["basis"] or "", _in_short(row))
        lines.append(f"| {' | '.join(cells)} |")
    notes: dict[str, list[str]] = {}
    for row in diff["rows"]:
        for reason in row["reasons"]:
            notes.setdefault(" ".join(reason.split())[:300], []).append(f"{row['lane']} `{row['workload']}`")
    if notes:
        lines.append("")
    for reason, where in notes.items():
        lines.append(f"- {'every row' if len(where) == len(diff['rows']) > 1 else ', '.join(where)}: {reason}")
    for row in diff["rows"]:
        if row["changes"] and row["changes"]["text"]:
            lines += ["", f"## {row['workload']}, {row['lane']}", "", "```diff", *row["changes"]["text"], "```"]
    return "\n".join(lines) + "\n"
