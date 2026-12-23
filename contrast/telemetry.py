"""Construct, but never send, a compact training-only map of executed source locations."""

import argparse
from collections import defaultdict

from discovery import design as d
from discovery import prompts, sensors
from discovery.design import check
from lessons import tokens
from retention.messages import LABEL
from search import logs

from . import check as independent
from . import export, plan, replay

HEADER = """
Independent coverage of the latest experiment
One bit per training layout, rows by V. 1 reached, 0 not reached,
? no comparable fault-free trace. log = any direct trace(255,...)
statement among sampled sites, edit = any sampled new assignment, expression, return
or side of an if relative to the base. Locations group sites with
the same pattern. Empty arrays mean no such sites in the sample.
Line numbers are examples in the source above.
Coverage alone does not establish a behavior or physical effect.
No log does not establish that the edited branch was skipped.
"""


def masks(spec, rows, measured):
    """Project only source position flags. Do not retain camera, seed or scoring fields."""
    width = len(spec["sites"])
    check(0 <= width <= 108 and width <= spec["eligible"], "sampled sites")
    values = []
    for v in rows:
        series = []
        check(len(v["train"]) == plan.SIZES["fork"], "training order")
        for i, t in enumerate(v["train"], 1):
            m = measured.get((v["name"], i))
            if t["result"] == "interrupted":
                check(m is None, "no replay of missing episode")
            else:
                check(
                    m is not None
                    and m["stage"] == "fork"
                    and m["shadow"] == spec["variants"][v["name"]],
                    "same training version",
                )
            if t["result"] in sensors.FAULTS or m["status"] != "matched" or not m["hit"]:
                series.append(None)
            else:
                present = int(m["hit"], 16) & ((1 << 108) - 1)
                check(present < 1 << width, "known measured bits")
                series.append(present)
        check(v["v"] == len(values), "ordered versions")
        values.append(series)
    return values


def pattern(values, selected):
    if not selected:
        return None
    return tuple(
        "".join("?" if x is None else str(int(bool(x & selected))) for x in series)
        for series in values
    )


def card(name, spec, values, limit=8):
    """Compress identical patterns, preserving a log and edit summary even when truncated."""
    categories = defaultdict(list)
    by_type = defaultdict(int)
    for i, site in enumerate(spec["sites"]):
        bit = 1 << i
        kind = site["kind"]
        group = "log" if kind == "trace255" else "edit"
        by_type[group] |= bit
        tag = group if kind not in ("then", "else") else kind
        categories[(tag, pattern(values, bit))].append(site["line"])

    def order(pair):
        (tag, bits), lines = pair
        known = set("".join(bits)) - {"?"}
        # Prioritize the log sites, then divergent branches before constant ones.
        return (tag != "log", len(known) != 2, tag == "edit", min(lines), tag)

    locations = []
    for (tag, bits), lines in sorted(categories.items(), key=order)[:limit]:
        locations.append([tag, sorted(set(lines))[:4], list(bits)])
    return {
        "experiment": name,
        "sampled_sites": len(spec["sites"]),
        "eligible_sites": spec["eligible"],
        "log": list(pattern(values, by_type["log"]) or []),
        "edit": list(pattern(values, by_type["edit"]) or []),
        "patterns": len(categories),
        "locations": locations,
    }


def extend(body, value, *, header=HEADER):
    system, user = body["messages"]
    prefix, label, parent = user["content"].rpartition(LABEL)
    check(label and parent, "recommendation boundary")
    content = prefix + "\n" + header + prompts.compact(value) + label + parent
    return {**body, "messages": [system, {**user, "content": content}]}


def predecessors(files):
    """Only the most recent admitted local revision, in the order of its next recipient."""
    design = files["manifest.json"]["design"]
    for slot, path in enumerate(design["ledger"], 1):
        unit, name = path.split("/requests/")
        req = files[path + "/request.json"]
        if req["latest"] in ("A", "B"):
            continue
        latest = {v: k for k, v in req["aliases"].items()}[req["latest"]]
        u = design["units"][unit]
        rows = independent.stamp(files, unit, u, "fork")["data"]["rows"]
        prior = rows[latest]
        check(
            prior["arm"] == req["arm"] and prior["turn"] < rows[name]["turn"] and prior["versions"],
            "admitted predecessor in this history",
        )
        yield slot, unit, u["task"], req, latest, prior


def project(files, specs, measurements, *, count=tokens.count):
    # The lookup crosses no histories. Neither historical outcomes of the other arm nor
    # a validation or test measurement can enter a map.
    measured = defaultdict(dict)
    for m in measurements:
        if m["stage"] == "fork":
            key = m["unit"]
            item = (m["version"], int(m["index"]))
            check(item not in measured[key], "one training replay per key")
            measured[key][item] = m
    maps = {}
    costs = []
    for slot, unit, task, req, latest, prior in predecessors(files):
        spec = specs[unit][latest]
        values = masks(spec, prior["versions"], measured[unit])
        item = card(req["latest"], spec, values)
        maps[str(slot)] = item
        original = req["body"]
        check(count(original) == req["input_estimate"], "original estimated tokens")
        expanded = extend(original, item)
        size = prompts.bytes_used(expanded)
        total = count(expanded)
        visible = req["latest"] in req["shown"] and req["latest"] not in req["cuts"]
        fits = size <= d.MAX_BYTES and total <= tokens.LIMIT
        costs.append(
            {
                "slot": slot,
                "unit": unit,
                "task": task,
                "arm": req["arm"],
                "prior": latest,
                "full_source": int(visible),
                "fits": int(fits),
                "usable": int(visible and fits),
                "original_tokens": req["input_estimate"],
                "added_tokens": total - req["input_estimate"],
                "expanded_bytes": size,
                "expanded_tokens": total,
                "expanded_hash": logs.digest(expanded),
            }
        )
    return {"maps": {"note": HEADER, "by_slot": maps}, "map_cost": costs}


def derive():
    files = independent.read(export.OUT / "journal.json")["files"]
    specs = independent.read(replay.OUT / "sites.json")
    return project(files, specs, independent.table(replay.OUT / "reach.csv"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    outputs = derive()
    for name, value in outputs.items():
        export.write(export.OUT, name, value, args.save)
    rows = outputs["map_cost"]
    print(len(rows), "eligible histories,", sum(x["usable"] for x in rows), "with room")


if __name__ == "__main__":
    main()
