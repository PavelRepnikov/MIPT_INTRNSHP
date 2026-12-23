"""Post-test count of paired training evidence actually sent in the very next prompt."""

import argparse
import csv
import io
import json
from collections import defaultdict
from itertools import combinations

from . import check

FIELDS = ("results", "H", "times", "own", "hand", "readings")
GROUPS = ("different_lift", "different_next", "same_next", "neither_lift")


def extract(text):
    """Read compact JSON before any free-form program sources in a saved user turn."""
    header = text.partition("\n\nSource ")[0]
    _, found, body = header.partition("\n\nLocal experiments\n")
    cards, other, tail = body.partition("\n\nOther task\n")
    check.require(found and other, "prompt cards")
    _, marker, sample = tail.partition("\n\nExamples\n")
    examples = json.loads(sample) if marker else {}
    versions = {}
    for card in json.loads(cards):
        for v in card["versions"]:
            key = v["id"]
            check.require(key not in versions, "one card per version")
            versions[key] = v
    check.require(set(examples) <= versions.keys(), "examples in local archive")
    return versions, examples


def shown(packet, name, i):
    cards, examples = packet
    card = cards[name]
    out = {k: card[k][i - 1] for k in ("results", "H", "own", "times", "dif") if k in card}
    example = examples.get(name, {}).get(str(i), {})
    out.update({k: example[k] for k in ("steps", "hand", "readings") if k in example})
    return out


def contrast(a, b):
    """A missing or invalid measurement cannot supply a positive or negative pair."""
    result = {}
    for k in FIELDS:
        x, y = a.get(k), b.get(k)
        both = x is not None and y is not None
        if k == "own":
            both = x in ("0", "1") and y in ("0", "1")
        if k in ("hand", "readings"):
            both = all(isinstance(s, list) and s for s in (x, y))
        result[k + "_paired"] = int(both)
        result[k + "_different"] = int(x != y) if both else None
    return result


def group(a, b):
    if a["lift"] != b["lift"]:
        return "different_lift"
    if a["lift"] == "0":
        return "neither_lift"
    return "different_next" if a["next"] != b["next"] else "same_next"


def common(files, unit, calls):
    check.require(len(calls) == 2, "one subsequent pair")
    prefixes = []
    for call in calls:
        req = files[f"{unit}/requests/{call['name']}/request.json"]
        message = req["body"]["messages"][1]["content"]
        prefix, tag, leader = message.rpartition("\n\nRecommended parent\n")
        check.require(
            tag and leader == call["recommended"] and check.digest(prefix) == call["context"],
            "next request identity",
        )
        prefixes.append(prefix)
    check.require(prefixes[0] == prefixes[1], "same prompt evidence")
    return extract(prefixes[0])


def validate_signal(row, body):
    code = "E" if row["fault"] == "1" else "S" if row["success"] == "1" else "M"
    check.require(body["results"] == code and body["H"] == row["H"], "public observations")
    if row["arm"] != "anchor":
        check.require(body["own"] == (row["own"] or "?"), "original flag in prompt")
    if "steps" in body:
        check.require(int(row["steps"]) == body["steps"], "same example length")
    if "times" in body:
        recorded = [int(row[k]) if row[k] else None for k in ("close", "rise", "hold")]
        check.require(body["times"] == recorded, "same signal times")


def compare(files, calls, trials):
    by_round = defaultdict(list)
    for c in calls:
        by_round[c["unit"], int(c["turn"])].append(c)
    panel = {(r["unit"], r["version"], int(r["index"])): r for r in trials if r["stage"] == "fork"}
    for (unit, turn), proposals in by_round.items():
        if turn == 3:
            continue
        after = by_round[unit, turn + 1]
        packet = common(files, unit, after)
        for c in proposals:
            if c["accepted"] != "1":
                continue
            parent = c["recommended"]
            new = [c["name"] + "." + str(v) for v in range(3)]
            for i in range(1, 7):
                views = {v: shown(packet, v, i) for v in [parent, *new]}
                for v, body in views.items():
                    validate_signal(panel[unit, v, i], body)
                comparisons = [("recommended", parent, v) for v in new]
                comparisons.extend(("variants", a, b) for a, b in combinations(new, 2))
                for source, a, b in comparisons:
                    left, right = panel[unit, a, i], panel[unit, b, i]
                    if "1" in (left["fault"], right["fault"]):
                        continue
                    check.require(left["seed"] == right["seed"], "same training layout")
                    yield {
                        "unit": unit,
                        "task": c["task"],
                        "turn": turn,
                        "slot": c["slot"],
                        "next_slots": " ".join(x["slot"] for x in after),
                        "context": after[0]["context"],
                        "source": source,
                        "first": a,
                        "second": b,
                        "index": i,
                        "seed": left["seed"],
                        "group": group(left, right),
                        "first_next": left["next"],
                        "second_next": right["next"],
                        **contrast(views[a], views[b]),
                    }


def summarize(rows, directions):
    for d in directions:
        if (d["stage"], d["rounds"]) != ("fork", "1-2"):
            continue
        unit = [r for r in rows if r["source"] == d["source"] and d["task"] in ("all", r["task"])]
        lift, both, advanced = (
            int(d[k]) for k in ("lift_different", "both_lift", "next_different")
        )
        sizes = (lift, advanced, both - advanced, int(d["valid"]) - lift - both)
        check.require(len(unit) == int(d["valid"]), "all eligible pairs")
        for key, n in zip(GROUPS, sizes, strict=True):
            block = [r for r in unit if r["group"] == key]
            check.require(len(block) == n, "same physical contrasts")
            yield {
                "source": d["source"],
                "task": d["task"],
                "group": key,
                "pairs": n,
                **{
                    f + k: sum(r[f + k] or 0 for r in block)
                    for f in FIELDS
                    for k in ("_paired", "_different")
                },
            }


def derive(folder=check.HERE / "results"):
    files = check.read(folder / "journal.json")["files"]
    rows = list(
        compare(files, check.table(folder / "calls.csv"), check.table(folder / "trials.csv"))
    )
    groups = list(summarize(rows, check.table(folder / "direction.csv")))
    check.require(len(groups) == 2 * 3 * len(GROUPS), "both sources and both tasks")
    return {"feedback": rows, "feedback_groups": groups}


def tables(data, *, save=False):
    """The offline reader can check all counts using the standard library alone."""
    for name, rows in data.items():
        path = check.HERE / "results" / (name + ".csv")
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        expected = buffer.getvalue().encode()
        if save and not path.exists():
            with path.open("xb") as file:
                file.write(expected)
        check.require(path.read_bytes() == expected, "recomputed " + name)
    return data


def verify(*, save=False):
    return tables(derive(), save=save)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check.verify()
    data = verify(save=args.save)
    print(len(data["feedback"]), "pairs in", len(data["feedback_groups"]), "groups")


if __name__ == "__main__":
    main()
