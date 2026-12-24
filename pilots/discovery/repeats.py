"""Repeat paired searches from empty histories on one fixed set of layout panels."""

from pathlib import Path
from statistics import mean, stdev

from experiments import records
from search import logs

from . import design as d


def label(index):
    return f"repeat-{index:02d}"


def plan(single, count):
    """The request ceiling covers the entire group, including incomplete generations."""
    d.check(type(count) is int and count >= 1, "positive repeat count")
    if count == 1:
        return single
    cap = single["request_cap"] * count
    d.check(cap <= d.REQUESTS, f"at most {d.REQUESTS} requests across all repeats")
    return {
        **single,
        "repeats": count,
        "same_panels": True,
        "request_cap": cap,
        "requests_per_repeat": single["request_cap"],
        "max_rollouts": {key: n * count for key, n in single["max_rollouts"].items()},
        "max_diagnostic_replays": single["max_diagnostic_replays"] * count,
        "inputs": {**single["inputs"], "repeats.py": records.file_hash(Path(__file__))},
    }


def part(manifest, index):
    count = manifest["repeats"]
    d.check(1 <= index <= count, "repeat number")
    return {
        **{k: v for k, v in manifest.items() if k not in ("repeats", "requests_per_repeat")},
        "repeat": index,
        "study": logs.digest(manifest),
        "request_cap": manifest["requests_per_repeat"],
        "max_rollouts": {key: n // count for key, n in manifest["max_rollouts"].items()},
        "max_diagnostic_replays": manifest["max_diagnostic_replays"] // count,
    }


def differences(pairs):
    """Each point is a complete pair of searches evaluated on the same starts."""
    values = [100 * (r["gains"] - r["losses"]) / r["n"] for r in pairs]
    return {
        "difference_pp": [round(x, 6) for x in values],
        "mean_pp": round(mean(values), 6),
        "sd_pp": round(stdev(values), 6),
        "positive": sum(v > 0 for v in values),
        "negative": sum(v < 0 for v in values),
        "tied": values.count(0),
    }


def combine(spec, manifest, results):
    """Keep repetition-level outcomes. Never pick a repeat on its held-out score."""
    n = manifest["repeats"]
    d.check(len(results) == n and n >= 2, "all repetitions")
    totals = {}
    for branch in ("prefix", *spec.arms):
        terms = [r["usage"][branch] for r in results]
        totals[branch] = {k: sum(t[k] for t in terms) for k in terms[0]}
    d.check(sum(v["reserved"] for v in totals.values()) == manifest["request_cap"], "total slots")
    paired = {}
    if len(spec.arms) == 2:
        for task in spec.tasks:
            pairs = [r["paired"][task] for r in results]
            d.check(all(p["n"] == spec.test for p in pairs), "same test panel size")
            paired[task] = differences(pairs)
        paired["mean"] = differences(
            [
                {
                    k: sum(r["paired"][task][k] for task in spec.tasks)
                    for k in ("gains", "losses", "n")
                }
                for r in results
            ]
        )
    return {
        "manifest": logs.digest(manifest),
        "requests": manifest["request_cap"],
        "usage": totals,
        "same_panels": True,
        "test_layouts_per_task": spec.test,
        "arms": list(spec.arms),
        **({"archive": manifest["archive"]} if "archive" in manifest else {}),
        "paired": paired,
        "repeats": [
            {
                "repeat": i,
                "digest": logs.digest(r),
                **{k: r[k] for k in ("selected", "test_scores", "paired")},
            }
            for i, r in enumerate(results, 1)
        ],
    }


def same_layouts(folders, tasks, stages):
    """A missing policy need not have a reset. Every observed layout must agree."""
    seen = {}
    for folder in folders:
        for stage in stages:
            for task in tasks:
                seal = logs.read(folder / stage / task / "seal.json")
                for seed, value in seal["summary"]["layouts"].items():
                    key = f"{stage}/{task}/{seed}"
                    d.check(seen.setdefault(key, value) == value, "physical layout across repeats")
    return logs.digest(seen)


def record(path, value, live):
    if live and not path.exists():
        logs.write(path, value)
    d.check(logs.read(path) == value, "same repeated study record " + path.name)


def execute(root, spec, manifest, workers, conduct, *, through="test"):
    """Require every generation history before validating and every choice before testing."""
    group = {}
    count = manifest["repeats"]
    phases = {"fork": ("prefix", "fork"), "validation": ("validation",), "test": ("test",)}
    d.check(through in phases, "known repeat endpoint")
    for earlier, later in (("fork", "validation"), ("validation", "test")):
        if not (root / f"{earlier}.json").exists():
            d.check(
                not (root / f"{later}.json").exists() and not any(root.glob(f"repeat-*/{later}/*")),
                "earlier repeats sealed before " + later,
            )
    d.check(not (root / "summary.json").exists() or (root / "test.json").exists(), "sealed tests")
    for i in range(1, count + 1):
        folder = root / label(i)
        d.check(not folder.is_symlink(), "independent repeat directories")
        path = folder / "manifest.json"
        if workers and not path.exists():
            folder.mkdir(exist_ok=True)
            d.check(
                {p.name for p in folder.iterdir()} <= {"manifest.tmp"}, "empty repeat directory"
            )
        group[folder] = part(manifest, i)
        record(path, group[folder], workers)
    previous = logs.digest(manifest)
    results = []
    for phase, stages in phases.items():
        path = root / (phase + ".json")
        active = workers if not path.exists() else 0
        seals = []
        for folder, description in group.items():
            value = conduct(folder, spec, description, active, through=phase)
            if active:
                d.check(
                    value == conduct(folder, spec, description, 0, through=phase), "offline checks"
                )
            if phase == "test":
                results.append(value)
                record(folder / "summary.json", value, active)
                seals.append(logs.digest(value))
            else:
                seals.append(value)
        receipt = {
            "phase": phase,
            "previous": previous,
            "decisions": seals,
            "layouts": same_layouts(group, spec.tasks, stages),
        }
        record(path, receipt, active)
        previous = logs.digest(receipt)
        if phase == through != "test":
            return receipt
    report = {**combine(spec, manifest, results), "final": previous}
    record(root / "summary.json", report, workers)
    return report
