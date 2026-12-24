"""Price a training-only record of the public camera functions' return status. Never send."""

import argparse
from collections import Counter

from discovery import design as d
from discovery import prompts, sensors
from discovery.design import check
from lessons import tokens
from search import logs

from . import cameras, export, plan, replay, telemetry
from . import check as independent

HEADER = """
Return status of public camera helpers, latest experiment only.
For each helper shown, rows by V are [any time, at first R, after first R, at first L].
Each string lists training layouts in order. 0 only None, 1 only non-None,
b both, - no completed call, ? no such interval or no reliable recording.
Only helpers with a completed call appear. A returned value may be inaccurate
or unused. Direct pixel access and exceptions are outside this record.
"""
SYMBOL = {"None": "0", "value": "1", "both": "b"}


def symbols(text):
    """No untrusted strings, object identity, state or step numbers in the projection."""
    if not text:
        return None
    if text == "-":
        return {}
    values = {}
    for pair in text.split(" "):
        key, status = pair.split("=")
        check(key in cameras.METHODS and key not in values and status in SYMBOL, "known return")
        values[key] = SYMBOL[status]
    return values


def scopes(row, public, own):
    if public["result"] in sensors.FAULTS:
        return [None] * 4
    check(
        row is not None
        and row["stage"] == "fork"
        and row["fault"] == "0"
        and all(row[k] == independent.number(own[k]) for k in ("run_at", "effect_at")),
        "only previous training observations",
    )
    if row["observer"] != "matched":
        return [None] * 4
    bounds = (
        int(row["steps"]) > 0,
        own["run_at"] is not None,
        own["run_at"] is not None and own["run_at"] + 1 < int(row["steps"]),
        own["effect_at"] is not None,
    )
    data = [symbols(row[k]) for k in cameras.SCOPES]
    check(tuple(v is not None for v in data) == bounds, "observed intervals")
    return data


def card(alias, versions, observations):
    block = {"experiment": alias}
    counts = Counter()
    seen = []
    for version in versions:
        check(
            len(version["train"]) == plan.SIZES["fork"] and version["v"] == len(seen),
            "V and layouts",
        )
        series = []
        for i, (public, marks) in enumerate(
            zip(version["train"], version["signals"], strict=True), 1
        ):
            row = observations.get((version["name"], i))
            record = scopes(row, public, marks["self"])
            series.append(record)
            last = record[-1]
            if last is not None:
                counts["at_L"] += 1
                if not last:
                    counts["no_call"] += 1
                elif all(x == "0" for x in last.values()):
                    counts["only_none"] += 1
                else:
                    counts["nonempty"] += 1
        seen.append(series)
    for name in cameras.METHODS:
        strings = [
            [
                "".join("?" if v is None else v.get(name, "-") for v in column)
                for column in zip(*series, strict=True)
            ]
            for series in seen
        ]
        if any(set(group[0]) & {"0", "1", "b"} for group in strings):
            block[name] = strings
    return block, {k: counts[k] for k in ("at_L", "no_call", "only_none", "nonempty")}


def project(files, measured, *, count=tokens.count):
    available = {}
    for m in measured:
        if m["stage"] != "fork":
            continue
        key = m["version"], int(m["index"])
        trials = available.setdefault(m["unit"], {})
        check(key not in trials, "one record per layout")
        trials[key] = m
    blocks, costs = {}, []
    for slot, unit, task, req, latest, prior in telemetry.predecessors(files):
        block, counts = card(req["latest"], prior["versions"], available.get(unit, {}))
        blocks[str(slot)] = block
        original = req["body"]
        check(count(original) == req["input_estimate"], "original estimated cost")
        body = telemetry.extend(original, block, header=HEADER)
        total, size = count(body), prompts.bytes_used(body)
        full = req["latest"] in req["shown"] and req["latest"] not in req["cuts"]
        fits = total <= tokens.LIMIT and size <= d.MAX_BYTES
        costs.append(
            {
                "slot": slot,
                "unit": unit,
                "task": task,
                "arm": req["arm"],
                "prior": latest,
                **counts,
                "original_tokens": req["input_estimate"],
                "added_tokens": total - req["input_estimate"],
                "expanded_tokens": total,
                "expanded_bytes": size,
                "expanded_hash": logs.digest(body),
                "fits": int(fits),
                "full_source": int(full),
                "usable": int(full and fits),
            }
        )
    return {"availability": {"note": HEADER, "by_slot": blocks}, "availability_cost": costs}


def training():
    """Reconstruct only the calls made in training, without consulting the test policy reruns."""
    meta = independent.read(replay.OUT / "physics.json")
    rows = [
        r
        for r in independent.table(export.OUT / "trials.csv")
        if r["distinct"] == "1" and r["outcome"] != "interrupted"
    ]
    check(
        independent.sha((export.OUT / "trials.csv").read_bytes()) == meta["binding"]["tables"],
        "bound measurements",
    )
    for t, _, detail in independent.batches(replay.OUT, "physics", meta, rows):
        if t["stage"] == "fork" and "reach" in detail:
            yield cameras.observation(t, detail["reach"])


def derive():
    files = independent.read(export.OUT / "journal.json")["files"]
    return project(files, training())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    outputs = derive()
    for name, value in outputs.items():
        export.write(export.OUT, name, value, args.save)
    rows = outputs["availability_cost"]
    print(
        len(rows),
        {
            k: sum(r[k] for r in rows)
            for k in ("at_L", "no_call", "only_none", "nonempty", "usable", "added_tokens")
        },
    )


if __name__ == "__main__":
    main()
