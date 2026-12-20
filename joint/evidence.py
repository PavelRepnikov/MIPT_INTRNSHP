"""Pack, verify and restore the exact execution journals without running controllers."""

import argparse
import re
import tempfile
from pathlib import Path

from recovery import evidence
from report import bundle
from search import logs

from . import design as d
from . import runner

ARCHIVE = d.HERE / "evidence"


def allowed(stage, name):
    """The member reader accepts only the files produced by this study."""
    if stage not in d.STAGES:
        return False
    if name == f"{stage}/timing.json":
        return True
    if stage == "propose":
        return bool(re.fullmatch(r"propose/calls/g202612191[0-9]-[0-2]\.json", name))
    if stage == "refine" and re.fullmatch(r"refine/calls/refine-[0-3]\.json", name):
        return True
    return bool(
        re.fullmatch(rf"{stage}/starts/[0-9]{{7,10}}\.bin", name)
        or re.fullmatch(rf"{stage}/raw/[0-9]{{7,10}}/[a-f0-9]{{64}}\.json", name)
    )


def identity(stage, _=None, *, study=d):
    receipt = logs.read(study.RECEIPTS[stage])
    return {
        "study": study.ID,
        "stage": stage,
        "receipt": logs.digest(receipt),
        "executions": receipt["executions"],
        "calls": len(receipt["calls"]),
        "resets": len(receipt["layouts"]),
    }


SCHEMA = evidence.ArchiveSchema(d.STAGES, allowed, identity)


def names(root, stage):
    folder = root / stage
    d.require(folder.is_dir() and not folder.is_symlink(), "journal folder")
    for path in sorted(folder.rglob("*")):
        d.require(not path.is_symlink(), "journal symlink")
        if path.is_dir() or path == folder / ".lock":
            continue
        name = path.relative_to(root).as_posix()
        d.require(allowed(stage, name) and path.is_file(), f"unexpected file {name}")
        yield name


def pack(root, stage, directory=ARCHIVE, *, study=d, audit=runner.verify_stage):
    audit(root, stage)
    directory.mkdir(parents=True, exist_ok=True)
    index = f"{stage}.json"
    d.require(
        not directory.is_symlink()
        and not list(directory.glob(stage + "-*"))
        and not (directory / index).exists(),
        "fresh archive",
    )
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp = Path(tmp)
        batch, parts, size = [], [], 0
        for name in names(root, stage):
            size += (root / name).stat().st_size
            batch.append(name)
            if size >= min(bundle.BATCH, 136 * 1024**2):
                bundle._write(root, stage, tmp, batch, parts)
                batch, size = [], 0
        if batch:
            bundle._write(root, stage, tmp, batch, parts)
        logs.write(tmp / index, {**identity(stage, study=study), "parts": parts})
        result = check(stage, tmp, against=root, study=study)
        for name in [p["name"] for p in parts] + [index]:
            with (directory / name).open("xb") as file:
                file.write((tmp / name).read_bytes())
    return result


def check(stage, directory=ARCHIVE, *, out=None, against=None, study=d):
    d.require(stage in study.STAGES, "archive stage")
    index = directory / f"{stage}.json"
    d.require(
        not directory.is_symlink()
        and not index.is_symlink()
        and index.stat().st_size <= bundle.MAX_FILE,
        "archive index",
    )
    head = logs.read(index)
    parts = head.pop("parts")
    expected = [f"{stage}-{i + 1:03}.tar.xz" for i in range(len(parts))]
    d.require(
        head == identity(stage, study=study)
        and parts
        and [p["name"] for p in parts] == expected
        and set(expected) == {p.name for p in directory.glob(f"{stage}-*")},
        "archive parts",
    )
    seen = set()
    total = 0
    for part in parts:
        total += part["bytes"]
        d.require(part["bytes"] > 0 and total <= bundle.MAX_RAW, "size limit")
        evidence._members(directory, stage, part, seen, out, against, {}, SCHEMA)
    d.require(
        len(seen) == head["executions"] + head["resets"] + head["calls"] + 1
        and f"{stage}/timing.json" in seen,
        "archive coverage",
    )
    if against is not None:
        d.require(set(names(against, stage)) == seen, "on-disk coverage")
    return bundle._totals(parts)


def restore(dest, directory=ARCHIVE, *, study=d, audit=runner.verify_stage):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a fresh restoration directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "journals"
        for stage in study.STAGES:
            check(stage, directory, out=folder, study=study)
            audit(folder, stage, history=False)
        folder.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--ablate", action="store_true", help="use the pickup field comparisons")
    variants.add_argument("--grip", action="store_true", help="use the pickup experiment")
    variants.add_argument("--once", action="store_true", help="use the first-image ablation")
    variants.add_argument("--pace", action="store_true", help="use the independent timing study")
    variants.add_argument("--aperture", action="store_true", help="use the missing opening study")
    variants.add_argument(
        "--route", action="store_true", help="use the independent strategy selection study"
    )
    cli = parser.add_subparsers(dest="action", required=True)
    cli.add_parser("pack").add_argument("stage", choices=d.STAGES)
    verify = cli.add_parser("verify")
    verify.add_argument("--against", type=Path)
    verify.add_argument("--stage", choices=d.STAGES)
    cli.add_parser("restore").add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.ablate:
        from .grip import ablate as study
        from .grip.ablate import verify_stage
    elif args.grip:
        from .grip import design as study
        from .grip.run import verify_stage
    elif args.once:
        from .aperture import once as study
        from .aperture.once import verify_stage
    elif args.route:
        from .route import design as study
        from .route.run import verify_stage
    elif args.aperture:
        from .aperture import design as study
        from .aperture.run import verify_stage
    elif args.pace:
        from .pace import design as study
        from .pace.run import verify_stage
    else:
        study, verify_stage = d, runner.verify_stage
    directory = study.HERE / "evidence"
    if getattr(args, "stage", None) and args.stage not in study.STAGES:
        parser.error("Choose a stage in the selected experiment")
    if args.action == "pack":
        print(pack(study.ROOT, args.stage, directory, study=study, audit=verify_stage))
    elif args.action == "verify":
        for stage in (args.stage,) if args.stage else study.STAGES:
            print(stage, check(stage, directory, against=args.against, study=study))
    else:
        dest = args.destination or study.ROOT
        restore(dest, directory, study=study, audit=verify_stage)
        print("Restored and verified", dest)


if __name__ == "__main__":
    main()
