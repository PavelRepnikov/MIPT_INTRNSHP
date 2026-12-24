"""Rebuild offline alternatives to the Examples block using past training data only."""

import argparse
import json
from itertools import zip_longest

from . import check, feedback

SCHEMES = ("paired", "paired_h")
OUTPUT = check.HERE / "results/paired_prompts.json"
FAMILY = check.HERE / "results/family_prompts.json"


def sample(t):
    # The same public fields, order, and truncation as the sealed search.
    value = {"steps": t["steps"]}
    if hand := t.get("hand"):
        value["hand"] = hand[:3] + hand[3:][-2:]
    if notes := t.get("readings"):
        value["readings"] = notes[:4] if isinstance(notes, list) else notes
    return value


def public_pool(rows, cards, turn):
    """Project the history onto cards actually present in this earlier request."""
    pool, parents = {}, {}
    for key in cards:
        row = rows[key[0]]
        check.require(row["turn"] <= turn, "only earlier proposals")
        version = next(v for v in row["versions"] if v["name"] == key)
        pool[key] = [sample(t) for t in version["train"]]
        if row["turn"] == turn:
            parents[key] = row["parent"]
    return pool, parents


def priority(unit, turn, scheme, cards, parents):
    check.require(scheme in SCHEMES, "paired sampling rule")
    queues = {}
    for child, parent in sorted(parents.items()):
        queue = queues.setdefault(child[0], [])
        for i in range(6):
            if any(cards[v]["results"][i] not in ("S", "M") for v in (parent, child)):
                continue
            h = sum(int(cards[v]["H"][i]) for v in (parent, child))
            order = check.digest([unit, turn, child, i + 1])
            queue.append((-h if scheme == "paired_h" else 0, order, (parent, child, i)))
    for group in zip_longest(*(sorted(q) for q in queues.values())):
        for entry in group:
            if entry is not None:
                yield entry[-1]


def size(examples):
    return sum(map(len, examples.values()))


def blocks(pairs, family):
    if family:
        pairs = list(pairs)
        candidates = set(pairs)
        visited = set()
        for parent, child, i in pairs:
            key = child[0], i
            if key in visited:
                continue
            visited.add(key)
            siblings = tuple(f"{child[0]}.{v}" for v in range(3))
            if all((parent, v, i) in candidates for v in siblings):
                yield (parent, *siblings), i
    for parent, child, i in pairs:
        yield (parent, child), i


def choose(pairs, pool, limit, fits, *, family=False):
    """Only add a complete comparison. Samples shared by several pairs cost one slot."""
    selected = {}
    for names, i in blocks(pairs, family):
        proposed = {k: v.copy() for k, v in selected.items()}
        if not all(pool[v][i].get("hand") for v in names):
            continue
        for v in names:
            proposed.setdefault(v, {})[str(i + 1)] = pool[v][i]
        if proposed != selected and size(proposed) <= limit and fits(proposed):
            selected = proposed
            if size(selected) == limit:
                break
    return selected


def replace(body, examples):
    first, user = body["messages"]
    prefix, tag, tail = user["content"].partition("\n\nExamples\n")
    _, source, suffix = tail.partition("\n\nSource ")
    check.require(tag and source, "delimited original examples")
    text = json.dumps(examples, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return {**body, "messages": [first, {**user, "content": prefix + tag + text + source + suffix}]}


def facts(bodies, counter):
    lengths = [counter(body) for body in bodies]
    check.require(len(bodies) == 2 and len(set(lengths)) == 1, "same estimated paired token count")
    return {
        "tokens": lengths[0],
        "max_bytes": max(len(json.dumps(body).encode()) for body in bodies),
        "hashes": [check.digest(body) for body in bodies],
    }


def pack(unit, turn, rows, calls, files, counter, schemes=SCHEMES):
    cards, original = feedback.common(files, unit, calls)
    pool, parents = public_pool(rows, cards, turn)
    bodies = [files[f"{unit}/requests/{c['name']}/request.json"]["body"] for c in calls]
    check.require(
        all(replace(b, original) == b for b in bodies)
        and all(
            pool[k][int(i) - 1] == t for k, items in original.items() for i, t in items.items()
        ),
        "bit-preserving substitution of historical samples",
    )
    old = facts(bodies, counter)
    check.require(
        old["tokens"] <= 24000
        and old["max_bytes"] <= 112 * 1024
        and all(old["tokens"] == int(c["input_tokens"]) for c in calls),
        "observed historic input size",
    )

    def modified(examples):
        return [replace(b, examples) for b in bodies]

    def fits(examples):
        result = facts(modified(examples), counter)
        return result["tokens"] <= old["tokens"] and result["max_bytes"] <= 112 * 1024

    info = {
        "unit": unit,
        "turn": turn,
        "slots": [int(c["slot"]) for c in calls],
        "original": {**old, "size": size(original)},
    }
    for scheme in schemes:
        family = scheme == "family"
        pairs = priority(unit, turn, "paired_h" if family else scheme, cards, parents)
        examples = choose(pairs, pool, size(original), fits, family=family)
        check.require(fits(examples), "final sample budget")
        info[scheme] = {
            **facts(modified(examples), counter),
            "size": size(examples),
            "examples": examples,
        }
    return info


def build(base=check.HERE, *, schemes=SCHEMES):
    from lessons import tokens

    source = base / "results"
    files = check.read(source / "journal.json")["files"]
    design = files["manifest.json"]["design"]
    calls = check.table(source / "calls.csv")
    records = []
    for path in design["order"]:
        unit = design["units"][path]
        rows = check.stamp(files, path, unit, "fork")["data"]["rows"]
        for turn in (1, 2):
            after = [c for c in calls if c["unit"] == path and int(c["turn"]) == turn + 1]
            record = pack(path, turn, rows, after, files, tokens.count, schemes)
            records.append(record)
            print(path, turn, *(record[k]["tokens"] for k in ("original", *schemes)), flush=True)
    check.require(len(records) == 20, "all follow-up pairs")
    return {"offline_only": True, "tokenizer": tokens.DIGEST, "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--family", action="store_true", help="Separate exploratory comparison")
    args = parser.parse_args()
    path = FAMILY if args.family else OUTPUT
    data = build(schemes=("family",) if args.family else SCHEMES)
    if args.save and not path.exists():
        from search import logs

        logs.write(path, data)
    check.require(check.read(path) == data, "same offline examples")
    print("Verified", len(data["records"]), "pairs of requests, no new model calls")


if __name__ == "__main__":
    main()
