"""Verify the publication order using Git ancestry and the original bytes at each step."""

import argparse

from discovery.design import check
from study import register

from . import journal, plan


def milestones():
    return {
        "memory": ((journal.RECEIPTS / "memory.json",),),
        "fork": (
            (plan.HERE / "REPLAY_RU.md",),
            (plan.HERE / "TIES_RU.md",),
            (plan.HERE / "RUNTIME_RU.md",),
            tuple(journal.RECEIPTS / f"{n}.json" for n in ("fork", "alternatives", "runtime")),
        ),
        "validation": (
            (journal.RECEIPTS / "validation.json", journal.RECEIPTS / "choices.json"),
        ),
        "test": ((journal.RECEIPTS / "test.json", journal.RECEIPTS / "result.json"),),
    }


def precedes(a, b):
    return a != b and register.git("merge-base", a, b).decode().strip() == a


def verify(through="test"):
    lock = plan.verify()
    previous = register.publication(plan.LOCK)
    commits = {"implementation": lock["code_revision"], "registration": previous}
    for phase, groups in milestones().items():
        for group in groups:
            frozen = {register.publication(p) for p in group}
            check(len(frozen) == 1, "same publication of related decisions")
            revision = frozen.pop()
            check(precedes(previous, revision), "publication order for " + phase)
            commits[group[0].stem] = revision
            previous = revision
        if phase == through:
            return commits
    raise ValueError(through)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", choices=plan.PHASES, default="test")
    args = parser.parse_args()
    for name, revision in verify(args.through).items():
        print(f"{name:20} {revision}")


if __name__ == "__main__":
    main()
