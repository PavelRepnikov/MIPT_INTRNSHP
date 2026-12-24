"""Trace reported transfer, literal code reuse and the validation effect of variants."""

import argparse
import re
from collections import defaultdict
from pathlib import Path

from search import logs

from . import design as d
from . import evolution, prompts, results

MENTION = re.compile(r"\b(?:peg|kits|assembly|hang)-(?:prefix|local|transfer)-[0-9]{2}\b")


def lines(source):
    return [
        (line.strip(), i)
        for i, line in enumerate(source.splitlines(), 1)
        if line.strip() and not line.lstrip().startswith("#")
    ]


def literal(source, candidate, earlier):
    """Report one maximal novel exact match, preserving line numbers for inspection."""
    a, b = lines(source), lines(candidate)
    if min(len(a), len(b)) < 4:
        return None
    previous = ["\n" + "\n".join(s for s, _ in lines(text)) + "\n" for text in earlier]
    offsets = defaultdict(list)
    for i, (text, _) in enumerate(a):
        offsets[text].append(i)
    longest = None
    for j, (text, _) in enumerate(b):
        for i in offsets[text]:
            if i and j and a[i - 1][0] == b[j - 1][0]:
                continue
            n = 0
            while i + n < len(a) and j + n < len(b) and a[i + n][0] == b[j + n][0]:
                n += 1
            if n < 4:
                continue
            fragment = [s for s, _ in a[i : i + n]]
            length = sum(map(len, fragment))
            if length < 100 or (longest and (n, length) <= (longest["lines"], longest["chars"])):
                continue
            pattern = "\n" + "\n".join(fragment) + "\n"
            if any(pattern in old for old in previous):
                continue
            longest = {
                "lines": n,
                "chars": length,
                "source_start": a[i][1],
                "source_end": a[i + n - 1][1],
                "new_start": b[j][1],
                "new_end": b[j + n - 1][1],
            }
    return longest


def reuse(journal):
    all_rows = {name: row for k in d.TASKS for name, row in results.all_rows(journal, k).items()}
    output = []
    for slot in d.schedule():
        if slot.arm == "prefix":
            continue
        row = all_rows[slot.name]
        lookup = d.Slot(slot.key, "transfer", slot.turn)
        cards = prompts.donor_cards(lookup, all_rows)
        own = slot.arm == "transfer"
        abridged = journal["calls"][lookup.name]["request"]["abridged"]
        shown = [r["source_experiment"] for r in cards.get("reports", {}).values()] if own else []
        refs = sorted(set(MENTION.findall(row["claims"].get("transfer", ""))))
        match = None
        example = None
        if cards and not abridged:
            example = cards["one_source"]["id"]
            original = all_rows[example]["text"]
            match = literal(original, row["text"], [all_rows[n]["text"] for n in slot.history()])
        output.append(
            {
                "task": slot.key,
                "arm": slot.arm,
                "turn": slot.turn,
                "id": slot.name,
                "accepted": bool(row["versions"]),
                "reports_shown": " ".join(shown),
                "reference_example": example,
                "example_shown": bool(own and example),
                "attributed": " ".join(refs),
                "attributed_and_shown": " ".join(r for r in refs if r in shown),
                "attributed_full_example": bool(own and example and example in refs),
                **{
                    field: (match or {}).get(field)
                    for field in (
                        "lines",
                        "chars",
                        "source_start",
                        "source_end",
                        "new_start",
                        "new_end",
                    )
                },
            }
        )
    return output


def switches(journal):
    for task in d.TASKS:
        held = journal["decisions"]["validation"][task]["outcomes"]
        for name, row in results.all_rows(journal, task).items():
            if len(row["versions"]) != 3:
                continue
            default = row["versions"][0]
            chosen = evolution.leader([row])[1]
            orig = held[default["name"]]
            alternative = held[chosen["name"]]
            paired = [
                (a["result"] == "success", b["result"] == "success")
                for a, b in zip(orig, alternative, strict=True)
            ]
            d.check(len(paired) == 16, "full independent variant panel")
            yield {
                "task": task,
                "arm": row["arm"],
                "id": name,
                "chosen": chosen["v"],
                "train_default": evolution.score(default["train"])["success"],
                "train_chosen": evolution.score(chosen["train"])["success"],
                "val_default": sum(a for a, _ in paired),
                "val_chosen": sum(b for _, b in paired),
                "gains": paired.count((False, True)),
                "losses": paired.count((True, False)),
                "paired": len(paired),
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=results.DATA)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    journal = logs.read(args.data / "journal.json")
    for filename, records in [("reuse", reuse(journal)), ("variants", list(switches(journal)))]:
        path = args.data / f"{filename}.csv"
        data = results.tabular(records)
        if not args.verify:
            with path.open("xb") as file:
                file.write(data)
        d.check(path.read_bytes() == data, filename)
        print(filename, len(records))


if __name__ == "__main__":
    main()
