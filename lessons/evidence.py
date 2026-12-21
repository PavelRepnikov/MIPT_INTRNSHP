"""Package the three target searches and their shared editorial phase as bounded data files."""

import argparse
import re
import tempfile
from pathlib import Path

from discovery import collect
from discovery.design import check
from recovery import evidence
from report import bundle
from search import logs

from . import journal, plan, study

DIRECTORY = plan.HERE / "evidence"
PHASES = ("fork", "validation", "test")
REPEAT = r"search/repeat-0[1-3]"
TASK = r"(?:peg|assembly)"


def required(stage, design):
    check(stage in PHASES, "known package")
    names = {f"search/{stage}.json"}
    if stage == "fork":
        check(design["ledger"] == list(plan.slots(plan.orders())), "registered paths")
        names.update(("manifest.json", "memory.json", "search/manifest.json"))
        for slot in design["ledger"]:
            names.update((f"{slot}/request.json", f"{slot}/response.json"))
    if stage == "test":
        names.update(("result.json", "search/summary.json"))
    for i in journal.REPEATS:
        base = f"search/repeat-{i:02d}"
        if stage == "fork":
            names.add(base + "/manifest.json")
        if stage == "test":
            names.add(base + "/summary.json")
        for group in ("prefix", "fork") if stage == "fork" else (stage,):
            for task in plan.SPEC.tasks:
                names.update(f"{base}/{group}/{task}/{kind}.json" for kind in ("seal", "timing"))
    return names


def allowed(name, stage, fixed):
    if name in fixed:
        return True
    if stage == "fork" and re.fullmatch(
        rf"{REPEAT}/returns/{TASK}-(?:prefix|report|lesson)-0[1-6]\.[0-2]\.json", name
    ):
        return True
    stages = "(?:prefix|fork)" if stage == "fork" else re.escape(stage)
    return bool(
        re.fullmatch(
            rf"{REPEAT}/(?:frames/{TASK}/starts/[0-9]{{1,10}}\.bin|"
            rf"{stages}/{TASK}/episodes/[0-9]{{1,10}}/[a-f0-9]{{64}}\.json)",
            name,
        )
    )


def inventory(root, stage):
    """Derive every episode, distinct reset and diagnostics path from the sealed assignments."""
    design = logs.read(plan.LOCK)["design"]
    names = required(stage, design)
    for i in journal.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            records = journal.proposals(base, task)
            for phase in ("prefix", "fork") if stage == "fork" else (stage,):
                seal = journal.stage(base, phase, task)
                panel = "train" if stage == "fork" else stage
                starts = design["search"]["panels"][task][panel]
                selected = None
                if phase == "test":
                    selected = set(seal["data"]["selected"].values())
                policies = set()
                for row in records.values():
                    if stage == "fork" and (phase == "prefix") != (row["arm"] == "prefix"):
                        continue
                    if stage == "fork":
                        for name in row.get("diagnostics", {}):
                            names.add(
                                (base / "returns" / (name + ".json")).relative_to(root).as_posix()
                            )
                    policies.update(
                        v["policy"]
                        for v in row["versions"]
                        if selected is None or v["name"] in selected
                    )
                check(len(policies) * len(starts) == seal["summary"]["distinct"], "unique episodes")
                for seed in starts:
                    for policy in policies:
                        path = collect.path_for(base / phase / task, policy, seed)
                        names.add(path.relative_to(root).as_posix())
                    if str(seed) in seal["summary"]["layouts"]:
                        frame = base / "frames" / task / "starts" / f"{seed}.bin"
                        names.add(frame.relative_to(root).as_posix())
    return names


def identity(stage):
    check(stage in PHASES, "known package")
    return {
        "study": plan.ID,
        "stage": stage,
        "registration": logs.digest(logs.read(plan.LOCK)),
        "receipt": logs.digest(logs.read(journal.RECEIPTS / f"{stage}.json")),
    }


def verify(stage, directory=DIRECTORY, *, out=None, against=None):
    signature = identity(stage)
    path = directory / f"{stage}.json"
    check(
        not directory.is_symlink()
        and not path.is_symlink()
        and path.stat().st_size <= bundle.MAX_FILE,
        "local archive index",
    )
    meta = logs.read(path)
    parts = meta.pop("parts")
    expected = [f"{stage}-{n + 1:03d}.tar.xz" for n in range(len(parts))]
    check(
        meta == signature
        and parts
        and [p["name"] for p in parts] == expected
        and set(expected) == {p.name for p in directory.glob(stage + "-*")},
        "known shard set",
    )
    fixed = required(stage, logs.read(plan.LOCK)["design"])
    schema = evidence.ArchiveSchema(PHASES, lambda s, n: allowed(n, s, fixed), identity)
    pins = {f"search/{stage}.json": signature["receipt"]}
    if stage == "fork":
        pins["memory.json"] = logs.digest(logs.read(journal.RECEIPTS / "memory.json"))
    size = 0
    seen = set()
    for part in parts:
        size += part["bytes"]
        check(part["bytes"] > 0 and size <= bundle.MAX_RAW, "total size")
        evidence._members(directory, stage, part, seen, out, against, pins, schema)
    check(fixed <= seen, "missing required record")
    for root in (out, against):
        if root:
            check(seen == inventory(root, stage), "exact schedule and reset coverage")
            journal.receipt(root, stage)
    return bundle._totals(parts)


def pack(stage, root=plan.ROOT, directory=DIRECTORY):
    journal.receipt(root, stage)
    study.execute(root, through=stage)
    directory.mkdir(exist_ok=True, parents=True)
    index = stage + ".json"
    check(
        not directory.is_symlink()
        and not list(directory.glob(stage + "-*"))
        and not (directory / index).exists(),
        "no existing package",
    )
    with tempfile.TemporaryDirectory(dir=directory) as work:
        tmp = Path(work)
        batch, parts, size = [], [], 0
        for name in sorted(inventory(root, stage)):
            path = root / name
            check(
                not path.is_symlink()
                and path.resolve() == root.resolve() / name
                and path.is_file(),
                "published paths only",
            )
            size += path.stat().st_size
            batch.append(name)
            if size >= 112 * 1024**2:
                bundle._write(root, stage, tmp, batch, parts)
                print(stage, len(parts), "shards ready", flush=True)
                batch, size = [], 0
        if batch:
            bundle._write(root, stage, tmp, batch, parts)
        logs.write(tmp / index, {**identity(stage), "parts": parts})
        result = verify(stage, tmp, against=root)
        for name in [part["name"] for part in parts] + [index]:
            with (directory / name).open("xb") as target:
                target.write((tmp / name).read_bytes())
        return result


def restore(dest, through="test", directory=DIRECTORY):
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Use a new directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "study"
        for stage in PHASES[: PHASES.index(through) + 1]:
            verify(stage, directory, out=folder)
        check(not dest.exists() and not dest.is_symlink(), "unused output")
        folder.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pack", choices=PHASES)
    action.add_argument("--verify", choices=(*PHASES, "all"))
    action.add_argument("--restore", type=Path)
    parser.add_argument("--through", choices=PHASES, default="test")
    args = parser.parse_args()
    if args.pack:
        print(pack(args.pack))
    elif args.restore:
        restore(args.restore, args.through)
        print("Restored", args.restore)
    else:
        for phase in PHASES if args.verify == "all" else (args.verify,):
            print(phase, verify(phase))


if __name__ == "__main__":
    main()
