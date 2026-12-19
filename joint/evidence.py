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


def identity(stage, _=None):
    receipt = logs.read(d.RECEIPTS[stage])
    return {
        "study": d.ID,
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


def pack(root, stage, directory=ARCHIVE):
    runner.verify_stage(root, stage)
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
        logs.write(tmp / index, {**identity(stage), "parts": parts})
        result = check(stage, tmp, against=root)
        for name in [p["name"] for p in parts] + [index]:
            with (directory / name).open("xb") as file:
                file.write((tmp / name).read_bytes())
    return result


def check(stage, directory=ARCHIVE, *, out=None, against=None):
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
        head == identity(stage)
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


def restore(dest, directory=ARCHIVE):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a fresh restoration directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "journals"
        for stage in d.STAGES:
            check(stage, directory, out=folder)
            runner.verify_stage(folder, stage, history=False)
        folder.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    cli.add_parser("pack").add_argument("stage", choices=d.STAGES)
    verify = cli.add_parser("verify")
    verify.add_argument("--against", type=Path)
    verify.add_argument("--stage", choices=d.STAGES)
    cli.add_parser("restore").add_argument("destination", type=Path, nargs="?", default=d.ROOT)
    args = parser.parse_args()
    if args.action == "pack":
        print(pack(d.ROOT, args.stage))
    elif args.action == "verify":
        for stage in (args.stage,) if args.stage else d.STAGES:
            print(stage, check(stage, against=args.against))
    else:
        restore(args.destination)
        print("Restored and verified", args.destination)


if __name__ == "__main__":
    main()
