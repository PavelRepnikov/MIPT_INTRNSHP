"""Choose parent and child families using only fourth-pilot training evidence."""

import argparse
from pathlib import Path

from discovery import design as d
from discovery import evolution, program
from discovery.design import check
from evaluator import sandbox
from retention.archive import csv_bytes
from retention.check import stamp
from retention.credit import states
from search import logs
from search.program import functions

HERE = Path(__file__).resolve().parent
FILE = HERE / "archive.json"
SCREEN = HERE / "screen.csv"
SOURCE = d.PROJECT / "retention" / "results/journal.json"
TASKS = ("peg", "assembly")
COUNT = 5


def card(row, versions):
    data = {"entry": row["name"], "text": row["text"], "variants": []}
    for v in versions:
        check(
            sandbox.identifier(program.bind(row["text"], v["v"])) == v["policy"],
            "archival bytes",
        )
        data["variants"].append({k: v[k] for k in ("v", "policy")})
    return data


def candidates(files):
    design = files["manifest.json"]["design"]
    for i, folder in enumerate(design["ledger"], 1):
        path, key = folder.split("/requests/")
        u = design["units"][path]
        rows = stamp(files, path, u, "fork")["data"]["rows"]
        child = rows[key]
        parent = child["parent"]
        pool = {v["name"]: (r, v) for r, v in evolution.variants(rows.values())}
        base, version = pool[parent]
        check(base["turn"] < child["turn"], "earlier parent")
        req = files[f"{folder}/request.json"]
        resp = files[f"{folder}/response.json"]
        check(
            req["leader"] == parent
            and resp["request"] == logs.digest(req)
            and logs.digest(resp) == child["response"],
            "archival experiment",
        )
        variants = child["versions"]
        if variants:
            check(
                child["text"] == functions(resp["generation"]["source"]),
                "unaltered child response",
            )
        h = states(version, "hold")
        both = sum(
            a == b == "1" for v in variants for a, b in zip(h, states(v, "hold"), strict=True)
        )
        report = child["reports"]["parent"]
        yield (
            {
                "slot": i,
                "task": u["task"],
                "unit": path,
                "name": key,
                "suggestion": parent,
                "reported": report,
                "versions": len(variants),
                "both_h": both,
                "eligible": int(len(variants) == 3 and report == parent and both > 0),
                "case": 0,
            },
            (base, version, child),
        )


def choose(rows):
    for task in TASKS:
        count = 0
        pool = sorted(
            (r for r in rows if r["eligible"] and r["task"] == task),
            key=lambda r: (-r["both_h"], r["slot"]),
        )
        while count < COUNT:
            seen = set()
            for item in pool:
                if item["case"] or item["unit"] in seen:
                    continue
                seen.add(item["unit"])
                count += 1
                yield item, count
                if count == COUNT:
                    break
            check(seen, "enough eligible families")


def screen():
    files = logs.read(SOURCE)["files"]
    rows, families = zip(*candidates(files), strict=True)
    cases = []
    for item, repeat in choose(rows):
        base, version, child = families[item["slot"] - 1]
        item["case"] = len(cases) + 1
        cases.append(
            {
                **{k: item[k] for k in ("case", "slot", "task", "unit")},
                "repeat": repeat,
                "cards": {"A": card(base, [version]), "B": card(child, child["versions"])},
            }
        )
    check(len(cases) == len({x["cards"]["B"]["text"] for x in cases}) == 2 * COUNT, "families")
    return {"screen": logs.digest(rows), "cases": cases}, rows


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
            item["case"], item["task"], item["slot"], item["unit"], rows[item["slot"] - 1]["both_h"]
        )


if __name__ == "__main__":
    main()
