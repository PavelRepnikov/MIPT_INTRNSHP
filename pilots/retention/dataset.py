"""Read the registered units after collection. Dataset methods never request a simulation."""

from discovery import collect, evolution
from discovery.design import check
from search import logs

from . import plan


def read(root, path, unit, phase):
    return logs.read(root / path / phase / unit["task"] / "seal.json")


def units():
    d = logs.read(plan.LOCK)["design"]
    return {path: d["units"][path] for path in d["order"]}


def versions(rows):
    return {v["name"]: (r, v) for r, v in evolution.variants(rows.values())}


def bound(seal, rows):
    """Enumerate assignments in original order including any cache hits."""
    phase = seal["phase"]
    names = versions(dict(sorted(rows.items())))
    if phase == "test":
        use = set(seal["data"]["scores"])
        check(use <= set(names), "known test versions")
        return {k: names[k] for k in sorted(use)}
    if phase == "validation":
        check(names.keys() == seal["data"]["scores"].keys(), "full validation")
    return names


def path_for(root, job):
    folder = root / job["unit"] / job["stage"] / job["task"]
    return collect.path_for(folder, job["policy"], job["seed"])


def chain(root, through="test"):
    """Match all receipts to the registered history without executing an archived source."""
    check(through in plan.PHASES, "known study phase")
    lock = logs.read(plan.LOCK)
    digest = logs.digest(lock)
    check(
        logs.read(root / "manifest.json") == {"registration": digest, "design": lock["design"]},
        "frozen study design",
    )
    layouts = set()
    for phase in plan.PHASES:
        files = plan.documents(phase)
        for f in files:
            check(logs.read(f) == logs.read(root / f.name), "committed " + f.stem)
        receipt = logs.read(files[0])
        check(receipt["previous"] == digest and receipt["phase"] == phase, "stage chain")
        heads = {}
        for path, unit in units().items():
            seal = read(root, path, unit, phase)
            check(
                (seal["unit"], seal["phase"], seal["previous"]) == (path, phase, digest),
                "unit chain",
            )
            heads[path] = logs.digest(seal)
            current = seal["summary"]["layouts"]
            check(
                len(current) == len(set(current.values()))
                and not layouts.intersection(current.values()),
                "new layouts",
            )
            layouts.update(current.values())
            stamp = root / path / phase / unit["task"] / "timing.json"
            check(logs.read(stamp) == seal["timing"], "same duration")
        check(
            heads == receipt["seals"] and logs.digest(sorted(layouts)) == receipt["layouts"],
            "all units and starts",
        )
        digest = logs.digest(receipt)
        if len(files) > 1:
            decision = logs.read(files[-1])
            check(decision[phase] == digest, "committed selection or result")
            digest = logs.digest(decision)
        if phase == through:
            return digest
    raise AssertionError


def panels(root, through="test"):
    for path, unit in units().items():
        training = read(root, path, unit, "fork")
        rows = training["data"]["rows"]
        for phase in plan.PHASES:
            seal = training if phase == "fork" else read(root, path, unit, phase)
            yield path, unit, seal, rows
            if phase == through:
                break


def metadata(path, unit):
    return {"unit": path, **{k: unit[k] for k in ("task", "case", "repeat")}}


def stream(root, through="test"):
    """Yield per assignment. Keep the episode hash as key for distinct replay jobs."""
    for path, unit, seal, rows in panels(root, through):
        stage = seal["phase"]
        head = seal["previous"]
        keys = set()
        seen = 0
        for label, (row, v) in bound(seal, rows).items():
            digests = []
            trials = v["train"] if stage == "fork" else seal["data"]["scores"][label]
            for j, (seed, visible) in enumerate(zip(unit["panels"][stage], trials, strict=True), 1):
                job = {
                    **metadata(path, unit),
                    "stage": stage,
                    "version": label,
                    "arm": row["arm"],
                    "turn": row["turn"],
                    "v": v["v"],
                    "policy": v["policy"],
                    "seed": seed,
                    "index": j,
                }
                packet = logs.read(path_for(root, job))
                digest = logs.digest(packet)
                digests.append(digest)
                seen += 1
                check(
                    packet["binding"]
                    == {
                        "previous": seal["previous"],
                        "stage": stage,
                        "task": unit["task"],
                        "policy": v["policy"],
                        "seed": seed,
                        "probe": bool(stage == "fork" and row["code"]["probe"]),
                    },
                    "bound episode assignment",
                )
                item = packet["result"]
                outcome = "interrupted" if item is None else item["episode"]["outcome"]
                check(outcome == visible["result"], "public outcome")
                yield {**job, "record": digest, "distinct": digest not in keys}, row, v, item
                keys.add(digest)
            head = logs.digest([head, label, v["policy"], digests])
        summary = seal["summary"]
        check(
            (head, len(keys), seen)
            == (summary["episodes_digest"], summary["distinct"], summary["assigned"]),
            "assigned and unique trajectories",
        )
