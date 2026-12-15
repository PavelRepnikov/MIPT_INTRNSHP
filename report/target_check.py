"""Score original development reset fits against socket geometry without executing a policy."""

import argparse
import hashlib
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np

from benchmarks import splits
from evaluator import kits, protocol, vision
from evaluator.vision import kits as sensor
from search import logs
from study import register

from . import diagnostics, race_plan, route_eval, route_plan

PANELS = {"routing": (route_plan.PLAN, route_eval.ROOT), "race": (race_plan.PLAN, race_plan.ROOT)}
CATEGORIES = (
    "few_points",
    "no_opening",
    "wrong_grid",
    "rejected",
    "wrong_center",
    "wrong_mask",
    "correct",
)
VIEWS = ("both", *protocol.CAMERAS)


def estimates(obs):
    """The input to this part is exclusively the worker's own RGB-D observation."""
    for name in VIEWS:
        part = obs if name == "both" else replace(obs, cameras={name: obs.cameras[name]})
        points, openings = sensor._holes(part)
        fitted = vision.landmarks(part, "piece")
        yield name, len(points), openings, fitted


def target(board, shape):
    """Only for the evaluator. Match the board generator's axes and quarter turns."""
    index, turns = kits.layout(board)[shape]
    center = kits.TILE * np.array([index % 2 - 0.5, index // 2 - 1])
    # The generator traverses rows toward -Y and columns toward +X.
    # The sensor grid instead indexes positive X, then positive Y.
    socket = np.rot90(kits.footprint(shape), turns)
    return center, socket[::-1, :].T


def classify(count, openings, fit, center, grid):
    def distance(xy):
        return float(np.linalg.norm(xy - center))

    close = [mask for xy, mask in openings if distance(xy) < 0.020]
    if len(close) > 1:
        raise ValueError("Nonunique opening at the target")
    matches = bool(close) and np.array_equal(grid, close[0])
    missing = fit is None or fit["target"] is None
    gap = None
    if missing:
        if count < 20:
            reason = "few_points"
        elif not close:
            reason = "no_opening"
        elif not matches:
            reason = "wrong_grid"
        else:
            reason = "rejected"
    else:
        pos = fit["target"][:2, 3]
        if not any(
            np.array_equal(pos, xy) and np.array_equal(fit["grid"], mask) for xy, mask in openings
        ):
            raise ValueError("Fit must refer to a measured opening")
        gap = distance(pos)
        if gap >= 0.020:
            reason = "wrong_center"
        elif not matches:
            reason = "wrong_mask"
        else:
            reason = "correct"
    return {
        "points": count,
        "openings": len(openings),
        "at_target": bool(close),
        "grid_available": matches,
        "missing": missing,
        "reason": reason,
        "center_error_mm": None if gap is None else round(1000 * gap, 6),
        "within_clearance": reason == "correct" and gap < kits.GAP,
    }


def evaluate(plan, root):
    catalog = kits.catalog()
    for b in plan["boards"]:
        scene, board, shape = (b[k] for k in ("seed", "board", "shape"))
        if (
            splits.kit_for_seed(scene, kits.KIT_COUNT) != board
            or catalog[board]["obj_to_place"] != shape
        ):
            raise ValueError("Unmatched kit")
        data = (root / "development" / route_plan.TASK / "starts" / f"{scene}.bin").read_bytes()
        if hashlib.sha256(data[32:]).digest() != data[:32]:
            raise ValueError("Corrupt camera input")
        raw = data[96:]
        views = list(estimates(protocol.decode(raw, False)))
        truth = target(board, shape)
        for name, count, openings, fit in views:
            yield {
                "scene": scene,
                "board": board,
                "shape": shape,
                "view": name,
                "public_sha256": hashlib.sha256(raw).hexdigest(),
                **classify(count, openings, fit, *truth),
            }


def summarize(rows, scenes):
    data = {(x["scene"], x["view"]): x for x in rows}
    keys = {(scene, name) for scene in scenes for name in VIEWS}
    if set(data) != keys or len(data) != len(rows) or len(set(scenes)) != len(scenes):
        raise ValueError("Expected exactly three views per reset")
    totals = []
    for view in VIEWS:
        cases = [data[s, view] for s in scenes]
        counts = Counter(r["reason"] for r in cases)
        if not set(counts) <= set(CATEGORIES):
            raise ValueError("Unknown fit category")
        full = [data[s, "both"] for s in scenes]
        totals.append(
            {
                "view": view,
                "boards": len(cases),
                "missing": sum(v["missing"] for v in cases),
                **{k: counts[k] for k in CATEGORIES},
                "within_clearance": sum(v["within_clearance"] for v in cases),
                "recovered_missing": sum(
                    b["missing"] and s["reason"] == "correct"
                    for b, s in zip(full, cases, strict=True)
                ),
                "spoiled_correct": sum(
                    b["reason"] == "correct" and s["reason"] != "correct"
                    for b, s in zip(full, cases, strict=True)
                ),
            }
        )
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", choices=PANELS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    file, root = PANELS[args.panel]
    plan = logs.read(file)
    correction = Path(__file__).with_name("KIT_AXES.md")
    for path in (file, Path(__file__).with_name("KIT_DIAGNOSIS.md"), correction):
        register.publication(path)
    if (
        hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        != correction.read_text().splitlines()[-1]
    ):
        raise ValueError("Detector audit differs from its published coordinate correction")
    if logs.read(root / "manifest.json")["identity"]["plan"] != plan:
        raise ValueError("Wrong journal")
    seal = logs.read(root / "development" / "seal.json")
    if seal["count"] != plan["episodes"] or seal["pending"] is not None:
        raise ValueError("Incomplete panel")
    rows = list(evaluate(plan, root))
    table = summarize(rows, plan["panels"][route_plan.TASK])
    args.output.mkdir(parents=True, exist_ok=False)
    diagnostics._csv(args.output / "resets.csv", rows)
    diagnostics._csv(args.output / "summary.csv", table)
    for row in table:
        print(row)


if __name__ == "__main__":
    main()
