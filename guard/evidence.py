"""Pack or restore the two distinct sealed experiments without loading generated code."""

import argparse
import json
import re
from pathlib import Path

from evaluator import simulator as sim
from recovery import evidence, journals

from . import planning, protocol
from .case import design as case

STUDIES = {"case": case, "main": protocol}


def allowed(d, stage, path):
    """Keep admission, model records and both tests in separate path grammars."""
    if stage not in d.STAGES:
        return False
    if path == "manifest.json":
        return stage == d.STAGES[0]
    if stage == "test":
        job = (
            rf"{case.SLOT:04d}/(?:{'|'.join(case.ROLES)})"
            if d is case
            else rf"[0-9]{{4}}/policy[0-{len(planning.LABELS) - 1}]"
        )
        return journals.allowed(stage, path, job, offset=r"(?:[0-9]{3}|[1-9][0-9]{3})")
    if stage == "survey":
        return evidence.allowed(stage, path)
    task = re.escape(sim.PEG)
    if path in {f"{stage}/{n}.json" for n in ("cursor", "seal", "timing")}:
        return True
    if path == f"dispatch/{stage}/implementation.json":
        return True
    if re.fullmatch(rf"{stage}/{task}/starts/[0-9]+\.bin", path):
        return True
    prefix = rf"{stage}/{task}/[0-9]{{4}}/"
    if stage == "repairs":
        if re.fullmatch(
            rf"{prefix}(?:{'|'.join(planning.ARMS)})[1-4]/(?:request|response)\.json", path
        ):
            return True
        job = rf"{prefix}(?:{'|'.join(planning.RULES)})[1-4]"
    else:
        job = prefix + "parent"
    return bool(
        re.fullmatch(rf"dispatch/{job}/batch-000/(?:intent|complete|[0-9]+)\.json", path)
        or re.fullmatch(rf"{job}/(?:(?:[0-9]+|decision)\.json|program\.py)", path)
    )


def archive(d):
    schema = evidence.ArchiveSchema(
        d.STAGES,
        lambda stage, name: allowed(d, stage, name),
        lambda stage, receipts: journals.binding(stage, receipts, d),
    )
    return {"directory": d.HERE / "evidence", "receipts": d.HERE, "schema": schema}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("pack").add_argument("stage", choices=protocol.STAGES)
    check = commands.add_parser("verify")
    check.add_argument("--against", type=Path)
    check.add_argument("--stage", choices=protocol.STAGES)
    commands.add_parser("restore").add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    d = STUDIES[args.study]
    spec = archive(d)
    if args.action == "pack":
        counts = evidence.pack(args.stage, root=d.ROOT, **spec)
    elif args.action == "verify":
        stages = (args.stage,) if args.stage else None
        counts = evidence.verify(against=args.against, stages=stages, **spec)
    else:
        counts = evidence.restore(args.destination or d.ROOT, **spec)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
