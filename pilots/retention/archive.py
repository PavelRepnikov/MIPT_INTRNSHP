"""Locate the first disagreements between recency and retention in three frozen pilots."""

import argparse
import csv
import io
from pathlib import Path

from discovery import design as d
from discovery import program
from discovery.design import check
from evaluator import sandbox
from intent import markers
from search import logs
from search.program import functions

HERE = Path(__file__).resolve().parent
FILE = HERE / "archive.json"
SCREEN = HERE / "screen.csv"
PILOTS = ("discovery", "lessons", "intent")
JOURNALS = {name: d.PROJECT / name / "results/journal.json" for name in PILOTS}
PREVIOUS = d.PROJECT / "intent/archives/training.json"
LATEST = d.PROJECT / "intent/receipts/signals.json"


def training(journal, study, repeat, task):
    """Use only the two training stages. Validation, test and timing never enter a card."""
    rows = {}
    for phase in ("prefix", "fork"):
        if study == "discovery":
            data = journal["decisions"][phase][task]
        else:
            filename = f"search/repeat-{repeat:02}/{phase}/{task}/seal.json"
            data = journal["files"][filename]["data"]
        rows.update(data["rows"])
    return rows


def pair(journal, study, repeat, name):
    if study == "discovery":
        entry = journal["calls"][name]
        request, response = entry["request"], entry["response"]
    else:
        folder = f"search/repeat-{repeat:02}/requests/{name}/"
        request, response = (
            journal["files"][folder + f + ".json"] for f in ("request", "response")
        )
    check(response["request"] == logs.digest(request), "archived response")
    return request, response


def card(journal, study, repeat, pool, option):
    version = option["version"]
    name, v = version.split(".")
    row = pool[name]
    variant = row["versions"][int(v)]
    _, response = pair(journal, study, repeat, name)
    source = functions(response["generation"]["source"])
    check(source == row["text"], "unaltered model text")
    check(variant["name"] == version, "archived variant")
    policy = sandbox.identifier(program.bind(source, int(v)))
    check(policy == variant["policy"], "archived controller bytes")
    return {
        "id": version,
        "policy": policy,
        "v": int(v),
        "text": source,
        "training": {k: option[k] for k in ("wins", "faults", "hold")},
    }


def opportunities(options, study, journal):
    """Screen each original continuation once, including shared pre-fork turns."""
    pooled = {}
    for entry in options:
        i, task, arm = (entry[k] for k in ("repeat", "task", "arm"))
        key = (i, task)
        if key not in pooled:
            pooled[key] = (training(journal, study, i, task), {})
        rows, arms = pooled[key]
        arms[arm] = entry["options"]
        check(markers.compare(arms[arm]) == entry["selected"], "original offline decisions")
    for (i, task), (rows, arms) in pooled.items():
        # Resolve simultaneous opportunities by the recorded request order.
        order = None
        if study != "discovery":
            order = journal["files"]["manifest.json"]["order"][i - 1]
        for name in sorted(
            rows, key=order.index if order else lambda n, rows=rows: rows[n]["turn"]
        ):
            row = rows[name]
            turn, arm = row["turn"], row["arm"]
            if turn <= d.FOUNDERS:
                continue
            candidates = arms[arm] if arm != "prefix" else next(iter(arms.values()))
            eligible = {x["version"]: x for x in candidates if x["turn"] < turn}
            result = markers.compare(list(eligible.values()))
            recent, hold = result["native"], result["hold"]
            req, _ = pair(journal, study, i, name)
            check(req["leader"] == row["leader"] == recent, "actual historical parent")
            changed = recent != hold and recent.split(".")[0] != hold.split(".")[0]
            info = {
                "study": study,
                "repeat": i,
                "task": task,
                "request": name,
                "recent": recent,
                "hold": hold,
                "new_version": recent != hold,
                "new_source": changed,
                "shown": " ".join(req["shown"]),
            }
            if changed:
                check(hold.split(".")[0] not in req["shown"], "absent source")
                cards = {
                    k: card(journal, study, i, rows, eligible[v])
                    for k, v in (("recent", recent), ("hold", hold))
                }
            else:
                cards = None
            yield info, cards


def screen():
    ids, cases, ledger = {}, [], []
    older, current = logs.read(PREVIOUS), logs.read(LATEST)
    for study in PILOTS:
        journal = logs.read(JOURNALS[study])
        options = (
            current["choices"]
            if study == "intent"
            else [op for op in older["choices"] if op["study"] == study]
        )
        for info, cards in opportunities(options, study, journal):
            key = None
            if cards:
                policy = cards["hold"]["policy"]
                if policy not in ids:
                    ids[policy] = len(cases) + 1
                    cases.append(
                        {
                            "case": ids[policy],
                            **{k: info[k] for k in ("study", "repeat", "task", "request")},
                            "cards": cards,
                        }
                    )
                key = ids[policy]
            ledger.append({**info, "case": key})
    check(len(cases) == 5 and len(ledger) == 142, "previously identified screen")
    check(sum(r["new_source"] for r in ledger) == 15, "all changes of source")
    return {
        "earlier": logs.digest(older),
        "latest": logs.digest(current),
        "screen": logs.digest(ledger),
        "cases": cases,
    }, ledger


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    sources, rows = screen()
    if args.save:
        check(not FILE.exists() and not SCREEN.exists(), "new historical sample")
        logs.write(FILE, sources)
        SCREEN.write_bytes(csv_bytes(rows))
    check(sources == logs.read(FILE) and SCREEN.read_bytes() == csv_bytes(rows), "same sample")
    for item in sources["cases"]:
        print(
            item["case"],
            item["study"],
            item["request"],
            *((v["id"], v["training"]["hold"], len(v["text"])) for v in item["cards"].values()),
        )


if __name__ == "__main__":
    main()
