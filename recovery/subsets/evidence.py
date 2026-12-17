"""Pack or restore complete phase experiment journals in the common archive format."""

import argparse
import json
import re
from pathlib import Path

from evaluator import simulator as sim
from search import logs
from study import register

from .. import evidence
from ..protocol import require
from . import design as d

DIRECTORY = d.HERE / "evidence"


def allowed(stage, name):
    if stage not in d.STAGES:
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
    role = (
        r"(?:masked|usual|context)(?:0[1-9]|1[0-4])"
        if stage == "screen"
        else r"policy(?:0[0-9]|1[0-2])"
    )
    job = rf"{stage}/{task}/[0-9]{{4}}/{role}"
    if re.fullmatch(rf"dispatch/{job}/batch-[0-9]{{3}}/(?:intent|complete|[0-9]+)\.json", name):
        return True
    row = "panel" if stage == "test" else "decision"
    return bool(re.fullmatch(rf"{job}/(?:[0-9]+\.json|{row}\.json|program\.py)", name))


def binding(stage, receipts):
    require(receipts.resolve() == d.HERE and stage in d.STAGES, "phase experiment")
    path = d.RECEIPTS[d.STAGES.index(stage)]
    register.publication(path)
    item = logs.read(path)
    first = logs.read(d.RECEIPTS[0])
    require(
        item["stage"] == stage
        and item["study"] == first["study"] == d.ID
        and not item["seal"]["pending"]
        and logs.digest(item["data"]) == item["seal"]["summary"],
        "phase receipt",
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


SCHEMA = evidence.ArchiveSchema(d.STAGES, allowed, binding)


def pack(stage):
    return evidence.pack(stage, root=d.ROOT, directory=DIRECTORY, receipts=d.HERE, schema=SCHEMA)


def restore(destination=d.ROOT):
    return evidence.restore(destination, directory=DIRECTORY, receipts=d.HERE, schema=SCHEMA)


def verify(against=None, stage=None):
    return evidence.verify(
        directory=DIRECTORY,
        receipts=d.HERE,
        schema=SCHEMA,
        stages=(stage,) if stage else None,
        against=against,
    )


def main():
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


if __name__ == "__main__":
    main()
