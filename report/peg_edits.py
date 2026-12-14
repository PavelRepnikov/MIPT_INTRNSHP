"""Replay all placement-eligible peg edit decisions after collection, with no policy calls."""

import argparse
import json
import math
import tempfile
from collections import Counter
from contextlib import ExitStack, closing
from pathlib import Path
from statistics import median

from collection import amendment
from evaluator import recording
from evaluator import simulator as sim
from search import evaluation, logs
from search.repair import rules
from study import design, register, workflow

from . import diagnostics, grips


def cases(root, data):
    """Use only the original search journal. Keep repeated parents and rejected edits."""
    for job in design.jobs(data["manifest"]["identity"]["plan"]):
        if job.task != sim.PEG or job.condition == "fresh":
            continue
        base = root / "search" / job.key
        run = data["search"][job.key]
        rows = [logs.read(logs.folder(base, i) / "decision.json") for i in range(1, job.slots + 1)]
        for d in diagnostics._decisions(job, rows, run["decisions"], []):
            if not d["eligible"]:
                continue
            parent = rows[d["anchor"] - 1]
            child = rows[d["last_slot"] - 1]
            request = logs.read(logs.folder(base, d["slot"]) / "request.json")
            feedback = grips._feedback(request["body"])
            if (
                parent["policy"] != d["parent_policy"]
                or [t["feedback"] for t in parent["trials"]] != feedback
                or rules.review(parent["trials"]) != request["edit"]["evidence"]
                or [t["seed"] for t in parent["trials"]] != list(job.scenes)
                or child["status"] != d["last_status"]
            ):
                raise ValueError("Placement edit disagrees with the original parent")
            yield d, parent, child, feedback


def offered(trial):
    diag = trial["diagnosis"]
    check = diag.get("clearance", {})
    vote = (
        trial["outcome"] != "success"
        and diag["first"] == "place"
        and diag.get("stable")
        and check.get("result") == "redirect"
    )
    if not vote:
        return None
    good = [item["offset_mm"][0] for item in check["alternatives"] if item.get("reachable")]
    if len(good) != 1 or not math.isfinite(good[0]):
        raise ValueError("Vote did not identify one reachable offset")
    return good[0]


def stream_key(record):
    episode = record["episode"]
    keys = (
        "seed",
        "task",
        "limit",
        "layout_hash",
        "reset_sensor_hash",
        "actions",
        "state_hashes",
        "milestones",
        "outcome",
        "terminated",
        "truncated",
    )
    return logs.digest([record["simulator"], {k: episode[k] for k in keys}])


def readout(env, path, source, ep):
    saved, meta = recording.read(path, expected_policy=source)
    env.lift_step = ep["milestones"].get("lifted")
    recording.replay(env, saved, meta)
    pos = env.lift("", 0, ep)
    track = env.measurement("", 0, ep)
    return {
        "position": pos["position"],
        "lift_step": pos["lift_step"],
        "gap_mm": track["nearest_mm"],
        "closest_step": track["closest_step"],
        "camera": bool(track["camera_contact"]),
        "finger": bool(track["finger_contact"]),
    }


def describe(ep, measured):
    x, prefix = grips._lift(ep, measured)
    n = len(ep["actions"])
    gap = measured["gap_mm"]
    step = measured["closest_step"]
    if (
        (n == 0 and (step is not None or gap is not None))
        or (
            n
            and (gap is None or gap < 0 or not math.isfinite(gap) or not step or not 1 <= step <= n)
        )
        or (ep["outcome"] == "success" and gap != 0)
        or any(type(measured[k]) is not bool for k in ("camera", "finger"))
    ):
        raise ValueError("Invalid replay measurement")
    return {
        "outcome": ep["outcome"],
        "steps": n,
        "fraction": x,
        "lift_prefix": prefix,
        **{k: measured[k] for k in ("lift_step", "gap_mm", "closest_step", "camera", "finger")},
    }


def compare(a, b):
    lifted = b and a["fraction"] is not None and b["fraction"] is not None
    complete = b and all(x["outcome"] not in evaluation.ERRORS for x in (a, b))
    return {
        "shift": b["fraction"] - a["fraction"] if lifted else None,
        "same_lift": a["lift_prefix"] == b["lift_prefix"] if lifted else None,
        "gap_delta_mm": round(b["gap_mm"] - a["gap_mm"], 2) if complete else None,
        "camera_added": b["camera"] and not a["camera"] if complete else None,
        "camera_removed": a["camera"] and not b["camera"] if complete else None,
    }


def tally(rows):
    shifts = [r["shift"] for r in rows if r["shift"] is not None]
    gaps = [r["gap_delta_mm"] for r in rows if r["gap_delta_mm"] is not None]
    delta = median(shifts) if shifts else None
    return {
        "layouts": len(rows),
        "votes": sum(r["offered_mm"] is not None for r in rows),
        "parent_lifts": sum(r["parent_lift_step"] is not None for r in rows),
        "child_lifts": sum(r["child_lift_step"] is not None for r in rows),
        "matched_lifts": len(shifts),
        "same_lift": sum(r["same_lift"] is True for r in rows),
        "median_shift": delta,
        "direction": grips.region(delta),
        "complete": len(gaps),
        "closer": sum(d < 0 for d in gaps),
        "farther": sum(d > 0 for d in gaps),
        "added_camera": sum(r["camera_added"] is True for r in rows),
        "removed_camera": sum(r["camera_removed"] is True for r in rows),
    }


def summary(items):
    return {
        "edits": len(items),
        "distinct_parents": len({r["parent_policy"] for r in items}),
        "evaluated": sum(r["evaluated"] for r in items),
        "direction": dict(Counter(r["direction"] or "unmeasured" for r in items)),
        **{
            k: sum(r[k] or 0 for r in items)
            for k in (
                "layouts",
                "votes",
                "parent_lifts",
                "child_lifts",
                "matched_lifts",
                "same_lift",
                "complete",
                "closer",
                "farther",
                "added_camera",
                "removed_camera",
                "recovered",
                "lost",
            )
        },
    }


def export(root, data, out, *, saved=None):
    """Supply saved positions for an offline audit. Otherwise replay each unique stream."""
    plan = data["manifest"]["identity"]["plan"]
    ledger = []
    changes = []
    streams = {}
    with ExitStack() as stack:
        env = None

        def observe(job, candidate, layout):
            nonlocal env
            path = logs.folder(root / "search" / job, candidate["slot"]) / f"{layout}.json"
            record = logs.read(path)
            ep = record["episode"]
            if (
                ep["seed"] != layout
                or record["policy"] != candidate["policy"]
                or ep["task"] != sim.PEG
            ):
                raise ValueError("Unexpected trajectory or source")
            key = stream_key(record)
            if key not in streams:
                if saved is not None:
                    streams[key] = saved["streams"][key]
                else:
                    if env is None:
                        raw = stack.enter_context(closing(sim.make_env(sim.PEG, False)))
                        env = grips.LiftReplay(raw, root / "search" / sim.PEG, replay=True)
                    streams[key] = readout(env, path, candidate["policy"], ep)
            return {"stream": key, **describe(ep, streams[key])}

        for d, parent, child, feedback in cases(root, data):
            job = d["job"]
            info = {
                k: d[k]
                for k in ("job", "slot", "anchor", "last_slot", "flag", "allowed", "redirected")
            }
            observed = child["status"] in ("failed", "evaluated")
            group = []
            for trial, target in zip(parent["trials"], feedback, strict=True):
                scene = trial["seed"]
                a = observe(job, parent, scene)
                b = observe(job, child, scene) if observed else {}
                group.append(
                    {
                        **info,
                        "scene": scene,
                        "offered_mm": offered(target),
                        **{"parent_" + k: v for k, v in a.items()},
                        **{"child_" + k: b.get(k) for k in a},
                        **compare(a, b),
                    }
                )
            result = tally(group)
            if result["votes"] != d["votes"]:
                raise ValueError("Vote count differs from the original decision")
            ledger.extend(group)
            changes.append(
                {
                    **info,
                    "method": job.rsplit("/", 1)[-1],
                    **{
                        k: d[k]
                        for k in (
                            "parent_policy",
                            "first_status",
                            "last_status",
                            "repairs",
                            "evaluated",
                            "recovered",
                            "lost",
                            "retained",
                        )
                    },
                    **result,
                }
            )
            if saved is None:
                print(f"{job} slot {d['slot']} at {len(streams)} unique trajectories", flush=True)

    record = {"plan": logs.digest(plan), "streams": streams}
    if saved is not None and saved != record:
        raise ValueError("Replayed positions mismatch the eligible population")
    totals = {
        "unique_streams": len(streams),
        "offers_mm": dict(Counter(r["offered_mm"] for r in ledger if r["offered_mm"] is not None)),
        "conditions": {
            method: {
                name: summary([r for r in changes if r["method"] == method and keep(r)])
                for name, keep in (
                    ("all_eligible", lambda r: True),
                    ("flagged", lambda r: r["flag"]),
                    ("redirected", lambda r: r["redirected"]),
                )
            }
            for method in design.METHODS
            if method != "fresh"
        },
    }
    out.mkdir(parents=True)
    logs.write(out / "positions.json", record)
    with (out / "summary.json").open("x") as f:
        json.dump(totals, f, indent=2, allow_nan=False)
        f.write("\n")
    for name, rows in (("edits", changes), ("layouts", ledger)):
        if rows:
            diagnostics._csv(out / f"{name}.csv", rows)
    return len(changes), len(streams)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--verify", action="store_true", help="Check all tables without simulation")
    args = parser.parse_args()
    with amendment.applied():
        data = workflow.run("search", rehearsal_root=args.rehearsal, audit=True)
    root = args.rehearsal or register.ROOT
    dest = args.directory
    with tempfile.TemporaryDirectory() as work:
        result = Path(work) / "copy" if args.verify else dest
        saved = logs.read(dest / "positions.json") if args.verify else None
        edits, streams = export(root, data, result, saved=saved)
        if args.verify and {p.name: p.read_bytes() for p in dest.iterdir()} != {
            p.name: p.read_bytes() for p in result.iterdir()
        }:
            raise ValueError("Physical audit files differ from original records")
        print(f"Eligible peg decisions {edits}, distinct trajectories {streams}")


if __name__ == "__main__":
    main()
