"""Join frozen, unsent Examples blocks to physical events after sample selection."""

import argparse
import json

from . import check, feedback, repack

METHODS = ("original", *repack.SCHEMES, "family")


def inputs(home=check.HERE):
    folder = home / "results"
    pairs, families = (check.read(folder / p.name) for p in (repack.OUTPUT, repack.FAMILY))
    check.require(
        pairs["offline_only"]
        and families["offline_only"]
        and pairs["tokenizer"] == families["tokenizer"],
        "offline follow-ups",
    )
    files = check.read(folder / "journal.json")["files"]
    design = files["manifest.json"]["design"]
    calls = check.table(folder / "calls.csv")
    evidence = {}
    for pair, family in zip(pairs["records"], families["records"], strict=True):
        check.require(
            all(pair[k] == family[k] for k in ("unit", "turn", "slots", "original")),
            "unchanged context",
        )
        unit, turn = pair["unit"], pair["turn"]
        after = [q for q in calls if q["unit"] == unit and int(q["turn"]) == turn + 1]
        check.require([int(c["slot"]) for c in after] == pair["slots"], "immediate next generation")
        cards, original = feedback.common(files, unit, after)
        bodies = [files[f"{unit}/requests/{c['name']}/request.json"]["body"] for c in after]
        rows = check.stamp(files, unit, design["units"][unit], "fork")["data"]["rows"]
        pool, _ = repack.public_pool(rows, cards, turn)
        budget, samples = {}, {}
        ceiling = pair["original"]["tokens"]
        check.require(
            all(int(r["input_tokens"]) == ceiling for r in after), "published token ceiling"
        )
        for method in METHODS:
            data = family[method] if method == "family" else pair[method]
            examples = data.get("examples", original)
            changed = [repack.replace(b, examples) for b in bodies]
            check.require(
                (method != "original" or changed == bodies)
                and [check.digest(b) for b in changed] == data["hashes"]
                and max(len(json.dumps(b).encode()) for b in changed)
                == data["max_bytes"]
                <= 112 * 1024
                and 0 < data["tokens"] <= ceiling <= 24000
                and repack.size(examples) == data["size"] <= repack.size(original),
                "saved request and declared budget",
            )
            for v, layouts in examples.items():
                for index, value in layouts.items():
                    check.require(
                        1 <= int(index) <= 6 and value == pool[v][int(index) - 1],
                        "public samples only",
                    )
            budget[method] = {k: data[k] for k in ("tokens", "max_bytes", "size")}
            samples[method] = examples
        check.require((unit, turn) not in evidence, "one comparison for each request pair")
        evidence[unit, turn] = {
            "cards": cards,
            "slots": pair["slots"],
            "budget": budget,
            "samples": samples,
        }
    check.require(
        set(evidence) == {(u, t) for u in design["units"] for t in (1, 2)}, "follow-up coverage"
    )
    return evidence


def sample_status(examples, name, i):
    if name not in examples:
        return "absent"
    return "shown" if str(i) in examples[name] else "elsewhere"


def inspect(r, item):
    i = int(r["index"])
    entry = {
        k: r[k]
        for k in ("unit", "task", "turn", "slot", "source", "first", "second", "index", "group")
    }
    for label, samples in item["samples"].items():
        packet = item["cards"], samples
        a, b = [feedback.shown(packet, r[k], i) for k in ("first", "second")]
        c = feedback.contrast(a, b)
        entry[label + "_first"] = sample_status(samples, r["first"], i)
        entry[label + "_second"] = sample_status(samples, r["second"], i)
        for k in ("hand_paired", "hand_different", "readings_paired", "readings_different"):
            if label == "original":
                check.require(c[k] == r[k], "historical sample coverage")
            entry[label + "_" + k] = c[k]
    return entry


def groups(rows, categories):
    for category in categories:
        src, task, group = [category[k] for k in ("source", "task", "group")]
        block = [
            r
            for r in rows
            if r["source"] == src and r["group"] == group and task in ("all", r["task"])
        ]
        check.require(len(block) == category["pairs"], "matched comparison set")
        baseline = category["hand_paired"]
        for scheme in METHODS:
            covered = [r for r in block if r[scheme + "_hand_paired"]]
            kept = sum(r["original_hand_paired"] for r in covered)
            yield {
                "source": src,
                "task": task,
                "group": group,
                "method": scheme,
                "pairs": len(block),
                "hand_paired": len(covered),
                "kept": kept,
                "lost": baseline - kept,
                "gained": len(covered) - kept,
                "hand_different": sum(r[scheme + "_hand_different"] for r in covered),
                "readings_paired": sum(r[scheme + "_readings_paired"] for r in block),
                "readings_different": sum(r[scheme + "_readings_different"] or 0 for r in block),
                "covered_layouts": len({(r["unit"], r["index"]) for r in covered}),
                "layouts": len({(r["unit"], r["index"]) for r in block}),
                "covered_contexts": len({(r["unit"], r["turn"]) for r in covered}),
                "contexts": len({(r["unit"], r["turn"]) for r in block}),
            }


def derive(evidence, audit):
    rows = [inspect(r, evidence[r["unit"], r["turn"]]) for r in audit["feedback"]]
    budgets = [
        {
            "unit": unit,
            "turn": turn,
            "slots": " ".join(map(str, item["slots"])),
            "method": method,
            **stats,
        }
        for (unit, turn), item in evidence.items()
        for method, stats in item["budget"].items()
    ]
    return {
        "exposure": rows,
        "exposure_groups": list(groups(rows, audit["feedback_groups"])),
        "exposure_budget": budgets,
    }


def verify(*, save=False):
    audit = feedback.verify()
    evidence = inputs()
    return feedback.tables(derive(evidence, audit), save=save)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    check.verify()
    data = verify(save=args.save)
    for r in data["exposure_groups"]:
        if r["group"] == "different_next" and r["task"] == "all":
            print(
                r["source"],
                r["method"],
                r["hand_paired"],
                "/",
                r["pairs"],
                "on",
                r["covered_layouts"],
                "layouts",
            )


if __name__ == "__main__":
    main()
