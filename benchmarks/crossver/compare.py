"""Compare two subjects of saved runs. Pure: the same runs always give the same diff.

A ratio is computed only between results that answer the same question, were
both validated, and ran in the same environment. Anything else gets a status
and its reasons instead. Nothing here judges a ratio: there is no threshold.

Every run here is a ``record.Run``, which was checked when it was read. What
is wrong with the observations of one subject is one of its ``defects`` and
leaves the results that use it without a ratio; the others stand. Two whole
subjects that contradict each other have no ratio between them.
"""

from __future__ import annotations

from statistics import median
from typing import Any, NamedTuple

from .api import PACKAGES
from .record import (
    DEFAULTS,
    EQUIVALENT,
    LANES,
    METRICS,
    READY,
    VALID,
    IncompatibleRun,
    Run,
    wheel_contents,
)
from .stats import ratio, summarize

DIFF_SCHEMA = "ltseq-crossver-diff/3"
FLAT_SCHEMA = "ltseq-crossver-flat/2"

# The statuses of a comparison. The first two have ratios.
COMPARABLE = "comparable"
EQUIVALENT_ADAPTER = "equivalent_adapter"
CHANGED_SEMANTICS = "changed_semantics"
# A side's own status, worst first. The worst of either side is the comparison's.
INVALID_RECORD = "invalid_record"
SIDE_PROBLEMS = (
    INVALID_RECORD,
    "environment_mismatch",
    "execution_failure",
    "wrong_result",
    "unsupported",
    "unverified",
)
# The statuses of a side whose samples are summarized.
SUMMARIZED = (VALID, "unverified")


def side(run: Run, label: str, lane: str, workload: str) -> dict[str, Any]:
    """One subject's outcome on one workload: its status and the summary of its samples."""
    subject = run.subject(label)
    if defects := run.defects(label, lane, workload):
        # Nothing it says can be relied on, so nothing of it is repeated.
        return {"status": INVALID_RECORD, "reasons": sorted(set(defects)), "adapters": [], "contracts": [], "engine": None}
    observations = run.observations(label, lane, workload)
    problems = [(o["status"], o["reason"]) for o in observations if o["status"] != VALID]
    if subject["status"] != READY:
        problems.append((subject["status"], subject["reason"]))
    status = next((s for s in SIDE_PROBLEMS if any(p[0] == s for p in problems)), VALID)
    engine = next((o["engine"] for o in observations if o.get("engine")), None)
    result: dict[str, Any] = {
        "status": status,
        "reasons": sorted({reason for s, reason in problems if s == status}),
        "adapters": sorted({o["adapter"] for o in observations if "adapter" in o}),
        "contracts": sorted({o["contract"] for o in observations if "contract" in o}),
        "engine": engine,
        "other_cpu_cores_max": max(
            (o["other_cpu_cores"] for o in observations if o.get("other_cpu_cores") is not None), default=None
        ),
    }
    if status not in SUMMARIZED:
        return result  # Its timings measure something else, so they are not summarized.
    metrics = {
        name: summarize([v for o in observations for v in o["samples"][name]]) for name in METRICS
    }
    metrics["setup_s"] = summarize([o["setup_s"] for o in observations])
    dataset = run["suite"]["workloads"][workload]["dataset"]
    rows = run["suite"]["datasets"][dataset]["rows"]
    wall = metrics["wall_s"]
    assert wall is not None
    result["metrics"] = metrics
    result["input_rows"] = rows
    result["rows_per_s"] = rows / wall["median"]
    return result


def environment(run: Run) -> dict[str, Any]:
    """Everything of a run but its data and its builds that must be equal for timings to be comparable.

    Storage is not here: with warm caches it moves the peak RSS alone (``mismatches``).
    """
    return {
        "suite": [run["suite"]["id"], run["suite"]["version"]],
        "suite digest": run["suite"]["sha256"],
        "dependency lock": run["requirements_sha256"],
        "warmups": run["plan"]["warmups"],
        "trials": run["plan"]["trials"],
        **{f"host.{k}": v for k, v in run["host"].items() if k != "storage"},
    }


def storage_of(run: Run, place: str) -> dict[str, Any]:
    """The storage of the ``store``'s environments or the ``dataset_cache``'s files.

    All of it is unknown in a run from before it was recorded.
    """
    storage = (run["host"].get("storage") or {}).get(place) or {}
    return {f"{place} {name}": storage.get(name) for name in ("filesystem", "block_bytes")}


def dataset_of(run: Run, workload: str) -> dict[str, Any]:
    """The digest of the data a workload read. Runs of other workloads may lack the suite's other data."""
    name = run["suite"]["workloads"][workload]["dataset"]
    return {f"dataset.{name}": run["suite"]["datasets"][name]["sha256"]}


def provenance(dataset: dict[str, Any]) -> dict[str, Any]:
    """The part of a recorded dataset that names it: its digest and, for the catalog's, where it is pinned."""
    catalog = dataset.get("catalog")
    sources = {s["source_id"]: s["sha256"] for s in dataset.get("sources", ())}
    return {"sha256": dataset["sha256"], "catalog": catalog, "sources": sources or None}


def differences(base: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    """Why two descriptions are not known to be of the same thing.

    A value neither side has is no evidence that they agree.
    """
    found = []
    for name in sorted(base.keys() | candidate.keys()):
        a, b = base.get(name), candidate.get(name)
        if a is None or b is None:
            found.append(f"{name} is not recorded for {'both' if a is b else 'the base' if a is None else 'the candidate'}")
        elif a != b:
            detail = "" if len(repr((a, b))) > 160 else f": {a} against {b}"
            found.append(f"{name} differs{detail}")
    return found


def conditions(run: Run, label: str) -> dict[str, Any]:
    """Everything but the build that a result of ``label`` depends on. ``mismatches`` compares two of these.

    This is the only list of it, and plain JSON, so that what is kept of a run
    without the run itself, such as a calibration (#600), is held to the same rule.
    """
    subject, plan = run.subject(label), run["plan"]
    interpreter = subject.get("interpreter")
    datasets = {w: run["suite"]["datasets"][run["suite"]["workloads"][w]["dataset"]] for w in plan["workloads"]}
    return {
        "run": run.sha256,
        "measured": subject["status"] == READY,
        "environment": environment(run),
        # Every process of a build without one died.
        "interpreter": interpreter and {f"interpreter.{k}": v for k, v in interpreter.items()},
        "lanes": {lane: pinned_layout(run, lane) for lane in plan["lanes"]},
        "workloads": {w: dataset_of(run, w) for w in plan["workloads"]},
        "storage_recorded": "storage" in run["host"],
        "store": storage_of(run, "store"),
        "dataset_cache": {w: storage_of(run, "dataset_cache") for w, d in datasets.items() if d["origin"] == "catalog"},
    }


def are_conditions(value: Any) -> bool:
    """Whether a value read from a file has the form of ``conditions``. What it lacks inside counts as not recorded."""
    flat, nested = ("environment", "store"), ("lanes", "workloads", "dataset_cache")
    return (
        isinstance(value, dict)
        and value.keys() == {"run", "measured", "interpreter", "storage_recorded", *flat, *nested}
        and isinstance(value["run"], str)
        and all(isinstance(value[name], bool) for name in ("measured", "storage_recorded"))
        and (value["interpreter"] is None or isinstance(value["interpreter"], dict))
        and all(isinstance(value[name], dict) for name in (*flat, *nested))
        and all(isinstance(part, dict) for name in nested for part in value[name].values())
    )


class Mismatches(NamedTuple):
    """Why results made under two conditions may not be compared, by how much of them that concerns."""

    everywhere: list[str]
    lanes: dict[str, list[str]]
    workloads: dict[str, list[str]]
    # By metric: these alone have no ratio.
    withheld: dict[str, list[str]]
    # By workload: what the ratios that are given take for granted.
    remarks: dict[str, list[str]]

    def of(self, lane: str, workload: str) -> list[str]:
        """Why one workload in one lane has no ratio at all."""
        return [*self.everywhere, *self.lanes[lane], *self.workloads[workload]]

    def all(self) -> list[str]:
        """All but ``withheld``, each once. Only lanes and workloads that both sides have are looked at."""
        parts = ((name, why) for group in (self.lanes, self.workloads) for name, found in group.items() for why in found)
        return [*self.everywhere, *(f"{name}: {why}" for name, why in parts)]


def mismatches(base: dict[str, Any], candidate: dict[str, Any]) -> Mismatches:
    """How two ``conditions`` differ. The one rule for what may be compared, within a run and across runs.

    The builds of one run share all but the interpreter.

    The pages of the installed libraries that a process maps count towards its
    RSS, and the filesystem decides how many a fault maps. So the store has to
    be known to be alike, in one run too: its builds can be installed in
    different places. A build reads its data into memory of its own, which no
    filesystem changes, so another dataset cache is only worth a remark.
    """
    one_run = base["run"] == candidate["run"]
    everywhere = []
    if base["measured"] and candidate["measured"]:  # Or there is no result, which is what the comparison then says.
        everywhere += [] if one_run else differences(base["environment"], candidate["environment"])
        if base["interpreter"] is not None and candidate["interpreter"] is not None:
            everywhere += differences(base["interpreter"], candidate["interpreter"])
    lanes, workloads = (
        {name: differences(known, candidate[group][name]) for name, known in base[group].items() if name in candidate[group]}
        for group in ("lanes", "workloads")
    )
    store = []
    if not one_run or base["storage_recorded"]:  # Or nothing was looked at, so nothing speaks against the one store of the run.
        store = [f"no peak RSS ratio: {why}" for why in differences(base["store"], candidate["store"])]
    remarks = {}
    if not store and not one_run:
        for workload in workloads:
            if workload in base["dataset_cache"]:
                cache = differences(base["dataset_cache"][workload], candidate["dataset_cache"].get(workload, {}))
                remarks[workload] = [f"the peak RSS ratio assumes that no build maps its input: {why}" for why in cache]
    return Mismatches(everywhere, lanes, workloads, {"peak_rss_bytes": store} if store else {}, remarks)


def is_same_build(base: dict[str, Any], candidate: dict[str, Any]) -> bool:
    """Whether two subjects are one wheel. Each has the digest of its own: no run is read without it."""
    if base["wheel_sha256"] != candidate["wheel_sha256"]:
        return False
    if wheel_contents(base) != wheel_contents(candidate):  # Within one run, reading it has checked this.
        raise IncompatibleRun(f"the runs disagree about what the wheel {base['wheel_sha256']} holds")
    return True


def block_ratios(base: list[dict[str, Any]], candidate: list[dict[str, Any]], metric: str) -> list[float]:
    """Pair by block ID, independent of process order or the order in the file."""
    def by_block(observations: list[dict[str, Any]]) -> dict[int, float | None]:
        return {
            o["block"]: median(values) if (values := [v for v in o["samples"][metric] if v is not None]) else None
            for o in observations
        }

    before, after = by_block(base), by_block(candidate)
    return [r for b in before if (r := ratio(after[b], before[b])) is not None]


def pinned_layout(run: Run, lane: str) -> dict[str, Any]:
    """The layout that is part of a lane's question. In the defaults lane each build's own is part of the answer.

    Reading a run holds every process to its own plan, so the plans are what two runs can differ in.
    """
    return {f"pinned {name}": value for name, value in run["plan"]["pin"].items()} if lane == EQUIVALENT else {}


def compare_sides(
    base: dict[str, Any], candidate: dict[str, Any], differing: list[str], contradictions: list[str]
) -> tuple[str, list[str]]:
    """The status of a comparison and why."""
    statuses = [base["status"], candidate["status"]]
    reasons = [
        f"{name}: {reason}"
        for name, s in (("base", base), ("candidate", candidate))
        for reason in s["reasons"]
    ]
    if differing:
        return "environment_mismatch", [*differing, *reasons]
    if contradictions:  # One of the two is wrong, whatever either says of itself.
        return INVALID_RECORD, [*contradictions, *reasons]
    for problem in SIDE_PROBLEMS[:-1]:
        if problem in statuses:
            return problem, reasons
    if base["contracts"] != candidate["contracts"]:
        contracts = [" and ".join(s["contracts"]) for s in (base, candidate)]
        return CHANGED_SEMANTICS, [f"the base answers {contracts[0]}, the candidate {contracts[1]}", *reasons]
    if "unverified" in statuses:
        return "unverified", reasons
    if base["adapters"] != candidate["adapters"]:
        adapters = [" and ".join(s["adapters"]) for s in (base, candidate)]
        return EQUIVALENT_ADAPTER, [f"the base ran {adapters[0]}, the candidate {adapters[1]}"]
    return COMPARABLE, []


def identity(subject: dict[str, Any]) -> dict[str, Any]:
    """The part of a subject that names its build. A wheel from elsewhere has no known commit or compiler."""
    names = ("label", "requested", "version", "commit", "wheel", "wheel_sha256", "extension_sha256")
    build = subject["build"]
    return {
        **{name: subject[name] for name in names},
        "rustc": build and build["rustc"].split("\n")[0],
        "release_profile": build and build["release_profile"],
    }


def compare(base_run: Run, base: str, candidate_run: Run, candidate: str) -> dict[str, Any]:
    """The diff of two subjects. It cites the digests of their run files."""
    subjects = base_run.subject(base), candidate_run.subject(candidate)
    same_build = is_same_build(*subjects)
    unlike = mismatches(conditions(base_run, base), conditions(candidate_run, candidate))
    interleaved = base_run.sha256 == candidate_run.sha256
    if interleaved and base == candidate:
        raise IncompatibleRun("a subject cannot be compared with itself; measure the build under two labels for A/A")
    datasets: dict[str, Any] = {}
    lanes: dict[str, Any] = {}
    for lane in LANES:
        rows = []
        planned = [p["workloads"] for p in (base_run["plan"], candidate_run["plan"]) if lane in p["lanes"]]
        if len(planned) < 2:
            continue
        for workload in (w for w in planned[0] if w in planned[1]):
            read = base_run["suite"]["workloads"][workload]["dataset"]
            sides = side(base_run, base, lane, workload), side(candidate_run, candidate, lane, workload)
            if not unlike.workloads[workload]:
                datasets[read] = provenance(base_run["suite"]["datasets"][read])
            differing = unlike.of(lane, workload)
            # Only answers to one question about the same data can contradict each other.
            contradictions = [] if differing else base_run.contradictions(base, lane, workload, candidate_run, candidate)
            status, reasons = compare_sides(*sides, differing, contradictions)
            row: dict[str, Any] = {"workload": workload, "status": status, "reasons": reasons, "ratios": None}
            if status in (COMPARABLE, EQUIVALENT_ADAPTER):
                blocks = []
                if interleaved:
                    measured = base_run.observations(base, lane, workload), candidate_run.observations(candidate, lane, workload)
                    paired = {m: block_ratios(*measured, m) for m in METRICS}
                    row["ratios"] = {m: median(values) if values else None for m, values in paired.items()}
                    blocks = paired["wall_s"]
                else:
                    medians = [{m: (s["metrics"][m] or {}).get("median") for m in METRICS} for s in sides]
                    row["ratios"] = {m: ratio(medians[1][m], medians[0][m]) for m in METRICS}
                row["ratios"] |= dict.fromkeys(unlike.withheld)
                withheld = [why for found in unlike.withheld.values() for why in found]
                row["reasons"] = [*reasons, *withheld, *unlike.remarks.get(workload, [])]
                row["block_wall_ratios"] = {"min": min(blocks), "max": max(blocks), "n": len(blocks)} if blocks else None
            rows.append({**row, "base": sides[0], "candidate": sides[1]})
        if rows:
            lanes[lane] = rows

    def describe(run: Run, subject: dict[str, Any]) -> dict[str, Any]:
        return {
            **identity(subject),
            "run_sha256": run.sha256,
            "suite": {k: run["suite"][k] for k in ("id", "version", "sha256")},
            "host": {k: run["host"][k] for k in ("cpu_model", "usable_cpus", "os", "kernel")},
            "plan": run["plan"],
            "omitted_lanes": [lane for lane in run["plan"]["lanes"] if lane not in lanes],
            "omitted_workloads": [w for w in run["plan"]["workloads"] if w not in compared],
        }

    compared = {row["workload"] for rows in lanes.values() for row in rows}
    return {
        "schema": DIFF_SCHEMA,
        "base": describe(base_run, subjects[0]),
        "candidate": describe(candidate_run, subjects[1]),
        "same_build": same_build,
        "interleaved": interleaved,
        "datasets": datasets,
        "lanes": lanes,
    }


# --- Markdown -----------------------------------------------------------------


def _seconds(value: float) -> str:
    return f"{value * 1000:.2f} ms" if value < 1 else f"{value:.3f} s"


def _side(s: dict[str, Any]) -> str:
    wall = (s.get("metrics") or {}).get("wall_s")
    if s["status"] != VALID or wall is None:
        return s["status"].replace("_", " ")
    return f"{_seconds(wall['median'])} ({_seconds(wall['p25'])} to {_seconds(wall['p75'])})"


def _ratio(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _build(name: str, s: dict[str, Any]) -> str:
    commit = f"commit `{s['commit']}`" if s["commit"] else "commit not recorded"
    asked = f"{s['requested']['kind']}:{s['requested']['value']}"
    plan, suite, host = s["plan"], s["suite"], s["host"]
    # A wheel given by path keeps its file's name, which may say nothing.
    package = s["wheel"].split("-")[0]
    text = (
        f"- {name} `{s['label']}` (`{asked}`): {package if package in PACKAGES else 'version'} {s['version']}, {commit}, "
        f"wheel `{s['wheel_sha256'][:16]}`, {s['rustc'] or 'compiler not recorded'}; run `{s['run_sha256'][:16]}`\n"
        f"  - {suite['id']} v{suite['version']} (`{suite['sha256'][:16]}`): "
        f"{plan['blocks']} block{'s' if plan['blocks'] != 1 else ''} of {plan['trials']} trials after {plan['warmups']} warm-ups\n"
        f"  - {host['cpu_model']}, {len(host['usable_cpus'] or [])} usable CPUs, {host['os']}"
    )
    for key in ("lanes", "workloads"):
        if omitted := s[f"omitted_{key}"]:
            text += f"\n  - Omitted {key}: {', '.join(omitted)}"
    return text


def _data(name: str, d: dict[str, Any]) -> str:
    text = f"- Data `{name}`: file `{d['sha256'][:16]}`"
    if c := d["catalog"]:
        sources = ", ".join(f"`{digest[:16]}`" for digest in d["sources"].values())
        text += (
            f", {c['dataset']} {c['snapshot']}, {c['profile']}/{c['variant']}; "
            f"catalog commit `{c['commit'][:12]}`, manifest `{c['manifest_digest'][:16]}`, which states the sources {sources}"
        )
    return text


LANE_TEXT = {
    EQUIVALENT: (
        "## Equivalent contracts",
        "Ratios require the same contract and pinned engine layout.",
    ),
    DEFAULTS: (
        "## Defaults",
        "Each build runs its own preferred adapter at its own default layout.",
    ),
}


def render(diff: dict[str, Any]) -> str:
    """The diff as Markdown."""
    lines = [
        f"# `{diff['base']['label']}` against `{diff['candidate']['label']}`",
        "",
        _build("Base", diff["base"]),
        _build("Candidate", diff["candidate"]),
        f"- Same build: {'yes, so every ratio below is noise' if diff['same_build'] else 'no'}",
        f"- Interleaved: {'yes' if diff['interleaved'] else 'no, two separate runs, so drift between them is in the ratios'}",
        *(_data(name, d) for name, d in diff["datasets"].items()),
    ]
    if not diff["lanes"]:
        return "\n".join([*lines, "", "No shared lane and workload. No ratios were computed.", ""])
    lines += [
        "",
        "Wall times show the median and 25th to 75th percentiles across trials.",
        "Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios."
        if diff["interleaved"] else "Ratios divide the candidate median by the base median across separate runs.",
        "Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.",
        "Only validated answers to the same question get ratios. No threshold is applied.",
    ]
    if not diff["interleaved"]:
        lines.append(
            "Peak RSS includes the library pages each process mapped. How many depends on the page cache too, "
            "which no run records, so confirm a peak RSS ratio in one interleaved run."
        )
    for lane, rows in diff["lanes"].items():
        title, text = LANE_TEXT[lane]
        lines += ["", title, "", text, ""]
        if lane == EQUIVALENT:
            for key in ("base", "candidate"):
                pin = diff[key]["plan"]["pin"]
                lines.append(f"- {key.title()} layout: {', '.join(f'{k} {v}' for k, v in pin.items())}")
            lines.append("")
        lines += [
            "| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        notes: dict[str, list[str]] = {}
        for row in rows:
            cells = [row["workload"], row["status"].replace("_", " "), _side(row["base"]), _side(row["candidate"])]
            cells.append(" / ".join(_ratio(row[key].get("other_cpu_cores_max")) for key in ("base", "candidate")))
            if row["ratios"]:
                blocks = row["block_wall_ratios"]
                cells += [
                    _ratio(row["ratios"]["wall_s"]),
                    f"{blocks['min']:.3f} to {blocks['max']:.3f}" if blocks else "n/a",
                    *(_ratio(row["ratios"][m]) for m in ("cpu_s", "first_output_s", "peak_rss_bytes")),
                ]
            else:
                cells += ["suppressed", "", "", "", ""]
            lines.append(f"| {' | '.join(cells)} |")
            for reason in row["reasons"]:
                notes.setdefault(" ".join(reason.split())[:300], []).append(row["workload"])
        if notes:
            lines.append("")
        for reason, workloads in notes.items():
            where = "every workload" if len(workloads) == len(rows) > 1 else ", ".join(f"`{w}`" for w in workloads)
            lines.append(f"- {where}: {reason}")
    return "\n".join(lines) + "\n"


# --- Export -------------------------------------------------------------------

# What a run does not hold, by the name a consumer would look for. The timed processes observe nothing.
MISSING = {
    "physical_planning_s": "DataFusion plans when the terminal runs, so this time is inside execute_s",
    "operator_metrics": "not part of a run: `cli.py diagnose` captures rows, time and spills per operator, where the build can say",
    "kernel": "not part of a run: `cli.py diagnose` captures which direct reader ran or declined, where the build can say",
    "bytes_read": "not part of a run: `cli.py diagnose` captures the scans' own counters, where the build can say",
}


def flatten(run: Run) -> dict[str, Any]:
    """One flat record per subject, lane and workload, for consumers outside this harness (#230).

    A metric is always present: a number, or ``None`` with its reason under ``missing``.
    ``contradicted_by`` names the subjects whose record of the same workload cannot be right
    if this one is; as in a diff, nothing is to be computed from such a pair.
    """
    records = []
    for label, subject in run["subjects"].items():
        for lane in run["plan"]["lanes"]:
            for workload in run["plan"]["workloads"]:
                s = side(run, label, lane, workload)
                dataset = run["suite"]["workloads"][workload]["dataset"]
                metrics: dict[str, Any] = dict.fromkeys(MISSING)
                missing = dict(MISSING)
                for name in (*METRICS, "setup_s"):
                    summary = (s.get("metrics") or {}).get(name)
                    metrics[name] = summary and summary["median"]
                    if summary is None:
                        missing[name] = (
                            f"the result is {s['status']}"
                            if "metrics" not in s
                            else "a scalar, or a result without rows, has no first batch"
                            if name == "first_output_s"
                            else "not supported on this platform"
                        )
                metrics["rows_per_s"] = s.get("rows_per_s")
                if metrics["rows_per_s"] is None:
                    missing["rows_per_s"] = f"the result is {s['status']}"
                records.append(
                    {
                        "suite": f"{run['suite']['id']}/{run['suite']['version']}",
                        "subject": label,
                        "commit": subject["commit"],
                        "wheel_sha256": subject["wheel_sha256"],
                        "lane": lane,
                        "workload": workload,
                        "dataset": dataset,
                        "dataset_provenance": provenance(run["suite"]["datasets"][dataset]),
                        "contract": " ".join(s["contracts"]) or None,
                        "adapter": " ".join(s["adapters"]) or None,
                        "status": s["status"],
                        "contradicted_by": run.contradicting(label, lane, workload),
                        "metrics": metrics,
                        "missing": missing,
                    }
                )
    return {"schema": FLAT_SCHEMA, "records": records, "run_sha256": run.sha256}
