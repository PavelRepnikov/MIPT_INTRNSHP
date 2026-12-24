"""Post hoc descriptions of shared starts, repeated motions and the first disputed insertion."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict

from . import check, details
from .planning import LABELS
from .scoring import FAULTS, GAP, STRATA, WIN, motion, require
from .sourcecheck import HERE, digest, read


def patterns(groups, flags):
    """Count each layout once for availability and each program separately for exposure."""
    groups = list(groups)
    same = {k: defaultdict(list) for k in LABELS}
    tally = {k: Counter() for k in STRATA}
    changed = []
    order = None
    for slot, roles in groups:
        for label in LABELS:
            seq = roles[label]
            seeds = [r["scene"] for r in seq]
            if order is None:
                order = seeds
            require(
                seeds == order and all(r["outcome"] != GAP for r in seq), "complete paired layouts"
            )
            same[label][tuple((r["motion"], r["outcome"]) for r in seq)].append(slot)
    require(order and len(order) == len(set(order)), "common layout order")
    for j, scene in enumerate(order):
        counts = tally[flags[scene]]
        counts["layouts"] += 1
        winners = {k: [] for k in LABELS}
        faults = 0
        for slot, roles in groups:
            old = roles["parent"][j]
            fixed = roles["focused"][j]
            if old["outcome"] in FAULTS:
                faults += 1
                counts["original_faults"] += 1
                counts["focused_lift_on_original_faults"] += int(fixed["lifted"] is not None)
                counts["focused_entry_on_original_faults"] += int(fixed["entered"] is not None)
            counts["changed_open_vs_original"] += int(not motion(old, roles["open"][j]))
            counts["changed_focused_vs_wrapped"] += int(not motion(fixed, roles["wrapped"][j]))
            counts["changed_focused_vs_original"] += int(not motion(fixed, old))
            for k in LABELS:
                if roles[k][j]["outcome"] == WIN:
                    winners[k].append(slot)
        counts["any_fault"] += int(faults > 0)
        counts["all_fault"] += int(faults == len(groups))
        for k in LABELS:
            counts["any_win_" + k] += int(bool(winners[k]))
        if any(s != winners["parent"] for s in winners.values()):
            changed.append({"index": j + 1, "scene": scene, "winners": winners})
    return {
        "layouts": {k: dict(row) for k, row in tally.items()},
        "same_motion_on_every_start": {
            k: [v for v in group.values() if len(v) > 1] for k, group in same.items()
        },
        "changed_winners": changed,
    }


def first_difference(original, edited):
    for i, (a, b) in enumerate(zip(original, edited, strict=False), 1):
        if a != b:
            return i
    return min(len(original), len(edited)) + 1 if len(original) != len(edited) else None


def evidence(slot, index, roles):
    """Only recorded commands and the corresponding public initial observation are needed."""
    from evaluator import protocol as wire
    from evaluator import vision

    from . import protocol

    folder = protocol.ROOT / "test" / check.SIMULATOR
    scene = roles["parent"][index - 1]["scene"]
    frame = (folder / "starts" / f"{scene}.bin").read_bytes()[96:]
    sensor = hashlib.sha256(frame).hexdigest()
    obs = wire.decode(frame, False)
    lm = vision.landmarks(obs, "peg")
    square = (
        vision.peg_opening(obs, lm["face"], lm["half"], square=True)
        if lm and lm["face"] is not None
        else None
    )
    out = {"slot": slot, "index": index, "scene": scene, "sensor": sensor, "differences": {}}
    for key, fit in (("default", lm["target"] if lm else None), ("square", square)):
        out[key] = fit.tolist() if fit is not None else None
    episodes = {}
    for k in LABELS:
        row = roles[k][index - 1]
        record = read(folder / f"{slot:04d}" / row["role"] / f"{scene}.json")
        require(
            row["record"] == digest(record) and row["scene"] == scene and row["reset"] == sensor,
            "public event evidence",
        )
        episodes[k] = record["episode"]
    parent = episodes.pop("parent")
    for k, episode in episodes.items():
        out["differences"][k] = {
            key: first_difference(parent[key][start:], episode[key][start:])
            for key, start in (("actions", 0), ("state_hashes", 1))
        }
    return out


def describe(*, full=False, save=False):
    """Only the project checkout with the full journals can recompute the two target frames."""
    path = HERE / "exposure.json"
    groups = list(details.assessed(HERE))
    result = patterns(groups, details.tags(HERE))
    examples = json.loads((HERE / "results/summary.json").read_bytes())["results"]["examples"]
    require(examples["blocked"], "an Open-only gain in this study")
    slot, index = examples["blocked"]
    roles = dict(groups)[slot]
    if save or full:
        event = evidence(slot, index, roles)
    else:
        event = read(path)["open_only"]
    original = roles["parent"][index - 1]
    require(
        (event["slot"], event["index"], event["scene"], event["sensor"])
        == (slot, index, original["scene"], original["reset"])
        and original["outcome"] != WIN
        and roles["open"][index - 1]["outcome"] == WIN
        and roles["focused"][index - 1]["outcome"] != WIN,
        "registered Open-only example",
    )
    result["open_only"] = event
    if save:
        with path.open("x") as f:
            json.dump({**result, "checksum": digest(result)}, f, indent=2, allow_nan=False)
            f.write("\n")
    require(result == read(path), "shared layouts and examples")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="Recompute public fits and command differences."
    )
    parser.add_argument(
        "--save", action="store_true", help="Create this study's post hoc table once."
    )
    args = parser.parse_args()
    print(
        "Verified changed layouts", len(describe(full=args.full, save=args.save)["changed_winners"])
    )
