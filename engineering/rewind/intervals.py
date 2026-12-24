"""Independent check of all paired intervals using layout multiplicities."""

import csv
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ARM = ("original", "straight", "center", "selected")
CONTRASTS = {
    "straight": (1, 0),
    "center": (2, 0),
    "selected": (3, 0),
    "vs_straight": (3, 1),
    "vs_center": (3, 2),
}


def counts(n=64, resamples=10_000):
    """Draw integer layout IDs, then apply their multiplicities to every contrast."""
    indices = np.random.default_rng(2026121905).integers(n, size=(resamples, n))
    indices += n * np.arange(resamples)[:, None]
    return np.bincount(indices.ravel(), minlength=n * resamples).reshape(resamples, n)


def compare(deltas, weights, want, label):
    draws = weights @ deltas.sum(axis=1)
    lo, hi = np.percentile(draws, (2.5, 97.5)) * 100 / 640
    actual = [deltas.sum() * 100 / 640, lo, hi]
    reference = [want["delta_pp"], *want["layout_interval_pp"]]
    if not np.allclose(actual, reference, rtol=0, atol=1e-10):
        raise ValueError(f"{label} interval differs")


def verify(rows, summary):
    assigned = set()
    for r in rows:
        key = (r["group"], int(r["parent"]), int(r["scene"]))
        if key in assigned or key[0] not in ("seen", "new"):
            raise ValueError("Duplicate or unknown assignment")
        assigned.add(key)
    weights = counts()
    layouts = sorted({k[2] for k in assigned})
    if len(layouts) != 64 or len({k[1] for k in assigned}) != 20:
        raise ValueError("Expected 64 shared layouts across 20 programs")
    for group in ("seen", "new"):
        programs = sorted({p for g, p, _ in assigned if g == group})
        pairs = {(int(r["parent"]), int(r["scene"])): r for r in rows if r["group"] == group}
        if len(programs) != 10 or len(pairs) != 640:
            raise ValueError("Missing or repeated program-layout pairing")
        cube = np.array([[[int(pairs[p, s][a]) for a in ARM] for p in programs] for s in layouts])
        if not np.isin(cube, [0, 1]).all():
            raise ValueError("Expected binary success")
        for label, (left, right) in CONTRASTS.items():
            deltas = cube[:, :, left] - cube[:, :, right]
            compare(deltas, weights, summary[group][label], f"{group} {label}")


def verify_retreat(rows, changed, summary):
    """Rejoin the supplemental rows to the same unfiltered assignments."""
    alternate = {
        (r["group"], int(r["scene"]), int(r["parent"])): r
        for r in changed
        if r["group"] != "development"
    }
    if (
        len(changed) != 1320
        or len(alternate) != 1280
        or sum(r["group"] == "development" for r in changed) != 40
    ):
        raise ValueError("Incomplete zero-target comparison")
    weights = counts()
    for group in ("seen", "new"):
        panel = sorted(
            (r for r in rows if r["group"] == group),
            key=lambda r: (int(r["scene"]), int(r["parent"])),
        )
        differences = []
        for r in panel:
            row = alternate.pop((group, int(r["scene"]), int(r["parent"])))
            if row["trigger"] != r["trigger"] or int(row["selected"]) != int(r["selected"]):
                raise ValueError("Changed alert or selected outcome")
            zero = int(row["zero_shift"])
            if zero not in (0, 1) or (not row["trigger"] and zero != int(r["original"])):
                raise ValueError("Invalid zero-shift outcome")
            differences.append(int(r["selected"]) - zero)
        values = np.array(differences).reshape((64, 10))
        compare(values, weights, summary[group], f"retreat {group}")


def main():
    with (HERE / "results/paired.csv").open() as f:
        rows = list(csv.DictReader(f))
    estimate = json.loads((HERE / "assessment.json").read_text())["data"]
    verify(rows, estimate)
    print("Verified 10 paired 95% intervals with 10,000 resampled layout counts.")
    with (HERE / "retreat/paired.csv").open() as f:
        changed = list(csv.DictReader(f))
    summary = json.loads((HERE / "retreat/summary.json").read_text())["summary"]
    verify_retreat(rows, changed, summary)
    print("Verified both supplemental comparisons on the same starts.")


if __name__ == "__main__":
    main()
