"""Archive sealed journals and restore them offline without loading generated Python."""

import argparse
import hashlib
import json
import re
import tarfile
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from evaluator import simulator as sim
from report import bundle
from search import logs

from . import protocol as p
from .protocol import require

DIRECTORY = p.HERE / "evidence"
ROLES = {"parents": ("parent",), "repairs": p.ARMS, "test": p.OPTIONS}


def allowed(stage, name):
    """Use a separate, closed path grammar for each collection stage."""
    if stage not in p.STAGES:
        return False
    if name in {f"{stage}/{n}.json" for n in ("cursor", "seal", "timing")}:
        return True
    task = re.escape(sim.PEG)
    if re.fullmatch(rf"{stage}/{task}/starts/[0-9]+\.bin", name):
        return True
    if stage == "survey":
        return name == "manifest.json" or bool(re.fullmatch(r"survey/resets/[0-9]+\.json", name))
    if name == f"dispatch/{stage}/implementation.json":
        return True
    job = rf"{stage}/{task}/[0-9]{{4}}/(?:{'|'.join(ROLES[stage])})"
    if re.fullmatch(rf"dispatch/{job}/batch-[0-9]{{3}}/(?:intent|complete|[0-9]+)\.json", name):
        return True
    item = r"panel\.json" if stage == "test" else r"(?:request|response|decision)\.json|program\.py"
    return bool(re.fullmatch(rf"{job}/(?:[0-9]+\.json|{item})", name))


def paths(root, stage, *, schema=None):
    schema = schema or RECOVERY
    if stage == schema.stages[0]:
        yield "manifest.json"
    for base in (root / stage, root / "dispatch" / stage):
        require(
            not base.is_symlink() and base.resolve() == root.resolve() / base.relative_to(root),
            "journal path",
        )
        for path in base.rglob("*"):
            require(not path.is_symlink(), "linked journal record")
            if path.is_dir() or path.suffix == ".tmp":
                continue
            name = path.relative_to(root).as_posix()
            require(path.is_file() and schema.allowed(stage, name), "journal record " + name)
            yield name


def binding(stage, receipts):
    receipt = logs.read(receipts / p.receipt(stage).name)
    survey = logs.read(receipts / p.receipt("survey").name)
    require(
        receipt["stage"] == stage
        and receipt["study"] == survey["study"]
        and not receipt["seal"]["pending"]
        and logs.digest(receipt["data"]) == receipt["seal"]["summary"],
        "stage receipt",
    )
    demo = receipt["study"] == "recovery-rehearsal"
    require(receipt["study"] == p.ID or (demo and receipts.resolve() != p.HERE), "study name")
    return {
        "schema": 1,
        "study": receipt["study"],
        "stage": stage,
        "registration": None if demo else logs.digest(logs.read(p.LOCK)),
        "manifest": survey["previous"],
        "seal": logs.digest(receipt["seal"]),
        "receipt": logs.digest(receipt),
    }


@dataclass(frozen=True)
class ArchiveSchema:
    """Share the tar reader while keeping each study's accepted files and seals separate."""

    stages: tuple[str, ...]
    allowed: Callable[[str, str], bool]
    binding: Callable[[str, Path], dict]


RECOVERY = ArchiveSchema(p.STAGES, allowed, binding)


def pack(stage, *, root=p.ROOT, directory=DIRECTORY, receipts=p.HERE, schema=RECOVERY):
    """Write a stage index last. Do not mix existing or in-progress parts."""
    require(stage in schema.stages, "known stage")
    identity = schema.binding(stage, receipts)
    require(not directory.is_symlink(), "archive path")
    directory.mkdir(exist_ok=True, parents=True)
    require(
        not list(directory.glob(stage + "-*")) and not (directory / f"{stage}.json").exists(),
        "new stage archive",
    )
    for path, key in [(root / "manifest.json", "manifest"), (root / stage / "seal.json", "seal")]:
        require(not path.is_symlink() and logs.digest(logs.read(path)) == identity[key], key)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp = Path(tmp)
        batch, parts, size = [], [], 0
        for name in sorted(paths(root, stage, schema=schema), key=bundle._key):
            size += (root / name).stat().st_size
            batch.append(name)
            if size >= bundle.BATCH:
                bundle._write(root, stage, tmp, batch, parts)
                batch, size = [], 0
        if batch:
            bundle._write(root, stage, tmp, batch, parts)
        index = f"{stage}.json"
        logs.write(tmp / index, {**identity, "parts": parts})
        for name in [r["name"] for r in parts] + [index]:
            with (tmp / name).open("rb") as src, (directory / name).open("xb") as dst:
                while data := src.read(1024**2):
                    dst.write(data)
    return bundle._totals(parts)


def _members(directory, stage, part, seen, out, against, required, schema):
    path = directory / part["name"]
    require(
        not path.is_symlink()
        and path.is_file()
        and 0 < path.stat().st_size == part["compressed"] <= bundle.MAX_PART
        and bundle._digest(path) == part["sha256"],
        "archive part " + path.name,
    )
    size = 0
    chain = hashlib.sha256()
    count = 0
    with tarfile.open(path, mode="r|xz") as stream:
        for info in stream:
            name = info.name
            require(
                info.type == tarfile.REGTYPE
                and 0 < info.size <= bundle.MAX_FILE
                and schema.allowed(stage, name)
                and name not in seen
                and len(seen) < bundle.MAX_FILES,
                "archive member " + name,
            )
            count += 1
            size += info.size
            require(count <= part["files"] and size <= part["bytes"], "archive bounds")
            data = stream.extractfile(info).read()
            bundle._bind(chain, name, data)
            if name in required:
                item = json.loads(data)
                require(item.pop("checksum", None) == logs.digest(item) == required[name], name)
            if against:
                source = against / name
                require(
                    not source.is_symlink()
                    and source.resolve() == against.resolve() / name
                    and source.read_bytes() == data,
                    "local record " + name,
                )
            if out:
                dest = out / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as f:
                    f.write(data)
            seen.add(name)
    require(
        count == part["files"]
        and size == part["bytes"]
        and chain.hexdigest() == part["content_sha256"],
        "archive contents",
    )


def verify(
    *, directory=DIRECTORY, stages=None, receipts=p.HERE, against=None, _out=None, schema=RECOVERY
):
    """Bind the byte stream to the published receipts. Audit the restored decisions separately."""
    require(not directory.is_symlink() and directory.is_dir(), "archive directory")
    totals, size = {}, 0
    for stage in schema.stages if stages is None else stages:
        require(stage in schema.stages, "known stage")
        identity = schema.binding(stage, receipts)
        path = directory / f"{stage}.json"
        require(not path.is_symlink() and path.stat().st_size <= bundle.MAX_FILE, "archive index")
        index = logs.read(path)
        parts = index.pop("parts")
        require(index == identity and parts, "archive identity")
        expected = [f"{stage}-{i + 1:03d}.tar.xz" for i in range(len(parts))]
        require(
            [part["name"] for part in parts] == expected
            and {p.name for p in directory.glob(f"{stage}-*")} == set(expected),
            "archive parts",
        )
        required = {f"{stage}/seal.json": identity["seal"]}
        if stage == schema.stages[0]:
            required["manifest.json"] = identity["manifest"]
        seen = set()
        for part in parts:
            size += part["bytes"]
            require(part["bytes"] > 0 and size <= bundle.MAX_RAW, "archive size")
            _members(directory, stage, part, seen, _out, against, required, schema)
        require(required.keys() <= seen, "stage seal coverage")
        if against:
            require(seen == set(paths(against, stage, schema=schema)), "journal coverage")
        totals[stage] = bundle._totals(parts)
    return totals


def restore(destination, *, directory=DIRECTORY, receipts=p.HERE, schema=RECOVERY):
    """Only materialize regular files in a private staging tree, then publish the whole tree."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Use a fresh destination")
    destination.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "journal"
        totals = verify(directory=directory, receipts=receipts, _out=staged, schema=schema)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("The destination already exists")
        staged.rename(destination)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("pack").add_argument("stage", choices=p.STAGES)
    check = commands.add_parser("verify")
    check.add_argument("--against", type=Path)
    check.add_argument("--stage", choices=p.STAGES)
    commands.add_parser("restore").add_argument("destination", type=Path, nargs="?", default=p.ROOT)
    args = parser.parse_args()
    if args.action == "pack":
        counts = pack(args.stage)
    elif args.action == "verify":
        counts = verify(stages=[args.stage] if args.stage else p.STAGES, against=args.against)
    else:
        counts = restore(args.destination)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
