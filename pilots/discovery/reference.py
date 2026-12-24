"""After testing, evaluate the unchanged 96.8% peg reference on the same starts."""

import argparse
import hashlib
import json
import lzma
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import sandbox
from experiments import records
from joint.grip import design as grip
from joint.grip import run as original
from search import logs
from study import register

from . import collect, registry
from . import design as d
from .design import check

PIN = "candidate:538e93ca3953388e4e6b5c2f1317f450f76c6c0c00e07c20f40b7e5f1410c5ee"
SUMMARY = d.HERE / "reference.json"
DATA = d.HERE / "evidence" / "reference.json.xz"


def source():
    earlier = logs.read(grip.RECEIPTS["search"])["data"]
    key = earlier["preferred"]
    raw = original.restore(earlier)[key]
    check(
        sandbox.identifier(raw) == earlier["programs"][key] == PIN, "frozen engineering controller"
    )
    return raw


def paired(reference, values):
    pairs = list(zip(reference, values, strict=True))
    return {
        "reference_only": pairs.count((True, False)),
        "agent_only": pairs.count((False, True)),
        "both": pairs.count((True, True)),
        "neither": pairs.count((False, False)),
    }


def inputs(root):
    lock = registry.verify(history=False)
    test = logs.read(d.RECEIPTS["test"])
    sealed = test["tasks"]["peg"]
    data = registry.load(root, "test", "peg", {"test": test})
    scenes = lock["plan"]["layouts"]["peg"]["test"]
    check(set(map(str, scenes)) == set(sealed["layouts"]), "all matched peg starts")
    for s in scenes:
        collect.reset(root / "frames/peg", s)
    return scenes, logs.digest(test), sealed, data["outcomes"]


def analyze(root, packets, timing):
    seeds, previous, sealed, choices = inputs(root)
    successes = []
    faults = steps = 0
    check(len(packets) == len(seeds), "reference size")
    for packet, seed in zip(packets, seeds, strict=True):
        expected = {
            "previous": previous,
            "stage": "reference",
            "task": "peg",
            "policy": PIN,
            "seed": seed,
            "probe": False,
        }
        check(packet["binding"] == expected, "same reference")
        if packet["result"] is None:
            successes.append(False)
            faults += 1
            continue
        row = collect.inspect(packet, expected, collect.reset(root / "frames/peg", seed))
        result = packet["result"]
        check(
            result["simulator"] == sealed["simulator"]
            and result["episode"]["layout_hash"] == sealed["layouts"][str(seed)],
            "reference physical pairing",
        )
        successes.append(row["result"] == "success")
        faults += int(row["result"] in collect.sensors.FAULTS)
        steps += row["steps"]
    return {
        "test": previous,
        "policy": PIN,
        "seeds": seeds,
        "wins": sum(successes),
        "n": len(seeds),
        "status": "".join("S" if x else "-" for x in successes),
        "faults": faults,
        "commands": steps,
        "timing": timing,
        "pairings": {
            arm: paired(successes, [t["result"] == "success" for t in values])
            for arm, values in choices.items()
        },
    }


def evaluate(root, workers):
    check(not SUMMARY.exists() and not DATA.exists(), "new comparison")
    register.publication(d.RECEIPTS["test"])
    register.publication(d.HERE / "OBSERVATIONS.md")
    scenes, previous, _, _ = inputs(root)
    program = source()
    folder = root / "reference" / "peg"
    folder.mkdir(exist_ok=True, parents=True)
    (root / "frames/peg/.locks").mkdir(exist_ok=True)
    with (
        logs.locked(root),
        records.ActiveTimer(folder) as timer,
        ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=collect.initialize,
            initargs=("peg",),
        ) as pool,
    ):
        book = collect.Book(root, "reference", "peg", scenes, previous, pool=pool, timer=timer)
        book.measure({"reference": program})
        check(book.summary()["assigned"] == len(scenes), "complete reference")
    return [logs.read(collect.path_for(folder, PIN, s)) for s in scenes], logs.read(
        folder / "timing.json"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        data = DATA.read_bytes()
        summary = logs.read(SUMMARY)
        check(hashlib.sha256(data).hexdigest() == summary.pop("sha256"), "original journal")
        source()
        result = analyze(args.root, json.loads(lzma.decompress(data)), summary["timing"])
        check(summary == result, "matched reference result")
    else:
        packets, timing = evaluate(args.root, args.workers)
        result = analyze(args.root, packets, timing)
        raw = json.dumps(packets, allow_nan=False, separators=(",", ":")).encode()
        data = lzma.compress(raw, preset=3)
        DATA.parent.mkdir(exist_ok=True)
        with DATA.open("xb") as file:
            file.write(data)
        logs.write(SUMMARY, {**result, "sha256": hashlib.sha256(data).hexdigest()})
    print("Engineering comparison", result["wins"], "/", result["n"], result["pairings"])


if __name__ == "__main__":
    main()
