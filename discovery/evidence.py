"""Pack or restore discovery journals without importing a model program."""

import argparse
import re
import tempfile
from pathlib import Path

from recovery import evidence
from report import bundle
from search import logs

from . import design as d
from . import run
from .design import check

ARCHIVE = d.HERE / "evidence"
KEY = r"(?:" + "|".join(d.TASKS) + r")"


def allowed(stage, name):
    if stage not in d.STAGES:
        return False
    if re.fullmatch(
        rf"{stage}/{KEY}/(?:(?:decisions|timing|seal)|episodes/[0-9]{{1,10}}/[a-f0-9]{{64}})\.json",
        name,
    ):
        return True
    if re.fullmatch(rf"frames/{KEY}/starts/[0-9]{{1,10}}\.bin", name):
        return True
    if re.fullmatch(r"requests/[^/]+/(?:request|response)\.json", name):
        return any(s.name == name.split("/")[1] for k in d.TASKS for s in d.slots_for(stage, k))
    return False


def identity(stage, _=None):
    check(stage in d.STAGES, "stage")
    receipt = logs.read(d.RECEIPTS[stage])
    return {
        "study": d.ID,
        "stage": stage,
        "receipt": logs.digest(receipt),
        "registration": logs.digest(logs.read(d.LOCK)),
    }


SCHEMA = evidence.ArchiveSchema(d.STAGES, allowed, identity)


def required(stage):
    seal = logs.read(d.RECEIPTS[stage])
    baseline = logs.read(d.RECEIPTS["prefix"]) if stage == "fork" else None
    files = {}
    counts = {}
    for key in d.TASKS:
        task = seal["tasks"][key]
        files[f"{stage}/{key}/decisions.json"] = task["decision_digest"]
        files[f"{stage}/{key}/timing.json"] = logs.digest(task["timing"])
        files[f"{stage}/{key}/seal.json"] = logs.digest(task)
        inherited = set(baseline["tasks"][key]["layouts"]) if baseline else set()
        for seed in set(task["layouts"]) - inherited:
            files[f"frames/{key}/starts/{seed}.bin"] = None
        counts[key] = task["distinct"]
        for slot in d.slots_for(stage, key):
            for name in ("request", "response"):
                files[f"requests/{slot.name}/{name}.json"] = None
    return files, counts


def coverage(stage, names):
    files, counts = required(stage)
    check(set(files) <= names, "all requests, decisions and starts")
    extras = names - set(files)
    check(
        all(allowed(stage, n) and "/episodes/" in n for n in extras), "only scheduled episode paths"
    )
    check(
        all(
            sum(path.startswith(f"{stage}/{key}/") for path in extras) == count
            for key, count in counts.items()
        ),
        "episode counts",
    )
    return files


def paths(root, stage):
    files, _ = required(stage)
    candidates = set(files) | {
        p.relative_to(root).as_posix() for p in (root / stage).rglob("*.json")
    }
    coverage(stage, candidates)
    for name in sorted(candidates):
        path = root / name
        check(
            allowed(stage, name)
            and path.is_file()
            and not path.is_symlink()
            and path.resolve() == root.resolve() / name,
            "trusted journal path",
        )
        yield name


def verify(stage, directory=ARCHIVE, *, out=None, against=None):
    idx = directory / f"{stage}.json"
    check(
        stage in d.STAGES
        and not directory.is_symlink()
        and not idx.is_symlink()
        and idx.stat().st_size <= bundle.MAX_FILE,
        "archive index",
    )
    meta = logs.read(idx)
    parts = meta.pop("parts")
    expected = [f"{stage}-{n + 1:03d}.tar.xz" for n in range(len(parts))]
    check(
        meta == identity(stage)
        and parts
        and [p["name"] for p in parts] == expected
        and set(expected) == {p.name for p in directory.glob(stage + "-*")},
        "archive parts",
    )
    files, _ = required(stage)
    pins = {name: v for name, v in files.items() if v}
    seen = set()
    size = 0
    for part in parts:
        size += part["bytes"]
        check(part["bytes"] > 0 and size <= bundle.MAX_RAW, "archive limit")
        evidence._members(directory, stage, part, seen, out, against, pins, SCHEMA)
    coverage(stage, seen)
    if against:
        check(seen == set(paths(against, stage)), "local journal coverage")
    return bundle._totals(parts)


def pack(stage, root=d.ROOT, directory=ARCHIVE):
    """Bind the uncompressed record stream and the archive to the public receipts."""
    run.collect_stage(stage, root)
    directory.mkdir(exist_ok=True, parents=True)
    index = stage + ".json"
    check(
        not directory.is_symlink()
        and not list(directory.glob(stage + "-*"))
        and not (directory / index).exists(),
        "fresh archive",
    )
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp = Path(tmp)
        batch, parts, size = [], [], 0
        for name in paths(root, stage):
            size += (root / name).stat().st_size
            batch.append(name)
            if size >= 112 * 1024**2:
                bundle._write(root, stage, tmp, batch, parts)
                batch, size = [], 0
        if batch:
            bundle._write(root, stage, tmp, batch, parts)
        logs.write(tmp / index, {**identity(stage), "parts": parts})
        result = verify(stage, tmp, against=root)
        for name in [p["name"] for p in parts] + [index]:
            with (directory / name).open("xb") as file:
                file.write((tmp / name).read_bytes())
    return result


def restore(dest, directory=ARCHIVE, through="test"):
    check(through in d.STAGES, "last stage")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a new directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "journals"
        for stage in d.STAGES[: d.STAGES.index(through) + 1]:
            verify(stage, directory, out=folder)
            run.collect_stage(stage, folder, history=False)
        folder.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pack", choices=d.STAGES)
    action.add_argument("--verify", choices=(*d.STAGES, "all"))
    action.add_argument("--restore", type=Path)
    parser.add_argument("--through", choices=d.STAGES, default="test")
    args = parser.parse_args()
    if args.pack:
        print(pack(args.pack))
    elif args.restore:
        restore(args.restore, through=args.through)
        print("Verified and restored", args.restore)
    else:
        for stage in d.STAGES if args.verify == "all" else (args.verify,):
            print(stage, verify(stage))


if __name__ == "__main__":
    main()
