"""Reproduce the missing-target diagnoses from the published base-camera measurements."""

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from benchmarks import peg_reobserve
from evaluator import protocol
from evaluator.policy import Camera
from evaluator.vision import peg
from search import evaluation, logs

from .build import DATA

ARCHIVE = DATA / "peg-occlusions.npz"
FIELDS = {
    "rgb": (np.uint8, (256, 256, 3)),
    "depth_m": (np.float32, (256, 256)),
    "intrinsic_cv": (np.float32, (3, 3)),
    "extrinsic_cv": (np.float32, (3, 4)),
}


def missing():
    rows = logs.read(DATA / "peg-reobserve.json")["pairs"]
    return {r["scene"]: r for r in rows if r["group"] != "initial_target"}


def extract(root):
    """Retain the base camera only, after validating the exact original public input."""
    cameras = {}
    for scene, pair in missing().items():
        payload = (root / "starts" / f"{scene}.bin").read_bytes()
        record = logs.read(root / "original" / f"{scene}.json")
        if (
            record["episode"]["seed"] != scene
            or evaluation.summarize(record)["reset"] != pair["reset"]
            or hashlib.sha256(payload[32:]).digest() != payload[:32]
            or hashlib.sha256(payload[96:]).hexdigest() != record["episode"]["reset_sensor_hash"]
        ):
            raise ValueError(f"Unmatched public frame on layout {scene}")
        cameras[scene] = protocol.decode(payload[96:], False).cameras["base_camera"]
    return cameras


def save(path, cameras):
    arrays = {name: np.stack([getattr(c, name) for c in cameras.values()]) for name in FIELDS}
    with path.open("xb") as file:
        np.savez_compressed(file, scenes=np.array(list(cameras), dtype=np.int16), **arrays)


def read(path=ARCHIVE):
    """Read only numeric RGB, depth and calibration arrays indexed by layout."""
    with np.load(path, allow_pickle=False) as data:
        if set(data.files) != {"scenes", *FIELDS}:
            raise ValueError("Unexpected camera archive fields")
        ids = data["scenes"]
        if ids.dtype != np.int16 or ids.tolist() != list(missing()):
            raise ValueError("Expected the development layouts without an initial target")
        arrays = {name: data[name] for name in FIELDS}
    for name, (dtype, shape) in FIELDS.items():
        a = arrays[name]
        if a.dtype != dtype or a.shape != (len(ids), *shape) or not np.isfinite(a).all():
            raise ValueError(f"Unexpected {name} in camera archive")
    return {
        scene: Camera(**{k: a[i] for k, a in arrays.items()})
        for i, scene in enumerate(ids.tolist())
    }


def projection(camera):
    """Return coordinates along the two axes of the measured fixture face, in meters."""
    obs = SimpleNamespace(cameras={"base_camera": camera})
    lm = peg.measure(obs)
    if lm is None or lm["face"] is None or lm["target"] is not None:
        raise ValueError("Expected a visible fixture without a four-edge estimate")
    transform, half = lm["face"], lm["half"]
    center, rotation = transform[:3, 3], transform[:3, :3]
    interior, surface = peg._opening_points(camera, center, rotation, half[0])
    target = peg.opening(obs, transform, half, square=True)
    mid = None if target is None else rotation[:, 1:].T @ (target[:3, 3] - center)
    return interior, surface, mid, float(half[1] + 0.003)


def diagnose(cameras):
    result = {}
    for scene, camera in cameras.items():
        interior, face, mid, half = projection(camera)
        # Describe the original four-edge criterion even when an earlier
        # size or ray-count check rejected the measurement first.
        center = (interior.min(0) + interior.max(0)) / 2
        x, z = (face - center).T
        result[scene] = {
            "through_rays": len(interior),
            "upper_support": int(((abs(z - half) < 0.006) & (abs(x) < half)).sum()),
            "center_mm": None if mid is None else (mid * 1000).round(2).tolist(),
        }
    return result


def verify():
    """Recompute every missing target, checking the recorded behavior against the controls."""
    spec = json.loads(peg_reobserve.SQUARE_DESIGN.read_text())
    peg_reobserve.prepare(spec, square=True)
    after = logs.read(DATA / "peg-square.json")
    before = logs.read(DATA / "peg-reobserve.json")
    if (
        after["design"] != logs.digest(spec)
        or after["cells"]["original"] != before["cells"]["original"]
        or after["contrasts"] != peg_reobserve.contrasts(after["cells"])
        or [r["scene"] for r in after["pairs"]] != peg_reobserve.SCENES
    ):
        raise ValueError("The opening design, control or contrasts changed")
    scenes = diagnose(read())
    fitted = {s for s, d in scenes.items() if d["center_mm"] is not None}
    for row, control in zip(after["pairs"], before["pairs"], strict=True):
        scene = row["scene"]
        if any(row[k] != control[k] for k in ("scene", "group", "original", "reset")) or any(
            row[k][0] != control[k][0] for k in ("steps", "actions", "states")
        ):
            raise ValueError(f"Different control on layout {scene}")
        if row["inferred"] is not (scene in fitted if scene in scenes else None):
            raise ValueError(f"Different estimate on layout {scene}")
        same = row["actions"][0] == row["actions"][1]
        if same != (row["first_changed_tick"] is None) or (scene not in fitted and not same):
            raise ValueError(f"Unexpected command change on layout {scene}")
        if same and (row["states"][0] != row["states"][1] or row["original"] != row["retry"]):
            raise ValueError(f"Divergent history for identical commands on layout {scene}")
    for key, counts in after["groups"].items():
        rows = [r for r in after["pairs"] if r["group"] == key]
        if counts != {
            "layouts": len(rows),
            "original": sum(r["original"] for r in rows),
            "retry": sum(r["retry"] for r in rows),
            "changed": sum(r["first_changed_tick"] is not None for r in rows),
        }:
            raise ValueError(f"Inconsistent group {key}")
    for i, key in enumerate(("original", "retry")):
        cell = after["cells"][key]
        if (
            cell["episodes"] != len(after["pairs"])
            or cell["policy"] != spec["programs"][key]
            or cell["actions"] != sum(r["steps"][i] for r in after["pairs"])
            or cell["solved"] != [r["scene"] for r in after["pairs"] if r[key]]
        ):
            raise ValueError(f"Inconsistent results for {key}")
    return {
        "layouts": len(after["pairs"]),
        "missing": len(scenes),
        "inferred": len(fitted),
        "solved_with_estimate": len(fitted.intersection(after["cells"]["retry"]["solved"])),
        **after["contrasts"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-run", type=Path, help="check the public frames from local journals")
    parser.add_argument("--write", type=Path, help="create a new archive from --from-run")
    args = parser.parse_args()
    if args.write:
        if not args.from_run or args.write.suffix != ".npz":
            parser.error("--write needs --from-run and a new .npz path")
        save(args.write, extract(args.from_run))
    cameras = read(args.write or ARCHIVE)
    if args.from_run:
        for scene, camera in extract(args.from_run).items():
            for field in FIELDS:
                if getattr(camera, field).tobytes() != getattr(cameras[scene], field).tobytes():
                    raise ValueError(f"Public {field} changed on layout {scene}")
    print(json.dumps(diagnose(cameras), indent=2))
