"""Reproduce the planned scene splits without evaluating a single policy."""

import argparse
import json
from pathlib import Path

import numpy as np

from evaluator import simulator as sim
from evaluator.recording import write_json

from .audit import TASKS

DEVELOPMENT_END = 128
SIZES = {"search": 8, "validation": 20, "test": 100}
MANIFEST = Path(__file__).with_name("splits.json")


def kit_for_seed(seed, count):
    # First draw in AssemblingKitsEnv._load_scene on the single CPU environment.
    # This mapping is cross-checked against real reconfigurations in test_hard_tasks.
    return int(np.random.RandomState(seed).randint(count))


def build():
    from evaluator.kits import KIT_COUNT, SHAPES, catalog

    rng = np.random.default_rng(20261213)
    reserved = set(range(DEVELOPMENT_END))
    used_kits = {kit_for_seed(seed, KIT_COUNT) for seed in reserved}
    episodes = catalog()
    splits = {}
    for task in TASKS:
        splits[task] = {}
        for phase, size in SIZES.items():
            selected = []
            # Balanced held-out shapes. No two scenes share a board identity,
            # even if initial piece positions or colors would have differed.
            targets = np.tile(rng.permutation(len(SHAPES)), 1 + size // len(SHAPES))[:size]
            for target in targets:
                for _ in range(10000):
                    seed = int(rng.integers(DEVELOPMENT_END, 2**31))
                    if seed in reserved:
                        continue
                    if task == sim.PROCEDURAL:
                        kit = kit_for_seed(seed, KIT_COUNT)
                        if kit in used_kits or episodes[kit]["obj_to_place"] != target:
                            continue
                        used_kits.add(kit)
                    selected.append(seed)
                    reserved.add(seed)
                    break
                else:
                    raise RuntimeError("Insufficient independent layouts")
            splits[task][phase] = selected
    return {
        "development_range_inclusive": [0, DEVELOPMENT_END - 1],
        "search_rng_seeds": [202601, 202602, 202603],
        "scenes": splits,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write a new manifest instead of checking it")
    args = parser.parse_args()
    manifest = build()
    if args.output:
        write_json(args.output, manifest)
    elif manifest != json.loads(MANIFEST.read_text()):
        raise ValueError("The frozen splits differ from the deterministic allocation")
    else:
        print("Verified scene splits and kit allocation.")


if __name__ == "__main__":
    main()
