"""Pack or restore an exact stage. Read only the registered files and treat programs as data."""

import argparse
import re
import tempfile
from pathlib import Path

from discovery import collect
from discovery.design import check
from recovery import evidence as archive
from report import bundle
from search import logs

from . import dataset, plan, study

DIRECTORY = plan.HERE / "evidence"


def fixed(phase):
    check(phase in plan.PHASES, "known archive phase")
    paths = {p.name for p in plan.documents(phase)}
    if phase == "fork":
        paths.add("manifest.json")
        for slot in logs.read(plan.LOCK)["design"]["ledger"]:
            paths.update(f"{slot}/{part}.json" for part in ("request", "response"))
    for name, u in dataset.units().items():
        paths.update(f"{name}/{phase}/{u['task']}/{kind}.json" for kind in ("seal", "timing"))
        paths.update(f"{name}/frames/{u['task']}/starts/{seed}.bin" for seed in u["panels"][phase])
    return paths


def allowed(phase, name, paths):
    if phase not in plan.PHASES:
        return False
    if name in paths:
        return True
    return bool(
        re.fullmatch(
            rf"case-(?:0[1-9]|10)/repeat-0[1-5]/{phase}/(?:assembly|peg)/episodes/"
            r"[0-9]{1,10}/[a-f0-9]{64}\.json",
            name,
        )
    )


def inventory(root, phase):
    paths = fixed(phase)
    for name, u in dataset.units().items():
        rows = dataset.read(root, name, u, "fork")["data"]["rows"]
        seal = dataset.read(root, name, u, phase)
        policies = {v["policy"] for _, v in dataset.bound(seal, rows).values()}
        seeds = u["panels"][phase]
        check(len(seeds) * len(policies) == seal["summary"]["distinct"], "unique physical runs")
        folder = root / name / phase / u["task"]
        for seed in seeds:
            for policy in policies:
                paths.add(collect.path_for(folder, policy, seed).relative_to(root).as_posix())
    return paths


def identity(phase):
    check(phase in plan.PHASES, "known archive")
    return {
        "study": plan.ID,
        "phase": phase,
        "registration": logs.digest(logs.read(plan.LOCK)),
        "receipt": logs.digest(logs.read(plan.documents(phase)[0])),
    }


def verify(phase, directory=DIRECTORY, *, out=None, against=None):
    signature = identity(phase)
    index = directory / f"{phase}.json"
    check(
        not directory.is_symlink()
        and not index.is_symlink()
        and index.stat().st_size <= bundle.MAX_FILE,
        "archive index",
    )
    meta = logs.read(index)
    parts = meta.pop("parts")
    expected = [f"{phase}-{i + 1:03d}.tar.xz" for i in range(len(parts))]
    check(
        meta == signature
        and parts
        and [p["name"] for p in parts] == expected
        and {p.name for p in directory.glob(phase + "-*")} == set(expected),
        "archive shards",
    )
    paths = fixed(phase)
    schema = archive.ArchiveSchema(plan.PHASES, lambda s, n: allowed(s, n, paths), identity)
    pins = {f.name: logs.digest(logs.read(f)) for f in plan.documents(phase)}
    seen = set()
    size = 0
    for part in parts:
        size += part["bytes"]
        check(0 < part["bytes"] and size <= bundle.MAX_RAW, "archive limit")
        archive._members(directory, phase, part, seen, out, against, pins, schema)
    check(paths <= seen, "complete records")
    for root in (out, against):
        if root:
            check(seen == inventory(root, phase), "complete schedule")
            dataset.chain(root, phase)
    return bundle._totals(parts)


def pack(phase, root=plan.ROOT, directory=DIRECTORY):
    plan.history(phase)
    dataset.chain(root, phase)
    study.execute(root, through=phase)
    directory.mkdir(exist_ok=True, parents=True)
    index = f"{phase}.json"
    check(
        not directory.is_symlink()
        and not (directory / index).exists()
        and not list(directory.glob(phase + "-*")),
        "fresh archive",
    )
    fixed_files = fixed(phase)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp = Path(tmp)
        batch, parts, size = [], [], 0
        for name in sorted(inventory(root, phase)):
            path = root / name
            check(
                allowed(phase, name, fixed_files)
                and path.is_file()
                and path.resolve() == root.resolve() / name,
                "registered files only",
            )
            size += path.stat().st_size
            batch.append(name)
            if size >= 128 * 1024**2:
                bundle._write(root, phase, tmp, batch, parts)
                print(phase, len(parts), "shards ready", flush=True)
                batch, size = [], 0
        if batch:
            bundle._write(root, phase, tmp, batch, parts)
        logs.write(tmp / index, {**identity(phase), "parts": parts})
        result = verify(phase, tmp, against=root)
        for name in [p["name"] for p in parts] + [index]:
            with (directory / name).open("xb") as file:
                file.write((tmp / name).read_bytes())
        return result


def restore(dest, through="test", directory=DIRECTORY):
    check(through in plan.PHASES, "restore through known stage")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Use a new directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "study"
        for phase in plan.PHASES[: plan.PHASES.index(through) + 1]:
            verify(phase, directory, out=folder)
        check(not dest.exists() and not dest.is_symlink(), "unused destination")
        folder.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_mutually_exclusive_group(required=True)
    cmd.add_argument("--pack", choices=plan.PHASES)
    cmd.add_argument("--verify", choices=(*plan.PHASES, "all"))
    cmd.add_argument("--restore", type=Path)
    parser.add_argument("--through", choices=plan.PHASES, default="test")
    args = parser.parse_args()
    if args.pack:
        print(pack(args.pack))
    elif args.restore:
        restore(args.restore, args.through)
        print("Restored", args.restore)
    else:
        for phase in plan.PHASES if args.verify == "all" else (args.verify,):
            print(phase, verify(phase))


if __name__ == "__main__":
    main()
