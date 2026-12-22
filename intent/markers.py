"""Freeze auxiliary tie decisions from training commands, joint-derived measures and scores."""

import argparse
import math
from itertools import pairwise
from pathlib import Path

from discovery import evolution, sensors
from discovery.design import check
from experiments import records
from lessons import journal
from search import logs
from study import register

from . import evidence, measure, plan

SCOPE = plan.HERE / "SIGNALS_RU.md"
RULES = ("native", "rise", "hold")


def detect(fingers, heights, gaps):
    """First qualifying command (zero based) and end observations (one based).

    After closing, a start can be any earlier observation in the same no-open
    run, at least two samples behind the end. Three-value integer windows
    [k, k+2] cover every admissible stable gap series. Key None ignores gap.
    A window persists only while every reading since its start is in range.
    """
    check(len(heights) == len(gaps) == len(fingers), "one post-command measurement")
    result = {"close": None, "rise": None, "hold": None}
    previous = {}
    closed = False
    for i, (command, z, gap) in enumerate(zip(fingers, heights, gaps, strict=True)):
        check(math.isfinite(command) and type(z) is int and type(gap) is int, "measured values")
        if command > 0:
            previous = {}
            closed = False
        elif command < 0:
            if result["close"] is None:
                result["close"] = i
            closed = True
        if not closed:
            continue
        current = {}
        for lower in (None, *range(max(5, gap - 2), min(73, gap) + 1)):
            latest, two_back, old_min = previous.get(lower, (math.inf,) * 3)
            minimum = min(two_back, old_min)
            current[lower] = (z, latest, minimum)
            field = "rise" if lower is None else "hold"
            if z - minimum > 30 and result[field] is None:
                result[field] = i + 1
        previous = current
    return result


def observe(result):
    actions, hand, outcome = measure.project(result)
    if actions is None:
        return {"status": "missing", "close": None, "rise": None, "hold": None}, outcome
    check(len(hand) == len(actions) + 1, "initial hand and one measurement per command")
    observed = detect(
        [a[6] for a in actions],
        [h[2] for h in hand[1:]],
        [h[3] for h in hand[1:]],
    )
    return {"status": "seen" if actions else "empty", **observed}, outcome


def compare(options):
    """Three final training-only decisions, with exactly the same primary scores."""
    if not options:
        return dict.fromkeys(RULES)
    best = max((x["wins"], -x["faults"]) for x in options)
    tied = [x for x in options if (x["wins"], -x["faults"]) == best]

    def rank(x, key):
        return (0 if key == "native" else x[key], x["turn"], -x["v"])

    return {k: max(tied, key=lambda x: rank(x, k))["version"] for k in RULES}


def summarize(version, samples, outcomes):
    score = evolution.score([{"result": x} for x in outcomes])
    check(len(samples) == score["n"] == plan.SPEC.train, "full training panel")
    usable = [x for x, y in zip(samples, outcomes, strict=True) if y not in sensors.FAULTS]
    name, v = version.split(".")
    return {
        "version": version,
        "turn": int(name.split("-")[-1]),
        "v": int(v),
        "wins": score["success"],
        "faults": score["fault"],
        **{k: sum(x[k] is not None for x in usable) for k in RULES[1:]},
    }


def training(base, task):
    seeds = logs.read(base / "manifest.json")["panels"][task]["train"]
    rows = journal.proposals(base, task)
    observations = {}
    summaries = {}
    for row, variant in evolution.variants(rows.values()):
        stage = "prefix" if row["arm"] == "prefix" else "fork"
        policy = variant["policy"]
        group, outcomes = [], []
        for seed, item in zip(seeds, variant["train"], strict=True):
            packet = logs.read(journal.episode_path(base, stage, task, policy, seed))
            check(
                (packet["binding"]["policy"], packet["binding"]["seed"]) == (policy, seed),
                "training record",
            )
            info, outcome = observe(packet["result"])
            check(outcome == item["result"], "public training outcomes")
            group.append({"record": logs.digest(packet), **info})
            outcomes.append(outcome)
        name = variant["name"]
        observations[name] = group
        summaries[name] = summarize(name, group, outcomes)
    return rows, observations, summaries


def prepare(root):
    receipt = evidence.chain(root, "fork")
    choices = []
    measurements = {}
    for i in evidence.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            rows, seen, summaries = training(base, task)
            measurements[f"{i}/{task}"] = seen
            for arm in plan.SPEC.arms:
                prior = [r for r in rows.values() if r["arm"] in ("prefix", arm)]
                options = [summaries[v["name"]] for _, v in evolution.variants(prior)]
                choices_now = compare(options)
                leader = evolution.leader(prior)
                check(
                    choices_now["native"] == (leader[1]["name"] if leader else None),
                    "ordinary leader",
                )
                choices.append(
                    {
                        "repeat": i,
                        "task": task,
                        "arm": arm,
                        "selected": choices_now,
                        "options": options,
                    }
                )
    check(len(choices) == 12, "one comparison per arm, task and repeat")
    return {
        "fork": receipt,
        "code": records.file_hash(Path(__file__)),
        "plan": records.file_hash(SCOPE),
        "readings": measurements,
        "choices": choices,
    }


def saved():
    return plan.RECEIPTS / "signals.json"


def freeze(root):
    dest = saved()
    check(
        not dest.exists()
        and not dest.is_symlink()
        and not (plan.RECEIPTS / "validation.json").exists()
        and not any((journal.folder(root, i) / "validation").exists() for i in evidence.REPEATS),
        "auxiliary choices precede validation",
    )
    plan.history("fork")
    register.publication(SCOPE)
    register.publication(Path(__file__).resolve())
    logs.write(dest, prepare(root))


def order():
    stamps = plan.history("validation")
    keys = [stamps["fork"], register.publication(saved()), stamps["validation"]]
    for first, last in pairwise(keys):
        check(
            first != last and register.git("merge-base", first, last).decode().strip() == first,
            "auxiliary choices published between training and validation",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--without-git", action="store_true")
    args = parser.parse_args()
    if args.freeze:
        freeze(args.root)
    elif not args.without_git:
        order()
    data = prepare(args.root)
    check(data == logs.read(saved()), "reconstructed public markers")
    print("Final training tie checks", len(data["choices"]), logs.digest(data))


if __name__ == "__main__":
    main()
