"""Price equally sampled, differently timed copies of existing training messages offline."""

import argparse
from collections import Counter
from pathlib import Path

from discovery import design as d
from discovery import prompts, sensors
from discovery.design import check
from lessons import tokens
from search import logs

from . import around, dataset, export, plan, signals, telemetry
from . import check as independent

KEY = 2026122401
MODES = ("event", "random")
KINDS = ("L+", "L0", "R", "R0", "?", "fault")
HEADER = """
Additional training observations for the latest experiment
One row per [V,layout,kind,t,center,samples]. Times start at 0.
L+ first positive e after first R, L0 first explicit negative there
if no later positive, R first trigger with no explicit later check.
R0 checked but did not trigger, ? trigger unknown, fault failed run.
t is the marked time if defined. The observation center may differ.
Samples are [offset from center,tool z mm,full gap mm,next grip sign].
Missing values are null. These measurements do not identify an object.
"""


def random_time(unit, turn, position, steps):
    """Same control time for comparable variants on this layout, independent of the report."""
    check(steps > 0, "observed commands")
    first, last = (5, steps - 10) if steps >= 15 else (0, steps - 1)
    return first + int(logs.digest([KEY, unit, turn, position]), 16) % (last - first + 1)


def mark(report, notes):
    """Never use a padded or unavailable check as negative evidence."""
    if report["effect"] == 1:
        return "L+", report["effect_at"]
    if report["effect"] == 0:
        t = next(
            t
            for t, tag, _, e, *_ in notes["events"]
            if tag == 255 and t > report["run_at"] and e == 0
        )
        return "L0", t
    if report["run"] == 1:
        return "R", report["run_at"]
    return ("R0" if report["run"] == 0 else "?"), None


def sample(hand, actions, center, offsets):
    result = []
    for delta in offsets:
        tick = center + delta
        sign = None
        if tick < len(actions):
            g = actions[tick][-1]
            sign = int(g > 0) - int(g < 0)
        z, gap = hand[tick][2:]
        check(all(type(x) is int and abs(x) < 10000 for x in (z, gap)), "joint observations")
        result.append([delta, z, gap, sign])
    return result


def compare(unit, turn, v, position, public, expected, item):
    prefix = [v, position]
    if public["result"] in sensors.FAULTS:
        return [prefix + ["fault", None, None, []] for _ in MODES]
    check(signals.read(item) == expected, "same self-report")
    kind, tick = mark(expected, item["notes"])
    hand, actions = item["hand"], item["episode"]["actions"]
    n = len(actions)
    check(n == public["steps"] == len(hand) - 1, "training measurements")
    control = random_time(unit, turn, position, n)
    centers = (control if tick is None else tick, control)
    offsets = [i for i in around.OFFSETS if all(0 <= c + i <= n for c in centers)]
    check(0 in offsets, "observed center")
    return [prefix + [kind, tick, c, sample(hand, actions, c, offsets)] for c in centers]


def schedule(files, trials, fetch, *, count=tokens.count):
    available = {}
    for trial in trials:
        if trial["stage"] != "fork" or trial["arm"] == "anchor":
            continue
        key = trial["unit"], trial["version"], int(trial["index"])
        check(key not in available, "one training execution")
        available[key] = trial

    blocks = {}
    costs = []
    events = []
    for slot, unit, task, req, latest, prior in telemetry.predecessors(files):
        meta = {"slot": slot, "unit": unit, "task": task, "arm": req["arm"], "prior": latest}
        variants = {k: {"experiment": req["latest"], "rows": []} for k in MODES}
        blocks[str(slot)] = variants
        for v in prior["versions"]:
            check(len(v["train"]) == plan.SIZES["fork"], "training size")
            for i, (t, measures) in enumerate(zip(v["train"], v["signals"], strict=True), 1):
                trial = available[unit, v["name"], i]
                check(
                    trial["task"] == task
                    and trial["arm"] == req["arm"]
                    and trial["outcome"] == t["result"],
                    "matching history",
                )
                item = fetch(trial) if t["result"] not in sensors.FAULTS else None
                a, b = compare(unit, prior["turn"], v["v"], i, t, measures["self"], item)
                for mode, value in zip(MODES, (a, b), strict=True):
                    variants[mode]["rows"].append(value)
                _, _, kind, tick, center, observed = a
                reference = b[4]
                ref_times = [reference + x[0] for x in b[5]]
                events.append(
                    {
                        **meta,
                        "version": v["name"],
                        "index": i,
                        "kind": kind,
                        "time": tick,
                        "event": center,
                        "random": reference,
                        "observations": len(observed),
                        "control_at_mark": None if tick is None else int(tick in ref_times),
                        "different": int(a != b),
                    }
                )

        original = req["body"]
        check(count(original) == req["input_estimate"], "same original token count")
        record = {
            **meta,
            "input_tokens": req["input_estimate"],
            "full_source": int(req["latest"] in req["shown"] and req["latest"] not in req["cuts"]),
        }
        for mode, block in variants.items():
            body = telemetry.extend(original, block, header=HEADER)
            used, size = count(body), prompts.bytes_used(body)
            record.update(
                {
                    mode + "_tokens": used,
                    mode + "_bytes": size,
                    mode + "_hash": logs.digest(body),
                    mode + "_fits": int(used <= tokens.LIMIT and size <= d.MAX_BYTES),
                }
            )
        record.update(
            changed=int(record["event_hash"] != record["random_hash"]),
            usable=record["event_fits"] * record["random_fits"] * record["full_source"],
        )
        costs.append(record)
    return {
        "intervals": {"note": HEADER, "by_slot": blocks},
        "interval_cost": costs,
        "interval_events": events,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    independent.verify()

    def fetch(t):
        # The packet identity is checked before projecting the few public fields we need.
        original = independent.read(dataset.path_for(args.root, t))
        check(t["record"] == independent.digest(original), "stored training record")
        return original["result"]

    values = schedule(
        independent.read(export.OUT / "journal.json")["files"],
        independent.table(export.OUT / "trials.csv"),
        fetch,
    )
    for name, value in values.items():
        export.write(export.OUT, name, value, args.save)
    rows = values["interval_events"]
    check({r["kind"] for r in rows} <= set(KINDS), "known event kinds")
    print(
        "Occurrences",
        len(rows),
        "distinct",
        len({(r["unit"], r["version"], r["index"]) for r in rows}),
    )
    print("Kinds", dict(Counter(r["kind"] for r in rows)))
    costs = values["interval_cost"]
    print(
        "Messages",
        len(costs),
        "usable",
        sum(r["usable"] for r in costs),
        "changed",
        sum(r["changed"] for r in costs),
    )


if __name__ == "__main__":
    main()
