"""Identify the archived candidate population using published outcome tables only."""

import csv
import hashlib
import json
import lzma
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
TASK = "PegInsertionSide-v1"
INDEX = HERE / "catalogue.json"
SOURCES = HERE / "parents.json.xz"
STUDIES = {
    "main": (
        "autonomous-v1",
        "report/results/registered/proposals.csv",
        (
            "report/results/registered/panels.csv",
            "report/results/diagnostics/search_trials.csv",
            "report/race/results/trials.csv",
            "report/portability/results/trials.csv",
            "report/ranking/results/trials.csv",
            "report/cues/results/trials.csv",
        ),
    ),
    "wrist": (
        "peg-feedback-v1",
        "wrist/results/slots.csv",
        (
            "wrist/results/trials.csv",
            "wrist/detail/results/validation.csv",
            "wrist/deployment/results/trials.csv",
            "wrist/archive/results/trials.csv",
            "wrist/probe/results/trials.csv",
        ),
    ),
    "allocation": (
        "peg-quartets-v1",
        "quartet/results/slots.csv",
        ("quartet/results/episodes.csv",),
    ),
    "recovery": (
        "peg-recovery-v1",
        "recovery/results/proposals.csv",
        (
            "recovery/results/diagnostics.csv",
            "recovery/results/assessment.csv",
            "recovery/subsets/results/episodes.csv.xz",
        ),
    ),
}
RESERVED = "recovery/170"
EXPECTED = {"main": 32, "wrist": 59, "allocation": 23, "recovery": 11}


def tables():
    for _, proposals, outcomes in STUDIES.values():
        yield proposals
        yield from outcomes


def rows(filename, root=PROJECT):
    file = root / filename
    with (lzma.open if file.suffix == ".xz" else open)(
        file, "rt", encoding="utf-8", newline=""
    ) as stream:
        yield from csv.DictReader(stream)


def address(tag, row):
    if tag == "recovery":
        return row["arm"], int(row["slot"])
    return row["job"], int(row["slot"])


def digest(raw):
    return "candidate:" + hashlib.sha256(raw).hexdigest()


def scan(tag, root=PROJECT):
    study, proposals, trials = STUDIES[tag]
    lookup = {}
    programs = {}
    for r in rows(proposals, root):
        if r.get("task", TASK) != TASK or not r["policy"]:
            continue
        key = r["policy"]
        job, slot = address(tag, r)
        if (job, slot) in lookup:
            raise ValueError("Repeated proposal address")
        lookup[job, slot] = key
        if tag == "recovery":
            family = f"{tag}/{slot}"
            path = f"{r['stage']}/{TASK}/{slot:04}/{job}/program.py"
        else:
            family = f"{tag}/" + job.split("/")[1]
            path = f"search/{job}/slots/{slot:04}/program.py"
        if key in programs and programs[key]["family"] != family:
            raise ValueError("Ambiguous program origin")
        if r["status"] != "duplicate":
            programs.setdefault(key, {"study": tag, "family": family, "path": f"{study}/{path}"})
    # Some duplicate syntax trees had new bytes but were never evaluated.
    seen = defaultdict(set)
    wins = defaultdict(dict)
    for name in trials:
        for i, row in enumerate(rows(name, root), 1):
            if row.get("task", TASK) != TASK:
                continue
            if "policy" in row:
                key = row["policy"]
            elif row.get("slot"):
                key = lookup.get(address(tag, row))
            else:
                continue
            if not key or key not in programs:
                continue
            scene = int(row["scene"])
            seen[key].add(scene)
            if row["outcome"] == "success":
                wins[key].setdefault(scene, {"table": name, "row": i, "scene": scene})
    winners = [
        {
            "policy": key,
            **programs[key],
            "win": next(iter(records.values())),
            "win_starts": len(records),
            "starts": len(seen[key]),
        }
        for key, records in wins.items()
    ]
    return {
        "proposed": len(set(lookup.values())),
        "programs": len(programs),
        "observed": len(seen),
        "winners": len(winners),
    }, winners


def catalogue(root=PROJECT):
    result = []
    counts = {}
    for tag in STUDIES:
        counts[tag], matched = scan(tag, root)
        result.extend(matched)
    if {t: v["winners"] for t, v in counts.items()} != EXPECTED:
        raise ValueError("Historical census differs from the declared population")
    if len({r["policy"] for r in result}) != len(result):
        raise ValueError("Shared winner across studies")
    result.sort(key=lambda r: r["policy"])
    reserved = [r for r in result if r["family"] == RESERVED]
    available = [r for r in result if r["family"] != RESERVED]
    if len(reserved) != 2 or len(available) != 123:
        raise ValueError("Development family exclusion")
    return {
        "counts": counts,
        "excluded": reserved,
        "parents": [{"slot": i, **r} for i, r in enumerate(available, 1)],
    }


def sources(catalogue, path=SOURCES):
    with lzma.open(path, "rt", encoding="utf-8") as file:
        raw = json.load(file)
    items = {r["policy"] for r in catalogue["parents"]}
    if raw.keys() != items or any(digest(v.encode()) != k for k, v in raw.items()):
        raise ValueError("Historical source bytes")
    return {r["slot"]: raw[r["policy"]].encode() for r in catalogue["parents"]}


def store():
    from evaluator import sandbox
    from search import logs, program

    if INDEX.exists() or SOURCES.exists():
        raise FileExistsError("Population already recorded")
    table = catalogue()
    accepted = {}
    for r in [*table["parents"], *table["excluded"]]:
        raw = sandbox.load_source(PROJECT / "runs" / r["path"])
        if digest(raw) != r["policy"]:
            raise ValueError("Source provenance")
        validated = program.validate(program.definitions(raw).decode())
        if validated.source != raw:
            raise ValueError("Noncanonical source")
        if r["family"] != RESERVED:
            accepted[r["policy"]] = raw.decode()
    with lzma.open(SOURCES, "xt", encoding="utf-8") as stream:
        json.dump(accepted, stream, sort_keys=True, separators=(",", ":"))
    logs.write(INDEX, table)
    sources(table)
    print(
        "Eligible for screening",
        len(accepted),
        "programs",
        len(Counter(r["family"] for r in table["parents"])),
        "families",
    )


if __name__ == "__main__":
    store()
