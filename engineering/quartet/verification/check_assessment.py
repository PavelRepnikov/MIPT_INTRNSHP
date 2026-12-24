"""Audit only the extra clean-install assessment rerun. No simulation or model access."""

import argparse
import csv
import hashlib
import json
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

# Invoke from the verified repository, using the separate script from the release.
sys.path.insert(0, str(Path.cwd()))

from quartet import protocol
from report import diagnostics
from search import logs
from wrist import repeat, reproduce

ROOT = protocol.ROOT
HERE = Path(__file__).resolve().parent
STAGE = "test"
METHODS = ("rule", "matched", "fresh")


def check(ok, label):
    if not ok:
        raise ValueError(f"Inconsistent {label}")


def successes(rows, column, selection):
    """Reuse the frozen selection, including ties. No program can be reselected."""
    jobs = defaultdict(dict)
    scenes = set()
    for r in rows:
        stage, task, seed, arm, file = r["original"].split("/")
        job = f"{task}/{seed}/{arm}"
        check(stage == STAGE and file == f"{r['scene']}.json" and file not in jobs[job], "trial")
        jobs[job][file] = r[column]
        scenes.add(file)
    check(len(scenes) == 86 and all(x.keys() == scenes for x in jobs.values()), "panel")
    groups = selection["groups"]
    check(
        len(groups) == 12
        and len(jobs) == 96
        and {j for g in groups for j in g["jobs"]} == jobs.keys(),
        "jobs",
    )
    unit = selection["unit_denominator"]
    check(unit == 144, "weight unit")
    wins = Counter()
    for g in groups:
        for method in METHODS:
            weights = g["methods"][method]["deployed"]
            check(sum(weights) == unit, "deployment weights")
            for name, weight in zip(g["jobs"], weights, strict=True):
                wins[method] += weight * sum(o == "success" for o in jobs[name].values())
    scale = len(groups) * unit * len(scenes)
    return {
        "successes_including_shared": sum(r[column] == "success" for r in rows),
        "missing_including_shared": sum(r[column] is None for r in rows),
        "weighted_numerators": dict(wins),
        "denominator": scale,
        "success_percent": {k: 100 * wins[k] / scale for k in METHODS},
        "primary_pp": 100 * (wins["rule"] - wins["matched"]) / scale,
        "secondary_pp": 100 * (wins["rule"] - wins["fresh"]) / scale,
    }


def derive(folder, cache=None):
    binding = logs.read(protocol.HERE / "replay/source.json")
    selection = logs.read(protocol.SELECTION)
    check(logs.digest(selection) == binding["selection"], "evidence selection")
    if cache:
        check(logs.read(cache / "source.json") == binding, "replay seals")
    cases = repeat.catalogue(ROOT, protocol.schedule(), STAGE)
    check(len(cases) == 7396 and len({c.policy for c in cases.values()}) == 86, "program coverage")
    file = folder / "test.json.xz"
    packets = reproduce.packets(cases, file, cache / STAGE if cache else None)
    pairs = []
    for key, case in cases.items():
        pairs.extend(reproduce.check_run(key, case, packets[key], ROOT))
    check(len(pairs) == 8256, "all held-out comparisons")
    with (protocol.HERE / "replay/results/comparisons.csv").open(newline="") as stream:
        old = {r["original"]: r for r in csv.DictReader(stream) if r["stage"] == STAGE}
    check(len(old) == len(pairs), "comparison table")
    for p in pairs:
        earlier = old[p["original"]]
        check(
            all(
                str(p[k]) == earlier[k]
                for k in ("before", "original_identity", "key", "scene", "policy")
            ),
            "original behavior",
        )
    summary = {
        "study": protocol.ID,
        "source": logs.digest(binding),
        "selection": logs.digest(selection),
        "stage": STAGE,
        "model_requests": 0,
        "replay_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "programs": len({c.policy for c in cases.values()}),
        "layouts": len({c.scene for c in cases.values()}),
        "comparisons": reproduce.comparisons(pairs),
        "original": successes(pairs, "before", selection),
        "rerun": successes(pairs, "after", selection),
    }
    return pairs, summary


def save(folder, pairs, summary):
    diagnostics._json(folder / "summary.json", summary)
    diagnostics._csv(folder / "comparisons.csv", pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache",
        type=Path,
        help="Pack a new quartet.replay test cache into a new output directory",
    )
    parser.add_argument("--out", type=Path, help="Read or create this directory")
    args = parser.parse_args()
    folder = args.out or HERE / "results"
    if args.cache:
        if not args.out:
            parser.error("Use --out with --cache to keep the released copy intact")
        folder.mkdir(parents=True, exist_ok=False)
        save(folder, *derive(folder, args.cache))
    pairs, summary = derive(folder)
    with tempfile.TemporaryDirectory() as work:
        save(Path(work), pairs, summary)
        for f in Path(work).iterdir():
            check(f.read_bytes() == (folder / f.name).read_bytes(), f.name)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
