"""Read the recorded panels with the same repeat and stage numbering as the search."""

from discovery import collect, repeats
from discovery.design import STAGES, check
from search import logs

from . import plan

RECEIPTS = plan.HERE / "receipts"
REPEATS = range(1, plan.COUNT + 1)


def folder(root, repeat):
    return root / "search" / repeats.label(repeat)


def stage(path, phase, task):
    return logs.read(path / phase / task / "seal.json")


def episode_path(path, phase, task, policy, seed):
    return collect.path_for(path / phase / task, policy, seed)


def proposals(path, task):
    data = {}
    for phase in ("prefix", "fork"):
        data.update(stage(path, phase, task)["data"]["rows"])
    return data


def receipt(root, through="test", *, published=True):
    """Follow both the overall and per-repeat decision chains without executing any source."""
    check(through in ("fork", "validation", "test"), "known endpoint")
    lock = logs.read(plan.LOCK)
    memory = logs.read(root / "memory.json")
    check(
        memory["previous"] == logs.digest(logs.read(root / "manifest.json")),
        "memory follows registration",
    )
    check(
        logs.read(root / "manifest.json") == {"registration": logs.digest(lock), **lock["design"]},
        "same global plan",
    )
    if published:
        check(memory == logs.read(RECEIPTS / "memory.json"), "published memory")
    meta = logs.read(root / "search/manifest.json")
    check(
        meta
        == {
            **lock["design"]["search"],
            "registration": logs.digest(lock),
            "memory": logs.digest(memory),
            "order": lock["design"]["order"],
        },
        "search follows memory",
    )
    heads = []
    for i in REPEATS:
        part = logs.read(folder(root, i) / "manifest.json")
        check(part == repeats.part(meta, i), "repeat identity")
        heads.append(logs.digest(part))
    head = logs.digest(meta)
    for phase in STAGES:
        for i in REPEATS:
            for task in plan.SPEC.tasks:
                record = stage(folder(root, i), phase, task)
                check(
                    (record["previous"], record["task"], record["stage"])
                    == (heads[i - 1], task, phase),
                    "order of task seals",
                )
                heads[i - 1] = logs.digest(record)
        if phase == "prefix":
            continue
        seal = logs.read(root / "search" / f"{phase}.json")
        if published:
            check(seal == logs.read(RECEIPTS / f"{phase}.json"), "published " + phase)
        expected = list(heads)
        if phase == "test":
            for i in REPEATS:
                report = logs.read(folder(root, i) / "summary.json")
                check(report["final"] == heads[i - 1], "held-out results match selections")
                expected[i - 1] = logs.digest(report)
        check(
            (seal["phase"], seal["previous"], seal["decisions"]) == (phase, head, expected),
            "group seal",
        )
        head = logs.digest(seal)
        if phase == through:
            return head
