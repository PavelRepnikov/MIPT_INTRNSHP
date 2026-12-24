"""Archive rules for the two separately registered simulator experiments."""

import argparse
import json
import re
from pathlib import Path

from evaluator import simulator as sim
from search import logs
from study import register

from .protocol import require


def allowed(stage, name, job, *, offset=r"[0-9]{3}"):
    if stage not in ("screen", "test"):
        return False
    if name == "manifest.json":
        return stage == "screen"
    if name in {f"{stage}/{n}.json" for n in ("cursor", "seal", "timing")}:
        return True
    task = re.escape(sim.PEG)
    if re.fullmatch(rf"{stage}/{task}/starts/[0-9]+\.bin", name):
        return True
    if name == f"dispatch/{stage}/implementation.json":
        return True
    job = rf"{stage}/{task}/{job}"
    if re.fullmatch(rf"dispatch/{job}/batch-{offset}/(?:intent|complete|[0-9]+)\.json", name):
        return True
    row = "panel" if stage == "test" else "decision"
    return bool(re.fullmatch(rf"{job}/(?:[0-9]+\.json|{row}\.json|program\.py)", name))


def binding(stage, receipts, d):
    require(receipts.resolve() == d.HERE and stage in d.STAGES, "supplementary experiment")
    path = d.RECEIPTS[d.STAGES.index(stage)]
    register.publication(path)
    item = logs.read(path)
    first = logs.read(d.RECEIPTS[0])
    require(
        item["stage"] == stage
        and item["study"] == first["study"] == d.ID
        and not item["seal"]["pending"]
        and logs.digest(item["data"]) == item["seal"]["summary"],
        "supplementary receipt",
    )
    return {
        "schema": 1,
        "study": d.ID,
        "stage": stage,
        "registration": logs.digest(logs.read(d.LOCK)),
        "manifest": first["previous"],
        "seal": logs.digest(item["seal"]),
        "receipt": logs.digest(item),
    }


def main(d, pack, verify, restore):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("pack").add_argument("stage", choices=d.STAGES)
    check = commands.add_parser("verify")
    check.add_argument("--against", type=Path)
    check.add_argument("--stage", choices=d.STAGES)
    commands.add_parser("restore").add_argument("destination", type=Path, nargs="?", default=d.ROOT)
    args = parser.parse_args()
    if args.action == "pack":
        counts = pack(args.stage)
    elif args.action == "verify":
        counts = verify(args.against, args.stage)
    else:
        counts = restore(args.destination)
    print(json.dumps(counts, indent=2))
