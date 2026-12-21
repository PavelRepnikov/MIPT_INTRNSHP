"""Explore structural similarity against displayed peers, other peers and local history."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from experiments import records
from search import logs

from . import _fragments, check, lineage, prompts, results
from . import design as d

RULES = ("literal", "renamed", "numeric")
GROUPS = ("example", "other", "leader")
OUT = d.HERE / "transfer_check.json"
TABLE = results.DATA / "structure.csv"
PLAN = d.HERE / "TRANSFER_CHECK.md"


def parse(source):
    raw = source.encode()
    if not raw or len(raw) > 24576:
        return None
    proc = subprocess.run(
        [sys.executable, "-IBS", _fragments.__file__],
        input=raw,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
        env={},
        check=True,
    )
    return json.loads(proc.stdout)


def match(source, reply, prior, alternatives, rule):
    """Keep identifier relationships. Exclude prior structures even when printed compactly."""
    if rule == "literal":
        found = lineage.literal(source, reply, prior)
        if found is None:
            return {}
        fragment = [
            s for s, i in lineage.lines(reply) if found["new_start"] <= i <= found["new_end"]
        ]
        key = "\n" + "\n".join(fragment) + "\n"
        unique = not any(
            key in "\n" + "\n".join(s for s, _ in lineage.lines(x)) + "\n" for x in alternatives
        )
        return {**found, "unique": unique}
    if any(v is None for v in (source, reply, *prior, *alternatives)):
        return None
    previous = {s[rule] for old in prior for s in old}
    others = {s[rule] for alt in alternatives for s in alt}

    def candidates(items):
        return sorted(
            (v for v in items if v["lines"] >= 4 and v["chars"] >= 100 and v[rule] not in previous),
            key=lambda v: (-v["nodes"], v["start"], v["end"]),
        )

    active = {}
    for value in candidates(source):
        active.setdefault(value[rule], value)
    for value in candidates(reply):
        key = value[rule]
        if key in active:
            donor = active[key]
            return {
                "nodes": value["nodes"],
                "lines": value["lines"],
                "chars": value["chars"],
                "source_start": donor["start"],
                "source_end": donor["end"],
                "new_start": value["start"],
                "new_end": value["end"],
                "unique": key not in others,
            }
    return {}


def sources(journal, programs, slot):
    """Use the peer menu and focus actually sent in the matched transfer turn."""
    transfer = d.Slot(slot.key, "transfer", slot.turn)
    cards = prompts.donor_cards(transfer, programs)
    peers = [r["source_experiment"] for r in cards["reports"].values()]
    focus = cards["one_source"]["id"]
    d.check(len(set(peers)) == 3 and focus in peers, "three peer reports")
    for arm in d.ARMS:
        req = journal["calls"][d.Slot(slot.key, arm, slot.turn).name]["request"]
        text = req["body"]["messages"][-1]["content"]
        d.check(not req["abridged"], "complete prompts")
        d.check((prompts.compact(cards) in text) == (arm == "transfer"), "peer exposure")
        for peer in peers:
            code = prompts.compact(programs[peer]["text"])
            d.check(
                (code in text) == (peer == focus and arm == "transfer"),
                "specific source in request",
            )
    return focus, peers


def compare(journal):
    programs = {n: r for t in d.TASKS for n, r in results.all_rows(journal, t).items()}
    text = {n: r["text"] for n, r in programs.items()}
    blocks = {n: parse(source) for n, source in text.items()}
    table = []
    for slot in d.schedule():
        if slot.arm == "prefix":
            continue
        row = programs[slot.name]
        focus, peers = sources(journal, programs, slot)
        prior = slot.history()
        leader = row["leader"].rsplit(".", 1)[0] if row["leader"] else None
        d.check(leader in prior, "own earlier leader")
        for donor in [*peers, leader]:
            group = "leader" if donor == leader else "example" if donor == focus else "other"
            for rule in RULES:
                items = text if rule == "literal" else blocks
                found = match(
                    items[donor],
                    items[slot.name],
                    [] if donor == leader else [items[p] for p in prior],
                    [] if donor == leader else [items[p] for p in peers if p != donor],
                    rule,
                )
                values = found or {}
                table.append(
                    {
                        "task": slot.key,
                        "arm": slot.arm,
                        "turn": slot.turn,
                        "reply": slot.name,
                        "accepted": bool(row["versions"]),
                        "source": donor,
                        "comparison": group,
                        "source_shown": group == "example" and slot.arm == "transfer"
                        if group != "leader"
                        else donor in row["shown"],
                        "rule": rule,
                        "assessed": found is not None,
                        "match": bool(found) if found is not None else None,
                        "unique_peer": values.get("unique") if group != "leader" else None,
                        **{
                            k: values.get(k)
                            for k in (
                                "nodes",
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
    d.check(len(table) == 480, "all 40 turn responses")
    original = lineage.reuse(journal)
    for r in original:
        (m,) = [
            v
            for v in table
            if v["rule"] == "literal" and v["reply"] == r["id"] and v["comparison"] == "example"
        ]
        d.check(
            m["source"] == r["reference_example"] and m["lines"] == r["lines"],
            "original literal test",
        )
    return table, [k for k, v in blocks.items() if v is None]


def summary(rows):
    groups = {}
    for rule in RULES:
        for arm in d.ARMS:
            for group in GROUPS:
                panel = [
                    r for r in rows if (r["rule"], r["arm"], r["comparison"]) == (rule, arm, group)
                ]
                hits = [r for r in panel if r["match"]]
                groups[f"{rule}/{arm}/{group}"] = {
                    "pairs": len(panel),
                    "assessed": sum(r["assessed"] for r in panel),
                    "matched": len(hits),
                    "matched_replies": len({r["reply"] for r in hits}),
                    "specific": sum(bool(r["unique_peer"]) for r in hits)
                    if group != "leader"
                    else None,
                }
    return groups


def generate():
    check.verify()
    journal = logs.read(results.DATA / "journal.json")
    rows, skipped = compare(journal)
    table = results.tabular(rows)
    report = {
        "test": journal["receipt"],
        "plan": records.file_hash(PLAN),
        "table": hashlib.sha256(table).hexdigest(),
        "code": records.file_hash(Path(__file__)),
        "parser": records.file_hash(Path(_fragments.__file__)),
        "literal": records.file_hash(Path(lineage.__file__)),
        "unparsed": skipped,
        "counts": summary(rows),
    }
    return table, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    table, report = generate()
    if not args.verify:
        d.check(not OUT.exists(), "fresh comparison")
        with TABLE.open("xb") as file:
            file.write(table)
        logs.write(OUT, report)
    d.check(logs.read(OUT) == report and TABLE.read_bytes() == table, "program comparison")
    print("Unparsed programs", report["unparsed"])
    for key, v in report["counts"].items():
        print(key, v["matched"], "/", v["assessed"], "pairs,", v["specific"], "specific")


if __name__ == "__main__":
    main()
