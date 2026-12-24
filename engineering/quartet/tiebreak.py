"""An exploratory, frozen tie check restricted to the original founder assignments."""

import argparse
from pathlib import Path

import numpy as np

from search import logs
from study import register
from wrist import protocol as pilot

from . import decisions, metrics, protocol, runner

PLAN = protocol.HERE / "ties/PLAN.md"
LOCK = PLAN.parent / "decisions.json"


def tie(scores, search, bits):
    _, top = decisions.winners(scores, bits)
    best = max(search[i] for i in top)
    new = [i for i in top if search[i] == best]
    return [decisions.UNITS // len(new) if i in new else 0 for i in range(8)]


def derive(selection, searches):
    groups = []
    for group in selection["groups"]:
        scores = group["scores"]
        rule = group["methods"]["rule"]
        old = rule["deployed"]
        values = []
        for i, key in enumerate(group["jobs"]):
            chosen = selection["receipt"]["programs"][key]
            if chosen["policy"] is None:
                values.append(-1)
            else:
                (point,) = [
                    c for c in searches[key]["curve"] if c["checkpoint"] == chosen["checkpoint"]
                ]
                if any(point[k] != v for k, v in chosen.items()):
                    raise ValueError("Unexpected checkpoint")
                values.append(point["wins"])
            if (values[-1] == -1) != (scores[i] == -1):
                raise ValueError("Missing validation or search leader")
        (bits,) = rule["assignments"]
        updated = tie(scores, values, bits)
        groups.append(
            {
                "group": group["group"],
                "jobs": group["jobs"],
                "validation": scores,
                "search": values,
                "uniform": old,
                "tiebreak": updated,
            }
        )
    return {"selection": logs.digest(selection), "groups": groups}


def record(data):
    result = derive(data["selection"], data["search"])
    plan = register.publication(PLAN)
    code = register.publication(Path(__file__).resolve())
    selection = register.publication(protocol.SELECTION)
    if logs.read(protocol.SELECTION) != data["selection"]:
        raise ValueError("Commit the registered selection first")
    for start in (plan, code):
        register.git(
            "merge-base", "--is-ancestor", register.publication(protocol.LOCK), start + "^"
        )
        register.git("merge-base", "--is-ancestor", start, selection + "^")
    return {**result, "plan_commit": plan, "code_commit": code, "selection_commit": selection}


def freeze():
    pilot.require_clean()
    if LOCK.exists() or (protocol.ROOT / "test").exists():
        raise ValueError("Freeze the tie check once, before assessment")
    choice = record(runner.run("validation", audit=True))
    with logs.locked(protocol.ROOT):
        if LOCK.exists() or (protocol.ROOT / "test").exists():
            raise ValueError("Collection advanced")
        logs.write(LOCK, choice)


def verify(data):
    expected = record(data)
    protocol.commitment(LOCK, expected, expected["selection_commit"])
    return expected


def analyze(choices, test):
    groups = choices["groups"]
    wins = np.array(
        [
            [[r["outcome"] == "success" for r in test[j]["trials"]] for j in g["jobs"]]
            for g in groups
        ],
        dtype=int,
    )
    missing = np.array(
        [
            [sum(r["outcome"] == "interrupted" for r in test[j]["trials"]) for j in g["jobs"]]
            for g in groups
        ],
        dtype=int,
    )
    old, new = (np.array([g[k] for g in groups]) for k in ("uniform", "tiebreak"))

    def rates(w):
        return np.einsum("ij,ijk->ik", w, wins)

    a, b = rates(old), rates(new)
    contrast = metrics.estimate(
        b - a, metrics.resamples(len(groups), wins.shape[-1]), (new - old) * missing
    )
    return {
        "uniform_percent": float(a.mean() * 100 / decisions.UNITS),
        "tiebreak_percent": float(b.mean() * 100 / decisions.UNITS),
        "ties": int(((old > 0).sum(axis=1) > 1).sum()),
        "changed": int(np.any(old != new, axis=1).sum()),
        "contrast": contrast,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
        print("Commit quartet/ties/decisions.json before assessment.")
    else:
        verify(runner.run("validation", audit=True))
        print("Verified tie decisions.")


if __name__ == "__main__":
    main()
