"""Archive only registered requests, frames, trajectories, probes and decisions."""

import argparse
import re
import tempfile
from pathlib import Path

from discovery import collect, evolution, repeats
from discovery.design import STAGES, check
from lessons import journal
from recovery import evidence as archive
from report import bundle
from search import logs

from . import plan, study

DIRECTORY = plan.HERE / "evidence"
REPEATS = range(1, plan.COUNT + 1)
PREFIX = r"search/repeat-0[1-3]"
TASK = r"(?:peg|assembly)"


def stages(phase):
    check(phase in plan.PHASES, "known phase")
    return ("prefix", "fork") if phase == "fork" else (phase,)


def fixed(phase):
    paths = {f"search/{phase}.json"}
    if phase == "fork":
        paths.update(["manifest.json", "search/manifest.json"])
        for slot in plan.ledger(plan.orders()):
            paths.update(f"{slot}/{part}.json" for part in ("request", "response"))
    if phase == "test":
        paths.update(["result.json", "search/summary.json"])
    for i in REPEATS:
        base = f"search/{repeats.label(i)}"
        if phase == "fork":
            paths.add(f"{base}/manifest.json")
        if phase == "test":
            paths.add(f"{base}/summary.json")
        for stage in stages(phase):
            for task in plan.SPEC.tasks:
                paths.update(f"{base}/{stage}/{task}/{kind}.json" for kind in ("seal", "timing"))
    return paths


def allowed(phase, name, paths):
    if phase not in plan.PHASES:
        return False
    if name in paths:
        return True
    if phase == "fork" and re.fullmatch(
        rf"{PREFIX}/returns/{TASK}-(?:prefix|audit|record)-0[1-6]\.[0-2]\.json", name
    ):
        return True
    parts = "|".join(stages(phase))
    return bool(
        re.fullmatch(
            rf"{PREFIX}/(?:frames/{TASK}/starts/[0-9]{{1,10}}\.bin|"
            rf"(?:{parts})/{TASK}/episodes/[0-9]{{1,10}}/[a-f0-9]{{64}}\.json)",
            name,
        )
    )


def inventory(root, phase):
    paths = fixed(phase)
    panel = logs.read(plan.LOCK)["design"]["search"]["panels"]
    for i in REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            for stage in stages(phase):
                item = journal.stage(base, stage, task)
                detail = item["data"]
                rows = detail["rows"] if phase == "fork" else journal.proposals(base, task)
                selected = set(detail["selected"].values()) if stage == "test" else None
                policies = {
                    v["policy"]
                    for _, v in evolution.variants(rows.values())
                    if selected is None or v["name"] in selected
                }
                seeds = panel[task]["train" if phase == "fork" else phase]
                check(
                    len(seeds) * len(policies) == item["summary"]["distinct"], "exact reset panel"
                )
                if phase == "fork":
                    for row in rows.values():
                        for name in row.get("diagnostics", {}):
                            path = base / "returns" / f"{name}.json"
                            paths.add(path.relative_to(root).as_posix())
                for seed in seeds:
                    if str(seed) in item["summary"]["layouts"]:
                        path = base / "frames" / task / "starts" / f"{seed}.bin"
                        paths.add(path.relative_to(root).as_posix())
                    for policy in policies:
                        path = collect.path_for(base / stage / task, policy, seed)
                        paths.add(path.relative_to(root).as_posix())
    return paths


def chain(root, through):
    """Check all per-task seals against the committed receipts without loading any policy."""
    lock = logs.read(plan.LOCK)
    digest = logs.digest(lock)
    design = lock["design"]
    check(
        logs.read(root / "manifest.json") == {"registration": digest, **design}, "registered plan"
    )
    meta = logs.read(root / "search/manifest.json")
    check(
        meta
        == {
            **design["search"],
            "registration": digest,
            "order": design["order"],
            "source_reports": design["source_reports"],
        },
        "registered search",
    )
    heads = {}
    for i in REPEATS:
        folder = journal.folder(root, i)
        part = logs.read(folder / "manifest.json")
        check(part == repeats.part(meta, i), "repeat identity")
        heads[i] = logs.digest(part)
    previous = logs.digest(meta)
    for stage in STAGES:
        for i in REPEATS:
            folder = journal.folder(root, i)
            for task in plan.SPEC.tasks:
                seal = journal.stage(folder, stage, task)
                check(
                    (seal["stage"], seal["task"], seal["previous"]) == (stage, task, heads[i]),
                    "history per task",
                )
                heads[i] = logs.digest(seal)
        if stage == "prefix":
            continue
        for path, obj in study.publications(root, stage):
            check(obj == logs.read(path), "published decision " + path.stem)
        record = logs.read(root / "search" / f"{stage}.json")
        if stage == "test":
            for i in REPEATS:
                report = logs.read(journal.folder(root, i) / "summary.json")
                check(report["final"] == heads[i], "final sealed decisions")
                heads[i] = logs.digest(report)
            check(
                logs.digest(logs.read(root / "search/summary.json"))
                == logs.read(root / "result.json")["receipt"],
                "final outcome",
            )
        check(
            record["phase"] == stage
            and record["previous"] == previous
            and record["decisions"] == list(heads.values()),
            "stage chain",
        )
        previous = logs.digest(record)
        if stage == through:
            return previous
    raise ValueError(through)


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
    pins = {f"search/{phase}.json": signature["receipt"]}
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
            chain(root, phase)
    return bundle._totals(parts)


def pack(phase, root=plan.ROOT, directory=DIRECTORY):
    plan.history(phase)
    chain(root, phase)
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
            if size >= 112 * 1024**2:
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
