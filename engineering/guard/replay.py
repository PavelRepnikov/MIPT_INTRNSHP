"""Repeat each distinct physical job at four workers and reconstruct downstream decisions."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from recovery import replay as engine
from search import logs

from . import collect, metrics, planning
from .case import design as case
from .case import run as fixed
from .evidence import STUDIES
from .observations import Study
from .scoring import FAULTS, GAP, WIN, require

WORKERS = 4


def decisions(study, repeated):
    gates, choices = Counter(), Counter()
    for row in study.data["repairs"]["decisions"]:
        s = row["slot"]
        before = repeated["parents"][s, "parent"]
        candidates = {}
        uncertain = set()
        for name, old in row["proposals"].items():
            after = repeated["repairs"][s, name]
            candidates[name] = {**old, "outcomes": after}
            if not old["policy"]:
                gates["unavailable"] += 1
            elif GAP in before + after:
                gates["unverified"] += 1
                uncertain.add(name[:-1])
            else:
                new = planning.gate(before, after)
                gates["match" if old["gate"] == new else "changed"] += 1
        new = planning.choose(before, candidates)
        for rule, i in new.items():
            status = "match" if i == row["choices"][rule] else "changed"
            choices["unverified" if rule in uncertain else status] += 1
    return {"gates": dict(gates), "choices": dict(choices)}


def estimates(study, repeated):
    if study.design is case:
        counts = {}
        original = repeated["test"][case.SLOT, "parent"]
        for slot, label in study.order("test"):
            values = repeated["test"][slot, label]
            pairs = [(a, b) for a, b in zip(original, values, strict=True) if GAP not in (a, b)]
            counts[label] = {
                "paired": len(pairs),
                "wins": sum(y == WIN for x, y in pairs),
                "faults": sum(y in FAULTS for x, y in pairs),
                "lost": sum(x == WIN and y != WIN for x, y in pairs),
                "converted": sum(x in FAULTS and y == WIN for x, y in pairs),
            }
        return {"paired_outcomes": counts}
    blocks = study.blocks(repeated["test"])
    return {
        "diagnostics": decisions(study, repeated),
        "original_deployments_with_repeated_tests": metrics.estimate(blocks, intervals=False),
    }


def schedule(d):
    return engine.Schedule(
        tuple(s for s in reversed(d.STAGES) if s != "survey"),
        ("guard/observations.py", "guard/replay.py"),
        estimates,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("action", choices=("collect", "save", "verify"))
    parser.add_argument(
        "--output", type=Path, help="New comparison directory for save, or existing one for verify."
    )
    args = parser.parse_args()
    require(
        args.output is None or args.action != "collect", "collect writes to the repetition cache"
    )
    d = STUDIES[args.study]
    spec = schedule(d)
    output = args.output or d.HERE / "replication"
    cache = d.ROOT.with_name(d.ID + "-repeat")
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    if args.action == "collect":
        if d is case:
            fixed.run(audit=True)
        else:
            collect.run("test", audit=True)
    study = Study(d)
    if args.action == "collect":
        engine.rerun(study, cache, WORKERS, spec.stages, schedule=spec)
        return
    saving = args.action == "save"
    require(
        logs.read((cache if saving else output) / "manifest.json")["workers"] == WORKERS,
        "replication workers",
    )
    result = (
        engine.save(study, cache, output, schedule=spec)
        if saving
        else engine.verify(study, output, schedule=spec)
    )
    print(json.dumps({k: v for k, v in result.items() if not k.startswith("original_")}, indent=2))


if __name__ == "__main__":
    main()
