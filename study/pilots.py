"""Planning measurements from released development studies only."""

import csv
import json
import math
import tarfile
from collections import Counter, defaultdict

import numpy as np

from evaluator import simulator as sim
from search import logs

from . import design

RESULTS = design.PROJECT / "experiments" / "results"
DISCOVERY = RESULTS / "discovery"


def _csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def spread(values):
    data = np.asarray(values, dtype=float)
    return {
        "n": len(values),
        "zero": int((data == 0).sum()),
        "mean_pp": float(data.mean()),
        "sd_pp": float(data.std(ddof=1)),
        "differences_pp": data.tolist(),
    }


def _control(start):
    values = defaultdict(dict)
    for row in _csv(RESULTS / f"peg-{start}-runs.csv"):
        values[row["seed"]][row["method"]] = float(row["research_rate"])
    return spread([100 * (r["clearance"] - r["phase"]) for r in values.values()])


def snapshots():
    """Exact validation tie probability on the released 104-layout census."""
    roles = defaultdict(dict)
    for r in _csv(RESULTS / "transfer" / "leaders.csv"):
        roles[int(r["seed"])][r["role"]] = r["program"]
    wins = defaultdict(set)
    scenes = defaultdict(set)
    for row in _csv(RESULTS / "transfer" / "episodes.csv"):
        key, scene = row["program"], int(row["scene"])
        if scene in scenes[key]:
            raise ValueError("Duplicate development case")
        scenes[key].add(scene)
        if int(row["success"]):
            wins[key].add(scene)
    layouts = next(iter(scenes.values()))
    if len(roles) != 24 or len(layouts) != 104 or any(s != layouts for s in scenes.values()):
        raise ValueError("Incomplete layout census")
    pairs, changed = [], {}
    for seed, row in sorted(roles.items()):
        prior, final = row["selected"], row["final"]
        if prior not in scenes or final not in scenes or wins[prior] - wins[final]:
            raise ValueError("Tie calculation requires all prior wins to be retained")
        gains = len(wins[final] - wins[prior])
        pairs.append(100 * gains / len(layouts))
        if prior != final:
            changed[str(seed)] = {
                "gains": gains,
                **{f"tie_{m}": math.comb(104 - gains, m) / math.comb(104, m) for m in (4, 20)},
            }
    return {"final_minus_five": spread(pairs), "changed": changed}


def development():
    jobs = _csv(DISCOVERY / "searches.csv")
    measures = {}
    for study, task in [
        ("peg-symmetry", sim.PEG),
        ("peg-mechanism", sim.PEG),
        ("object-discovery", sim.PROCEDURAL),
        ("object-discovery", sim.TOOLHANG),
    ]:
        rows = [r for r in jobs if (r["study"], r["task"]) == (study, task)]
        measures[f"{study}/{task}"] = {
            "searches": len(rows),
            "ever_redirect": sum(int(r["flags"]) > 0 for r in rows),
            **{k: sum(int(r[k]) for r in rows) for k in ("fresh", "eligible", "flags")},
        }
    branches = _csv(DISCOVERY / "paired" / "parents.csv")
    return {
        "opportunities": measures,
        "controlled_clearance_minus_phase": {s: _control(s) for s in ("short", "forward")},
        "sibling_grasp_minus_place": spread(
            [100 * float(r["difference"]) for r in branches if r["difference"]]
        ),
        **snapshots(),
    }


def _journal(archive):
    """Stream timings without extracting or importing candidate source."""
    with tarfile.open(archive, "r|xz") as tar:
        for info in tar:
            if info.name != "results.json" and not info.name.endswith("/checkpoint.json"):
                continue
            data = json.load(tar.extractfile(info))
            if data.pop("checksum") != logs.digest(data):
                raise ValueError("Invalid pilot journal")
            yield info.name, data


def throughput():
    # Separate provider latency from the amount of time needed to execute a slot.
    totals = defaultdict(Counter)
    for name in ("peg-mechanism", "object-discovery"):
        for path, data in _journal(DISCOVERY / f"{name}.tar.xz"):
            if path == "results.json":
                for job in data["jobs"]:
                    t, u = totals[job["task"]], job["usage"]
                    for key in (
                        "proposals",
                        "search_calls",
                        "search_s",
                        "scoring_episode_s",
                        "validation_calls",
                        "research_calls",
                        "input_tokens",
                        "output_tokens",
                    ):
                        t[key] += u[key]
            else:
                t = totals[path.split("/")[1]]
                t["generation_s"] += sum(r["generation_s"] for r in data["history"])
    pilot = json.loads((design.PROJECT / "benchmarks/pilot.json").read_text())
    out = {}
    for task in design.TASKS:
        t = totals[task]
        scored = t["validation_calls"] + t["research_calls"]
        base = pilot[task]["policies"]["random"]
        out[task] = {
            "proposals": t["proposals"],
            "executed": t["search_calls"],
            "scored": scored,
            "seconds_per_request": round(t["generation_s"] / t["proposals"], 4),
            "seconds_per_search_episode": round(
                (t["search_s"] - t["generation_s"]) / t["search_calls"], 4
            ),
            "seconds_per_score": round(t["scoring_episode_s"] / scored, 4),
            "pilot_random_s": round(base["run_s"] / base["summary"]["episodes"], 4),
            "input_per_request": round(t["input_tokens"] / t["proposals"], 1),
            "output_per_request": round(t["output_tokens"] / t["proposals"], 1),
        }
    return out


def scenarios(rates):
    results = {}
    for slots, points in [(10, (5, 10)), (50, (10, 20, 30, 40, 50))]:
        repeats = design.allocation(slots, points)
        groups = list(design._groups(repeats))
        plan = design.main_plan()
        cost = design.budget(groups, plan["panels"], slots, points)
        seconds = Counter()
        for task, n in repeats.items():
            r = rates[task]
            methods = len(design.METHODS)
            calls = n * (design.FOUNDERS + methods * (slots - design.FOUNDERS))
            seconds["search"] += n * methods * slots * 8 * r["seconds_per_search_episode"]
            seconds["scoring"] += (
                n
                * methods
                * (20 * len(points) + 100)
                * max(r["seconds_per_score"], r["pilot_random_s"])
            )
            seconds["model"] += calls * r["seconds_per_request"]
        results[str(slots)] = {
            "repetitions": repeats,
            "limits": cost,
            "planning_hours": {
                **{k: round(v / 3600, 2) for k, v in seconds.items()},
                "combined": round(seconds.total() / 3600, 2),
            },
        }
    return results
