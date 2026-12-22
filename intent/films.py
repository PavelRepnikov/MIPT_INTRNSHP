"""Choose side-by-side runs deterministically, render from physics and verify all frames."""

import argparse
from pathlib import Path

from discovery import sensors
from discovery.design import check
from lessons import films as camera

from . import check as independent
from . import evidence, plan, publish

OUT = plan.HERE / "movies"


def rows():
    return [
        {**r, **{k: int(r[k]) for k in ("repeat", "index", "seed", "steps")}}
        for r in independent.table(publish.OUT / "trials.csv")
    ]


def motion_pair(panel, case):
    """Choose one layout closest to the mean shift, preferring informative missing events."""
    metric = case["metric"]
    candidates = []
    for index in range(plan.SPEC.train):
        key = int(case["repeat"]), case["id"], index
        a, b = [panel.get((*key, v)) for v in ("0", "1")]
        if not a or not b:
            continue
        check(a["seed"] == b["seed"], "paired reset")
        if case["verdict"] == "unknown":
            missing = [m[metric] == "" for m in (a, b)]
            if not any(missing):
                continue
            cost = sum(missing)
        elif a[metric] != "" and b[metric] != "":
            cost = abs(int(b[metric]) - int(a[metric]) - float(case["delta"]))
        else:
            continue
        candidates.append((cost, index, a, b))
    return min(candidates)[2:] if candidates else None


def choose(trials, calls, predictions, responses):
    """Before any viewing, fix the precedence and tie rules for examples."""
    examples = []
    available = [
        x for x in trials if x["record"] and x["outcome"] not in sensors.FAULTS and x["steps"] > 0
    ]
    order = {(int(r["repeat"]), r["name"]): int(r["slot"]) for r in calls}
    train = sorted(
        [t for t in available if t["stage"] in ("prefix", "fork")],
        key=lambda t: (order[t["repeat"], t["version"].split(".")[0]], t["version"], t["index"]),
    )
    panel = {
        (x["repeat"], x["version"].split(".")[0], x["index"], x["version"][-1]): x for x in train
    }

    def add(kind, a, b, *, same=True):
        check(
            a["task"] == b["task"]
            and a["record"] != b["record"]
            and (a["seed"] == b["seed"]) == same,
            "distinct comparison on intended scenes",
        )
        examples.append(
            {
                "kind": kind,
                "task": a["task"],
                "same_layout": same,
                "clips": [camera.info(a), camera.info(b)],
            }
        )

    def slot(r):
        return order[int(r["repeat"]), r["id"]]

    claims = sorted(
        [x for x in predictions if x["panel"] == "train" and x["arm"] == "audit"], key=slot
    )
    for label in ("short", "met", "opposite", "flat", "unknown"):
        for item in claims:
            if item["verdict"] != label:
                continue
            found = motion_pair(panel, item)
            if found:
                add(label, *found)
                break
    for task in plan.SPEC.tasks:
        eligible = [t for t in train if t["task"] == task]
        for x in eligible:
            if x["outcome"] != "success":
                continue
            y = next(
                (
                    t
                    for t in eligible
                    if (x["version"], x["repeat"]) == (t["version"], t["repeat"])
                    and t["outcome"] != "success"
                ),
                None,
            )
            if y:
                add("training", x, y, same=False)
                break
        test = {
            (t["repeat"], t["index"], t["arm"]): t
            for t in available
            if t["stage"] == "test" and t["task"] == task
        }
        both = []
        for i in evidence.REPEATS:
            for j in range(plan.SPEC.test):
                x, y = [test.get((i, j, arm)) for arm in plan.SPEC.arms]
                if x and y and x["policy"] != y["policy"]:
                    both.append((x, y))
        # One example per observed kind of discordance. Otherwise retain a tied comparison.
        changed = False
        for direction in (("loss", True, False), ("gain", False, True)):
            kind, first, second = direction
            for x, y in both:
                if (x["outcome"] == "success") == first and (y["outcome"] == "success") == second:
                    add(kind, x, y)
                    changed = True
                    break
        if not changed and both:
            a, b = next(((x, y) for x, y in both if x["outcome"] == "success"), both[0])
            add("tie", a, b)
    for r in sorted(responses, key=slot):
        if r["previous_finger_only"] != "True" or r["current_issued_arm"] != "True":
            continue
        i = int(r["repeat"])
        found = None
        for t in train:
            if t["repeat"] != i or not t["version"].startswith(r["id"] + "."):
                continue
            if int(t["arm_steps"] or 0) <= 0:
                continue
            prev = next(
                (
                    panel[i, r["previous"], t["index"], v]
                    for v in "012"
                    if (i, r["previous"], t["index"], v) in panel
                ),
                None,
            )
            if prev:
                found = prev, t
                break
        if found:
            add("motion", *found)
            break
    return examples


def counterexamples(trials):
    """Two illustrations chosen after reading training comments, before validation.

    In both next responses the model wrote that closing never occurred. Show
    the exact same V0 program on the diagnostic layout and the first other
    training layout with a close. These examples do not estimate a frequency.
    """
    for repeat, arm in ((1, "audit"), (3, "record")):
        name = f"peg-{arm}-03.0"
        group = sorted(
            (
                t
                for t in trials
                if t["repeat"] == repeat and t["stage"] == "fork" and t["version"] == name
            ),
            key=lambda t: t["index"],
        )
        check([t["index"] for t in group] == list(range(plan.SPEC.train)), "all example starts")
        closed = [t for t in group if t["close_step"] != ""]
        a = group[0]
        check(a["close_step"] == "" and closed, "first layout misses a closing command")
        b = closed[0]
        check(
            a["seed"] != b["seed"]
            and a["record"] != b["record"]
            and a["policy"] == b["policy"]
            and all(t["outcome"] not in sensors.FAULTS and t["steps"] for t in group),
            "same controller and complete recordings",
        )
        yield {
            "kind": "counterexample",
            "task": "peg",
            "same_layout": False,
            "closed": len(closed),
            "starts": len(group),
            "clips": [camera.info(a), camera.info(b)],
        }


def validation_examples(trials, choices):
    """Illustrations chosen after the validation outcomes were known, never used for selection.

    The first peg layout with the recovered founder, the single lost peg lift,
    and first assembly placement with and without a subsequent loss. The two
    policies must be the previously committed alternatives for that exact arm.
    """
    lookup = {
        (t["repeat"], t["task"], t["version"], t["index"]): t
        for t in trials
        if t["stage"] == "validation"
    }
    selected = {(c["repeat"], c["task"], c["arm"]): c["selected"] for c in choices}
    for repeat, task, arm, index, kind, side, flag in (
        (2, "peg", "audit", 0, "founder", 1, "entered"),
        (1, "peg", "audit", 11, "lost_lift", 0, "lifted"),
        (1, "assembly", "record", 0, "seat", 1, "first_piece_assembled"),
        (1, "assembly", "record", 4, "displaced", 1, "lost_insert"),
    ):
        decision = selected[repeat, task, arm]
        a, b = (lookup[repeat, task, decision[rule], index] for rule in ("native", "hold"))
        keys = [{event.split("=")[0] for event in t["milestones"].split()} for t in (a, b)]
        lift = "lifted" if task == "peg" else "piece_1_lifted"
        check(
            a["seed"] == b["seed"]
            and a["record"] != b["record"]
            and a["policy"] != b["policy"]
            and all(t["steps"] and t["outcome"] not in sensors.FAULTS for t in (a, b))
            and flag in keys[side]
            and lift in keys[side]
            and lift not in keys[1 - side]
            and (kind != "seat" or "lost_insert" not in keys[1]),
            "recorded selection illustration",
        )
        yield {
            "kind": kind,
            "task": task,
            "same_layout": True,
            "branch": arm,
            "clips": [camera.info(a), camera.info(b)],
        }


def progress_examples(trials):
    """First complete pair reaching a late test event. Chosen after the test was closed."""
    pairs = {}
    for t in trials:
        if t["stage"] == "test":
            pairs.setdefault((t["repeat"], t["task"], t["index"]), {})[t["arm"]] = t
    for target in plan.SPEC.tasks:
        for (_, task, _), both in sorted(pairs.items()):
            if target != task or set(both) != set(plan.SPEC.arms):
                continue
            clips = [both[arm] for arm in plan.SPEC.arms]
            if any(not t["steps"] or t["outcome"] in sensors.FAULTS for t in clips):
                continue
            for side, t in enumerate(clips):
                flags = {
                    name: int(at) for name, at in (f.split("=") for f in t["milestones"].split())
                }
                start = independent.checkpoint(target, flags)
                if start and (task == "assembly" or flags.get("entered", 0) > start):
                    check(
                        clips[0]["seed"] == clips[1]["seed"]
                        and clips[0]["policy"] != clips[1]["policy"],
                        "different selected policies on the same scene",
                    )
                    yield {
                        "kind": "opening" if task == "peg" else "cap",
                        "task": task,
                        "same_layout": True,
                        "side": side,
                        "frame": flags["entered"] if task == "peg" else start,
                        "clips": [camera.info(c) for c in clips],
                    }
                    break
            else:
                continue
            break


def retry_examples(trials):
    """Post hoc. Show every changed action stream for the two equal-height alternatives."""
    scope = {
        (t["stage"], t["index"], t["version"][-1]): t
        for t in trials
        if t["stage"] in ("fork", "validation")
        and t["repeat"] == 2
        and t["version"] in ("assembly-audit-06.1", "assembly-audit-06.2")
    }
    for stage, n in (("fork", plan.SPEC.train), ("validation", plan.SPEC.validation)):
        for i in range(n):
            ordinary, retry = (scope[stage, i, v] for v in ("2", "1"))
            check(
                ordinary["seed"] == retry["seed"]
                and all(
                    t["steps"] and t["outcome"] not in sensors.FAULTS for t in (ordinary, retry)
                ),
                "matched attempt with and without verification",
            )
            if ordinary["motion_sha256"] == retry["motion_sha256"]:
                continue
            check(
                ordinary["close_runs"] == "2" and retry["close_runs"] == "3",
                "one additional closing run",
            )
            yield {
                "kind": "retry",
                "task": "assembly",
                "same_layout": True,
                "clips": [camera.info(ordinary), camera.info(retry)],
            }


def schedule():
    independent.verify()
    sample = rows()
    primary = choose(
        sample,
        *(
            independent.table(publish.OUT / (name + ".csv"))
            for name in ("calls", "forecasts", "responses")
        ),
    )
    decisions = independent.read(plan.RECEIPTS / "signals.json")["choices"]
    return [
        *primary,
        *counterexamples(sample),
        *validation_examples(sample, decisions),
        *progress_examples(sample),
        *retry_examples(sample),
    ]


def receipt(root):
    return evidence.chain(root, "test")


def verify(root, dest=OUT):
    return camera.verify(root, dest, schedule(), receipt=receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--make", action="store_true")
    args = parser.parse_args()
    groups = schedule()
    if args.make:
        plan.history("test")
        camera.create(args.root, args.output, groups, receipt=receipt, tasks=plan.SPEC.tasks)
    dataset = camera.verify(args.root, args.output, groups, receipt=receipt)
    print(
        len(groups),
        "pairs",
        len(dataset["movies"]),
        "videos",
        sum(m["steps"] for m in dataset["movies"]),
        "commands",
    )


if __name__ == "__main__":
    main()
