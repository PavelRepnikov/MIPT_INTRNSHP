"""Prespecified paired estimates from a complete, verified collection."""

from collections import Counter

import numpy as np

from benchmarks import splits
from evaluator import simulator as sim

from . import design, estimates

CONTRASTS = (
    ("clearance", "phase"),
    ("phase", "fresh"),
    ("clearance", "unrestricted"),
    ("clearance", "random"),
    ("clearance", "fresh"),
)


def area(rates, checkpoints):
    """Trapezoids through zero and the running validation maximum, along the last axis."""
    y = np.maximum.accumulate(rates, axis=-1)
    if y.shape[-1] != len(checkpoints):
        raise ValueError("Incomplete checkpoint series")
    x = np.asarray([0, *checkpoints], float)
    previous = np.concatenate([np.zeros_like(y[..., :1]), y[..., :-1]], axis=-1)
    return ((previous + y) * np.diff(x)).sum(axis=-1) / (2 * x[-1])


def _strata(task, scenes):
    if task != sim.PROCEDURAL:
        return None
    from evaluator.kits import KIT_COUNT, catalog

    boards = catalog()
    return [boards[splits.kit_for_seed(s, KIT_COUNT)]["obj_to_place"] for s in scenes]


def _outcomes(panel, scenes):
    if [t["scene"] for t in panel["trials"]] != scenes:
        raise ValueError("Wrong scoring layouts")
    values = [int(t["outcome"] == "success") for t in panel["trials"]]
    if sum(values) != panel["wins"]:
        raise ValueError("Different native score")
    return values


def _scores(data, jobs, panels, checkpoints):
    """R × layouts for tests and R × checkpoints × layouts for validation."""
    raw, validation = [], []
    for job in jobs:
        final = data["test"][job.key]
        prior = data["validation"][job.key]
        if any(final[k] != v for k, v in prior["selected"].items()):
            raise ValueError("Only frozen selections are eligible")
        if [p["checkpoint"] for p in prior["curve"]] != checkpoints:
            raise ValueError("Unexpected validation checkpoints")
        raw.append(_outcomes(final, panels["test"]))
        validation.append([_outcomes(p, panels["validation"]) for p in prior["curve"]])
    return np.asarray(raw, float), np.asarray(validation, float)


def _method(data, jobs, panels, points, blocks, layouts):
    test, val = _scores(data, jobs, panels, points)
    n = len(jobs)
    # The same layout counts and matched repetitions are used by every method.
    # A test layout draw always scores the already selected code.
    test_draws = layouts["test"] @ test.T / test.shape[-1]
    val_draws = np.einsum("bl,rcl->brc", layouts["validation"], val, optimize=True) / val.shape[-1]
    return {
        "test": (test.mean(axis=1), (test_draws * blocks).sum(axis=1) / n),
        "auc": (area(val.mean(axis=2), points), (area(val_draws, points) * blocks).sum(axis=1) / n),
    }


def _task(data, task, blocks, rng):
    plan = data["manifest"]["identity"]["plan"]
    panels = plan["panels"][task]
    draws = len(blocks)
    layouts = {
        stage: estimates.resample(rng, len(panels[stage]), draws, _strata(task, panels[stage]))
        for stage in ("validation", "test")
    }
    method = {}
    for name in design.METHODS:
        jobs = sorted(
            [j for j in design.jobs(plan) if j.task == task and j.condition == name],
            key=lambda j: j.repetition,
        )
        if [j.repetition for j in jobs] != list(range(1, blocks.shape[1] + 1)):
            raise ValueError("Missing or repeated matched search")
        method[name] = _method(data, jobs, panels, plan["checkpoints"], blocks, layouts)
    return method


def _contrasts(scores, blocks):
    rows = {}
    for left, right in CONTRASTS:
        name = f"{left}_minus_{right}"
        rows[name] = {}
        for metric in ("test", "auc"):
            values, crossed = [
                100 * np.mean([s[left][metric][i] - s[right][metric][i] for s in scores], axis=0)
                for i in (0, 1)
            ]
            rows[name][metric] = estimates.estimate(values, blocks, crossed=crossed)
    return rows


def contrasts(data, *, draws=design.BOOTSTRAP):
    plan = data["manifest"]["identity"]["plan"]
    n = Counter(g["task"] for g in plan["groups"])
    if n[sim.PEG] != n[sim.PROCEDURAL] or min(n[t] for t in design.TASKS) < 1:
        raise ValueError("Unbalanced primary tasks or missing replication")
    rng = np.random.default_rng(design.BOOT_SEED)
    common = estimates.resample(rng, n[sim.PEG], draws)
    other = estimates.resample(rng, n[sim.TOOLHANG], draws)
    primary = [_task(data, t, common, rng) for t in design.PRIMARY]
    return {
        "ManiSkill": _contrasts(primary, common),
        **{
            task: _contrasts([scores], common)
            for task, scores in zip(design.PRIMARY, primary, strict=True)
        },
        sim.TOOLHANG: _contrasts([_task(data, sim.TOOLHANG, other, rng)], other),
    }


def progress(trials):
    """Aggregate private test milestones after selection, never in the proposal process."""
    outcomes = Counter(t["outcome"] for t in trials)
    events = Counter(event for t in trials for event in t["events"])
    joint = sum(t["outcome"] == "success" and "assembled" in t["events"] for t in trials)
    return {
        "assigned": len(trials),
        "outcomes": dict(outcomes),
        "events": dict(events),
        "completion_given_assembly": {
            "numerator": joint,
            "denominator": events["assembled"],
            "rate": joint / events["assembled"] if events["assembled"] else None,
        },
    }


def costs(data):
    """Attribute shared tokens to each arm and count each live reservation only once."""
    totals = Counter(
        episodes=0,
        actions=0,
        native=0,
        state_hashes=0,
        lost_attempts=0,
        live_slots=0,
        shared_slots=0,
        fixture_slots=0,
        oversize_slots=0,
        live_input=0,
        live_output=0,
        live_request_bytes=0,
        live_seconds=0,
        attributed_input=0,
        attributed_output=0,
        unknown_attributed=0,
        unknown_live=0,
    )
    models = Counter()
    statuses = Counter()
    budget = data["manifest"]["identity"]["plan"]["budget"]
    for search in data["search"].values():
        rows = search["proposals"]
        totals["proposal_slots"] += len(rows)
        totals["search"] += search["usage"]["charged_scenes"]
        totals["geometry_s"] += search["usage"]["geometry_s"]
        totals["ik_calls"] += search["usage"]["ik_calls"]
        for row in rows:
            origin = row["origin"]
            statuses[row["status"]] += 1
            totals[f"{origin}_slots"] += 1
            if origin == "live":
                totals["live_request_bytes"] += row["request_bytes"]
            if row["usage"] is None:
                totals["unknown_attributed"] += 1
                totals["unknown_live"] += int(origin == "live")
                continue
            for key, amount in row["usage"].items():
                totals[f"attributed_{key}"] += amount
                if origin == "live":
                    totals[f"live_{key}"] += amount
            if origin == "live":
                totals["live_seconds"] += row["generation_s"]
                models[row["model"]] += 1
    totals["validation"] = sum(
        len(p["trials"]) for s in data["validation"].values() for p in s["curve"]
    )
    totals["test"] = sum(len(p["trials"]) for p in data["test"].values())
    for stage in data["stages"].values():
        totals.update(stage["counts"])
        totals["active_s"] += stage["timing"]["active_s"]
        totals["partial_time"] += int(stage["timing"]["partial"])
    totals["assigned"] = totals["search"] + totals["validation"] + totals["test"]
    totals["attempted"] = totals["episodes"] + totals["lost_attempts"]
    totals["unattempted"] = totals["assigned"] - totals["attempted"]
    if (
        any(totals[k] != budget[k] for k in ("proposal_slots", "search", "validation", "test"))
        or totals["live_slots"] > budget["live_call_cap"]
        or totals["live_request_bytes"] > budget["request_byte_cap"]
        or totals["live_output"] > budget["completion_token_cap"]
        or totals["attributed_output"] > budget["attributed_token_cap"]
        or totals["attempted"] > budget["episodes"]
        or totals["actions"] > budget["actions"]
    ):
        raise ValueError("Collection disagrees with the frozen budget")
    return {
        **totals,
        "live_requests": totals["live_slots"],
        "models": dict(models),
        "statuses": dict(statuses),
    }
