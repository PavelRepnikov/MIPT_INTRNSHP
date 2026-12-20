"""Replay both pickups wherever the two-test rule requests a change."""

import argparse
import multiprocessing
import tempfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

from evaluator import recording, rollout
from evaluator import simulator as sim
from report.diagnostics import _csv
from search import logs

from .. import diagnose
from ..aperture import design as aperture
from ..aperture import fit
from ..pace.retention import BEFORE, Retention
from ..policy import require
from . import design as d

OUT = d.HERE / "carry.csv"
FEATURES = ("volume", "reach")


def route(rule, values):
    for feature, cut, slot in rule["tests"]:
        if values[feature] > cut:
            return FEATURES[feature], slot
    return "unchanged", 0


def jobs(lock, selected, test):
    require(
        test["previous"] == logs.digest(selected) and selected["previous"] == logs.digest(lock),
        "pickup diagnostics order",
    )
    data = test["data"]
    rule = selected["data"]["rules"]["double"]
    records = zip(
        lock["plan"]["assessment"], data["features"], data["direct"]["double"]["slots"], strict=True
    )
    for index, (seed, x, slot) in enumerate(records, 1):
        region, entry = route(rule, x)
        require(slot == entry, "audit pickup branch")
        if entry:
            yield index, seed, x, region, slot


def chunk(args):
    folder, cases, policies, setting, recipe = args
    rows = []
    with closing(sim.make_env(sim.PEG, False)) as raw:
        replay = Retention(raw, folder, replay=True)
        replay.fit_spec, replay.recipe = fit.Fit(**setting), recipe
        for position, seed, x, region, slot in cases:
            for name in ("parent", "double"):
                policy = policies[name]
                rec = diagnose.trajectory(folder, seed, policy["policy"])
                ep = rec["episode"]
                require(
                    (policy["outcomes"][position - 1] == "W") == (ep["outcome"] == "success"),
                    "pickup outcome",
                )
                recording.replay(replay, rollout.Episode(**ep), rec["simulator"])
                samples = replay.samples
                rows.append(
                    {
                        "layout": position,
                        "seed": seed,
                        "measurement": region,
                        "program": name,
                        "slot": slot if name == "double" else 0,
                        "volume_cm3": x[0],
                        "reach_mm": x[1],
                        "episode": logs.digest(ep),
                        "category": diagnose.category(ep),
                        "first_warning": rec["end"],
                        "target": int(replay.target is not None),
                        **{
                            f"{k}_{n}": samples.get(n, {}).get(k)
                            for n in BEFORE
                            for k in ("gap_mm", "held", "down_deg", "fit")
                        },
                        "tip_z_mm_82": round(1000 * rec["tip"][80][2], 3)
                        if len(rec["tip"]) >= 81
                        else None,
                    }
                )
            if len(rows) % 128 == 0:
                print(f"Matched {len(rows) // 2}/{len(cases)} pickup pairs", flush=True)
    return rows


def build(root, workers):
    cases = list(
        jobs(
            logs.read(d.LOCK), logs.read(d.RECEIPTS["search"]), logs.read(d.RECEIPTS["assessment"])
        )
    )
    policies = logs.read(d.RECEIPTS["assessment"])["data"]["policies"]
    setting = logs.read(aperture.RECEIPTS["search"])["data"]["choice"]["fit"]
    recipe = logs.read(aperture.LOCK)["challenger"]
    batches = [
        (root / "assessment", cases[i::workers], policies, setting, recipe)
        for i in range(min(workers, len(cases)))
    ]
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        return sorted(
            (r for rows in pool.map(chunk, batches) for r in rows), key=lambda r: r["layout"]
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "new pickup diagnostics")
    rows = build(args.root, args.workers)
    if args.verify:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / OUT.name
            _csv(path, rows)
            require(path.read_bytes() == args.out.read_bytes(), "replayed pickup diagnostics")
    else:
        _csv(args.out, rows)
    print(f"Verified both programs on {len(rows) // 2} layouts with a pickup change")


if __name__ == "__main__":
    main()
