"""Audit which public hand samples accompanied the prior program's reported effect.

Price two offline additions to the exact sent prompts. No request is sent.
"""

import argparse

from discovery import design as d
from discovery import prompts, sensors
from discovery.design import check
from lessons import tokens
from search import logs

from . import check as independent
from . import export, telemetry

HEADER = """
Hand observations around the latest experiment's first L=1 on each
fault-free training layout. Rows are [V,layout,step,at -5,at 0,at +10].
Offsets refer to the step of L. Each available sample is
[tool z mm,full gap mm,next grip sign]. Missing samples or commands
are null. These are joint-based observations, not task scores.
"""
OFFSETS = (-5, 0, 10)


def training(rows):
    """Admit only three bounded, joint-based observations per training event."""
    points = {}
    for r in rows:
        if r["stage"] != "fork" or int(r["fault"]):
            continue
        offset = int(r["offset"])
        if offset not in OFFSETS:
            continue
        key = r["unit"], r["version"], int(r["index"]), int(r["step"]) - offset
        coords = [int(r["z_mm"]), int(r["gap_mm"])]
        grip = int(r["next_grip_sign"]) if r["next_grip_sign"] != "" else None
        check(all(abs(x) < 10000 for x in coords) and grip in (None, -1, 0, 1), "public sample")
        event = points.setdefault(key, {})
        check(offset not in event, "one record per offset")
        event[offset] = [*coords, grip]
    return points


def context(unit, local, prior, examples, points):
    """One row per opportunity to show a measurement to a subsequent proposal."""
    rows = []
    audit = []
    for v in prior["versions"]:
        alias = f"{local}.{v['v']}"
        for index, (t, signals) in enumerate(zip(v["train"], v["signals"], strict=True), 1):
            step = signals["self"]["effect_at"]
            if step is None or t["result"] in sensors.FAULTS:
                continue
            check(0 < step < t["steps"], "reported event within episode")
            event = points[unit, v["name"], index, step]
            check(
                set(event) == {i for i in OFFSETS if 0 <= step + i <= t["steps"]},
                "available observations only",
            )
            rows.append([v["v"], index, step, *(event.get(i) for i in OFFSETS)])
            sample = examples.get(alias, {}).get(str(index), {})
            hand = {r[0] - step: r[3:] for r in sample.get("hand", [])}
            notes = sample.get("readings")
            if not isinstance(notes, list):
                notes = []
            check(
                all(hand[i] == event[i] for i in hand.keys() & event.keys()),
                "sent hand and joint record agree",
            )
            audit.append(
                {
                    "version": v["name"],
                    "local": alias,
                    "index": index,
                    "step": step,
                    "hand": int(bool(hand)),
                    "within_five": int(any(abs(i) <= 5 for i in hand)),
                    "at_L": int(0 in hand),
                    "after_L_within_ten": int(any(1 <= i <= 10 for i in hand)),
                    "at_ten": int(10 in hand),
                    "both": int(0 in hand and 10 in hand),
                    "tag_at_L": int(any(r[:2] == [step, 255] for r in notes)),
                    "available_ten": int(10 in event),
                }
            )
    return {"experiment": local, "rows": rows}, audit


def project(files, hand, maps, *, count=tokens.count):
    points = training(hand)
    shown = []
    cost = []
    contexts = {}
    for slot, unit, task, req, latest, prior in telemetry.predecessors(files):
        card, rows = context(unit, req["latest"], prior, export.samples(req), points)
        if not rows:
            continue
        contexts[str(slot)] = card
        meta = {"slot": slot, "unit": unit, "task": task, "arm": req["arm"], "prior": latest}
        shown.extend({**meta, **row} for row in rows)
        base = req["body"]
        check(count(base) == req["input_estimate"], "same original body")
        patch = telemetry.extend(base, card, header=HEADER)
        line_map = maps[str(slot)]
        check(line_map["experiment"] == req["latest"], "corresponding line map")
        for mode, body in (("hand", patch), ("both", telemetry.extend(patch, line_map))):
            used = count(body)
            size = prompts.bytes_used(body)
            cost.append(
                {
                    **meta,
                    "mode": mode,
                    "events": len(rows),
                    "with_ten": sum(r["available_ten"] for r in rows),
                    "full_source": int(
                        req["latest"] in req["shown"] and req["latest"] not in req["cuts"]
                    ),
                    "original_tokens": req["input_estimate"],
                    "added_tokens": used - req["input_estimate"],
                    "expanded_tokens": used,
                    "expanded_bytes": size,
                    "fits": int(used <= tokens.LIMIT and size <= d.MAX_BYTES),
                    "expanded_hash": logs.digest(body),
                }
            )
    return {
        "around": {"note": HEADER, "by_slot": contexts},
        "around_delivery": shown,
        "around_cost": cost,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    maps = telemetry.derive()["maps"]
    export.write(export.OUT, "maps", maps, False)
    outputs = project(
        independent.read(export.OUT / "journal.json")["files"],
        independent.table(export.OUT / "hand_windows.csv"),
        maps["by_slot"],
    )
    for name, value in outputs.items():
        export.write(export.OUT, name, value, args.save)
    shown = outputs["around_delivery"]
    print(len(shown), "events", sum(r["both"] for r in shown), "sent with both samples")
    for mode in ("hand", "both"):
        rows = [r for r in outputs["around_cost"] if r["mode"] == mode]
        print(mode, "fits", sum(r["fits"] for r in rows), "of", len(rows), "requests")


if __name__ == "__main__":
    main()
