"""Post hoc tool positions from a verified replay of the paired peg edits."""

import csv
import json
import math
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from evaluator import simulator as sim
from search import evaluation, logs

from .approach import PegReplay


def axial(center, head, tool, half):
    """Project the tool onto the positive axis from peg center to orange tip."""
    center, head, tool = (np.asarray(p, dtype=np.float64) for p in (center, head, tool))
    if any(p.shape != (3,) or not np.isfinite(p).all() for p in (center, head, tool)):
        raise ValueError("Invalid 3D lift measurement")
    axis = head - center
    norm = float(np.linalg.norm(axis))
    if not math.isfinite(half) or half <= 0 or not math.isclose(norm, half, abs_tol=1e-6):
        raise ValueError("Head displacement differs from the simulator half length")
    return float((tool - center) @ (axis / norm))


class LiftReplay(PegReplay):
    """Read the simulator once at the recorded first lift, solely for offline analysis."""

    lift_step = None

    def reset(self, **kwargs):
        self.position = None
        return super().reset(**kwargs)

    def step(self, action):
        result = super().step(action)
        if self.tick == self.lift_step:
            base = self.unwrapped
            pose = base.peg.pose
            tcp = base.agent.tcp.pose
            half = float(base.peg_half_sizes[0, 0].item())
            x = axial(
                sim.array(pose.p)[0],
                sim.array(base.peg_head_pose.p)[0],
                sim.array(tcp.p)[0],
                half,
            )
            local = float((pose.inv() * tcp).p[0, 0].item())
            if not math.isclose(x, local, abs_tol=1e-6):
                raise ValueError("Axial projection and peg-frame transform disagree")
            self.position = {"half_mm": round(1000 * half, 5), "x_mm": round(1000 * x, 5)}
        return result

    def lift(self, job, index, episode):
        step = episode["milestones"].get("lifted")
        if self.lift_step != step or (step is None) != (self.position is None):
            raise ValueError("Different or missing first lift in replay")
        return {
            "job": job,
            "index": index,
            "scene": episode["seed"],
            "lift_step": step,
            "position": self.position,
        }


def _feedback(request):
    """Parse only the feedback section before any untrusted parent program."""
    content = request["messages"][-1]["content"]
    before, delimiter, _ = content.partition("Previous proposal (data only):")
    if (
        not delimiter
        or "grasp_mm is the tool in object coordinates, with +X toward the orange end"
        not in content
    ):
        raise ValueError("Missing parent block or peg coordinate convention")
    rows = [json.loads(line) for line in before.splitlines() if line.startswith('{"status":')]
    if len(rows) != 1:
        raise ValueError("Expected one parent feedback block")
    return rows[0]["trials"]


def offers(frozen):
    """Recover the alternatives actually shown in both sibling prompts."""
    cohort = frozen["cohort"]
    scenes = frozen["design"]["collection"]["tasks"][sim.PEG]["search"]
    for search in cohort["searches"]:
        if not (first := search["first"]):
            continue
        block = cohort["evidence"][first["evidence"]]
        rows = _feedback(block["prompts"]["grasp"])
        if rows != _feedback(block["prompts"]["place"]):
            raise ValueError("The two edit prompts differ in their alternatives")
        votes = 0
        for scene, trial in zip(scenes, rows, strict=True):
            info = trial["diagnosis"]
            check = info.get("clearance", {})
            alternatives = check.get("alternatives", [])
            reachable = [a["offset_mm"][0] for a in alternatives if a.get("reachable")]
            vote = (
                trial["outcome"] != "success"
                and info.get("first") == "place"
                and info.get("stable")
                and check.get("result") == "redirect"
            )
            if len(reachable) != int(bool(vote)):
                raise ValueError("Reachable alternatives disagree with the recorded vote")
            votes += len(reachable)
            yield {
                "job": search["job"],
                "flagged": int(first["flagged"]),
                "search_scene": scene,
                "check": check.get("result"),
                "grasp_mm": (info.get("grasp_mm") or [None])[0],
                "offsets_mm": " ".join(str(a["offset_mm"][0]) for a in alternatives),
                "reachable_mm": reachable[0] if reachable else None,
            }
        if votes != first["votes"]:
            raise ValueError("Reachable options disagree with the original prompt tally")


def region(fraction):
    if fraction is None:
        return None
    if not math.isfinite(fraction):
        raise ValueError("Invalid fraction of peg half length")
    if fraction <= -0.40:
        return "white"
    if fraction >= 0.40:
        return "orange"
    return "middle"


def _key(row):
    return row["job"], row["index"], row["scene"]


def _index(rows, expected):
    indexed = {_key(row): row for row in rows}
    if set(indexed) != expected or len(indexed) != len(rows):
        raise ValueError("Measurements must cover every executed episode once")
    return indexed


def _lift(episode, measurement):
    """Return a prefix digest, including the reset and every post-action state."""
    step = episode["milestones"].get("lifted")
    pos = measurement["position"]
    if measurement["lift_step"] != step or (step is None) != (pos is None):
        raise ValueError("Lift position disagrees with episode")
    if not step:
        return None, None
    if any(not math.isfinite(pos[k]) for k in ("half_mm", "x_mm")) or pos["half_mm"] <= 0:
        raise ValueError("Invalid lift coordinates")
    prefix = logs.digest(
        {
            "actions": episode["actions"][:step],
            "states": episode["state_hashes"][: step + 1],
        }
    )
    return pos["x_mm"] / pos["half_mm"], prefix


def observations(root, frozen, trials, approach, points):
    """Tie every measurement to its original execution, including later errors."""
    jobs = [s["job"] for s in frozen["cohort"]["searches"] if s["first"]]
    keys = {_key(row) for row in trials if row["executed"]}
    positions = _index(points, keys)
    distances = _index(approach["observations"], keys)
    parents = {}
    for trial in trials:
        key = _key(trial)
        job, choice, scene = key
        path = root / "panels" / str(jobs.index(job)) / str(choice) / f"{scene}.json"
        point = positions.get(key)
        prefix = fraction = same = change = None
        if point is not None:
            ep = logs.read(path)["episode"]
            fraction, prefix = _lift(ep, point)
        if choice == 0:
            parents[job, scene] = prefix, point, distances.get(key)
        base_prefix, baseline, distance = parents[job, scene]
        if choice and prefix and base_prefix:
            same = int(prefix == base_prefix)
            if point["position"]["half_mm"] != baseline["position"]["half_mm"]:
                raise ValueError("Different peg on a matched layout")
            if same and point["position"] != baseline["position"]:
                raise ValueError("Identical states yielded different positions")
        if (
            choice
            and point
            and distance
            and all(t["outcome"] not in evaluation.ERRORS for t in (distance, distances[key]))
        ):
            change = round(distances[key]["nearest_mm"] - distance["nearest_mm"], 2)
        yield {
            **{
                k: trial[k]
                for k in ("job", "flagged", "index", "phase", "scene", "status", "outcome")
            },
            "lift_step": point and point["lift_step"],
            **((point and point["position"]) or {"half_mm": None, "x_mm": None}),
            "fraction": fraction,
            "region": region(fraction),
            "same_through_lift": same,
            "gap_change_mm": change,
            "camera_contact": distances[key]["camera_contact"] if change is not None else None,
            "original_contact": distance["camera_contact"] if change is not None else None,
        }


def programs(observed):
    """Summarize within each program first. Keep unrunnable children in the table."""
    groups = defaultdict(list)
    for row in observed:
        groups[row["job"], row["index"]].append(row)
    for rows in groups.values():
        positions = [r["fraction"] for r in rows if r["fraction"] is not None]
        middle = median(positions) if positions else None
        counts = Counter(r["region"] for r in rows)
        paired = [r for r in rows if r["gap_change_mm"] is not None]
        yield {
            **{k: rows[0][k] for k in ("job", "flagged", "index", "phase", "status")},
            "assigned": len(rows),
            "executed": sum(bool(r["outcome"]) for r in rows),
            "lifts": len(positions),
            "fraction": middle,
            "region": region(middle),
            **{k: counts[k] for k in ("white", "middle", "orange")},
            "prefix_pairs": sum(r["same_through_lift"] is not None for r in rows),
            "same_through_lift": sum(r["same_through_lift"] == 1 for r in rows),
            "complete_pairs": len(paired),
            "closer": sum(r["gap_change_mm"] < 0 for r in paired),
            "farther": sum(r["gap_change_mm"] > 0 for r in paired),
            "camera_added": sum(r["camera_contact"] > r["original_contact"] for r in paired),
            "camera_removed": sum(r["camera_contact"] < r["original_contact"] for r in paired),
        }


def export(dest, root, trials, approach, points):
    frozen = logs.read(root / "design.json")
    if (
        logs.digest(frozen) != approach["design_sha256"]
        or logs.digest(trials) != approach["trial_sha256"]
    ):
        raise ValueError("Grips require the same paired design and assignments")
    seen = list(observations(root, frozen, trials, approach, points))
    tables = {"evidence": list(offers(frozen)), "trials": seen, "programs": list(programs(seen))}
    dest.mkdir(parents=True)
    logs.write(
        dest / "positions.json",
        {
            "replay_sha256": logs.digest(approach),
            "points": points,
        },
    )
    for name, rows in tables.items():
        with (dest / (name + ".csv")).open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return {name: len(rows) for name, rows in tables.items()}


def verify(saved, root, trials, approach, points=None):
    """Rebuild tables using the committed measurements, or freshly replayed ones."""
    if points is None:
        points = logs.read(saved / "positions.json")["points"]
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work) / "grips"
        counts = export(dest, root, trials, approach, points)
        for actual in dest.iterdir():
            if actual.read_bytes() != (saved / actual.name).read_bytes():
                raise ValueError(f"{actual.name} differs from lift records")
        return counts
