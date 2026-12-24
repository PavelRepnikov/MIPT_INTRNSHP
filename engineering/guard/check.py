"""Recompute the published counts without a simulator, provider or generated-code execution."""

import argparse
import csv
import hashlib
import json
import lzma
import math
import re
from collections import defaultdict

from . import accounting, analysis, planning, sourcecheck
from .scoring import GAP, KNOWN, WIN, require, stratum
from .sourcecheck import HERE, compressed, digest, read

RECEIPTS = {
    "survey": "panels",
    "parents": "pairs",
    "repairs": "deployment",
    "test": "assessment",
}
HASHES = ("motion", "record", "state", "layout", "raw_sensor", "reset")
INTEGERS = ("slot", "index", "scene", "steps", "line", "rounded", *analysis.EVENTS)
FLAGS = ("peg", "face", "target", "square")
SIMULATOR = "PegInsertionSide-v1"


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def table(path):
    with lzma.open(path, "rt", encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file)


def row(item):
    result = {k: v if v != "" else None for k, v in item.items()}
    for k in INTEGERS:
        if result[k] is not None:
            result[k] = int(result[k])
    for k in ("elapsed_s", "policy_s"):
        if result[k] is not None:
            result[k] = float(result[k])
    return result


def receipts(base, demo_root=None):
    lock = read(base / "registration.json")
    fixed = lock["id"] == "peg-guard-case-v1"
    if demo_root:
        metadata = read(demo_root / "manifest.json")["identity"]
        require(not fixed and metadata["id"] == "peg-guard-demo", "demo identity")
        lock.update(id=metadata["id"], plan=metadata["plan"])
    paths = {"test": "assessment"} if fixed else RECEIPTS
    data = {}
    checks = {}
    for stage, name in paths.items():
        rec = read((demo_root or base) / (name + ".json"))
        require(
            rec["study"] == lock["id"]
            and rec["stage"] == stage
            and rec["seal"]["summary"] == digest(rec["data"])
            and not rec["seal"]["pending"]
            and not rec["data"]["timing"]["running"],
            "receipt " + stage,
        )
        checks[stage] = digest(rec)
        data[stage] = rec["data"]
    return lock, data, checks


def frames(path, data):
    records = {}
    for r in table(path):
        available = {k: int(r.pop(k)) for k in FLAGS}
        seed = int(r.pop("scene"))
        require(
            seed not in records
            and set(available.values()) <= {0, 1}
            and r["panel"] in ("survey", "test")
            and all(re.fullmatch(r"[a-f0-9]{64}", r[k]) for k in ("sensor", "reset")),
            "public frame row",
        )
        records[seed] = {**r, "available": {k: bool(v) for k, v in available.items()}}
    layouts = dict(zip(data["test"]["scenes"], data["test"]["layouts"], strict=True))
    require(len(layouts) == len(data["test"]["scenes"]), "unique test seeds")
    for x in data.get("survey", {}).get("measurements", []):
        require(x["seed"] not in layouts, "distinct survey seeds")
        layouts[x["seed"]] = x["layout"]
    present = {s: v for s, v in layouts.items() if v}
    require(
        present.keys() == records.keys()
        and len(set(present.values())) == len(present)
        and all(
            records[s]["panel"] == "test"
            for s, l in zip(data["test"]["scenes"], data["test"]["layouts"], strict=True)
            if l
        ),
        "layout coverage",
    )
    flags = {
        s: stratum(f["available"]["target"], f["available"]["square"]) for s, f in records.items()
    }
    return records, layouts, flags


def expected_jobs(stage, data):
    if stage == "parents":
        jobs = data[stage]["screen"]
    elif stage == "repairs":
        jobs = [r for d in data[stage]["decisions"] for r in d["proposals"].values()]
    else:
        jobs = data["test"]["jobs"]
    mapping = {(j["slot"], j["name"]): j["policy"] for j in jobs}
    require(len(mapping) == len(jobs), "unique execution addresses")
    return mapping


def check_record(r, start, layout, simulator):
    if r["outcome"] in analysis.MISSING:
        require(
            all(
                r[k] is None
                for k in (
                    *HASHES,
                    "steps",
                    "prefix",
                    "exception",
                    "line",
                    "rounded",
                    "elapsed_s",
                    "policy_s",
                    *analysis.EVENTS,
                )
            ),
            "missing observation",
        )
        return
    require(
        start
        and r["outcome"] in KNOWN
        and r["policy"]
        and r["reset"] == start["sensor"]
        and r["layout"] == layout
        and digest([simulator, layout, r["state"]]) == start["reset"]
        and all(re.fullmatch(r"[0-9a-f]{64}", r[k]) for k in HASHES)
        and 0 <= r["rounded"] <= 8
        and (r["rounded"] == 0) == (r["raw_sensor"] == r["reset"])
        and 0 <= r["steps"] <= 100
        and all(r[k] is None or 0 <= r[k] <= r["steps"] for k in analysis.EVENTS)
        and all(math.isfinite(r[k]) and r[k] >= 0 for k in ("elapsed_s", "policy_s")),
        "trial and frame binding",
    )


def stage_table(path, stage, data, initial, layouts, simulator):
    expected = expected_jobs(stage, data)
    result = defaultdict(list)
    for record in table(path):
        r = row(record)
        key = r["slot"], r["role"]
        require(key in expected and r["policy"] == expected[key], "applied policy")
        s = r["scene"]
        check_record(r, initial.get(s), layouts.get(s), simulator)
        result[key].append(r)
    require(expected.keys() == result.keys(), "all executions")
    for (slot, name), seq in result.items():
        seeds = data["test"]["scenes"] if stage == "test" else data["survey"]["panels"][slot - 1]
        outcomes = [r["outcome"] for r in seq]
        require(
            [r["scene"] for r in seq] == seeds
            and [r["index"] for r in seq] == list(range(1, len(seeds) + 1))
            and (
                ("unavailable" not in outcomes)
                if stage == "test"
                else outcomes == accounting.outcomes(seq, expected[slot, name])
            ),
            "panel contents",
        )
    all_rows = [r for seq in result.values() for r in seq]
    work = analysis.measured(all_rows)
    meta = data[stage]
    counts = meta["executions"]
    require(
        work["observed"] == counts.get("episodes", 0) == meta["dispatch"].get("confirmed", 0)
        and work["actions"] == counts.get("actions", 0)
        and work["outcomes"].get(WIN, 0) == counts.get("native", 0)
        and work["outcomes"].get(GAP, 0) == counts.get("lost_attempts", 0)
        and work["assigned"] <= meta["positions"],
        "execution accounting",
    )
    return dict(result), {
        **work,
        "positions": meta["positions"],
        "dispatch": meta["dispatch"],
        "timing": meta["timing"],
    }


def panels(group, roles, rows):
    slot = group["slot"]
    sources = {p["policy"]: rows[slot, p["name"]] for p in group["programs"]}
    require(
        set(group["entries"]) == set(roles)
        and len(group["programs"]) == len(sources)
        and sources.keys() == set(group["entries"].values()),
        "shared roles",
    )
    values = {k: sources[group["entries"][k]] for k in roles}
    for seq in values.values():
        for a, b in zip(values["parent"], seq, strict=True):
            if a["outcome"] == GAP or b["outcome"] == GAP:
                require(b["prefix"] is None, "missing prefix")
            else:
                require(
                    re.fullmatch(r"[a-f0-9]{64}", b["prefix"])
                    and (b["steps"] > a["steps"] or b["prefix"] == b["motion"]),
                    "motion prefix",
                )
    return values


def derive(base, out, *, intervals=True, demo_root=None):
    lock, data, checks = receipts(base, demo_root)
    test = data["test"]
    fixed = "survey" not in data
    prior = read(HERE.parent / "recovery/registration.json")
    initial, layouts, flags = frames(out / "frames.csv.xz", data)
    tags = [flags.get(s) for s in test["scenes"]]
    no_layout = sum(x is None for x in test["layouts"])
    rows, work = {}, {}
    for stage in data:
        if stage == "survey":
            work[stage] = {k: data[stage][k] for k in ("reset_attempts", "lost", "timing")}
        else:
            rows[stage], work[stage] = stage_table(
                out / (stage + ".csv.xz"),
                stage,
                data,
                initial,
                layouts,
                prior["simulators"][SIMULATOR],
            )
    archive = compressed(out / "sources.json.xz")
    if fixed:
        sourcecheck.fixed(lock, archive)
        slot = lock["slot"]
        group = {
            "slot": slot,
            "entries": lock["policies"],
            "programs": [
                {"policy": lock["policies"][r], "name": r} for r in lock["schedule"]["order"]
            ],
        }
        groups = [group]
        require(
            test["scenes"] == lock["schedule"]["scenes"] and test["positions"] == lock["positions"],
            "fixed deployment",
        )
        result = analysis.one_case(panels(group, lock["roles"], rows["test"]), tags)
    else:
        plan = lock["plan"]
        groups, families, screen = accounting.reconstruct(
            lock, plan, data, initial, flags, rows, archive, bool(demo_root)
        )
        budget = data["parents"]["budget"]
        require(
            test["scenes"] == plan["test"][: budget["layouts"]]
            and test["positions"] == budget["assessment"],
            "assessment budget",
        )
        panels_by_slot = {g["slot"]: panels(g, planning.LABELS, rows["test"]) for g in groups}
        result = {
            **screen,
            **analysis.comparison(groups, panels_by_slot, families, tags, intervals=intervals),
        }
    expected = [
        {"slot": g["slot"], "policy": p["policy"], "name": p["name"], "reason": ""}
        for g in groups
        for p in g["programs"]
    ]
    require(expected == test["jobs"], "recorded job order")
    inputs = ["frames.csv.xz", "sources.json.xz", *(s + ".csv.xz" for s in rows)]
    return {
        "study": lock["id"],
        "registration": digest(lock),
        "receipts": checks,
        "inputs": {p: sha(out / p) for p in inputs},
        "work": work,
        "missing_layouts": no_layout,
        "results": result,
    }


def verify(base, *, intervals=False):
    out = base / "results"
    actual = derive(base, out, intervals=intervals)
    saved = json.loads((out / "summary.json").read_bytes())
    if not intervals and base == HERE:
        estimates = saved["results"]["estimates"]
        require(estimates["draws"] == 10000, "bootstrap size")
        estimates["draws"] = None
        for kind in ("success", "faults"):
            for score in estimates[kind].values():
                score.pop("crossed_95_pp")
    require(actual == saved, "recomputed estimates")
    if base == HERE:
        from . import independent

        independent.verify(intervals=intervals)
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("case", "main"))
    parser.add_argument(
        "--intervals", action="store_true", help="Recompute crossed draws with NumPy."
    )
    args = parser.parse_args()
    base = HERE / "case" if args.study == "case" else HERE
    summary = verify(base, intervals=args.intervals)
    print("Verified", summary["study"], summary["work"]["test"]["observed"], "assessment runs")
    result = summary["results"]
    if args.study == "case":
        print("Skill-preserving recovery", result["skill_preserving_recovery"])
    else:
        primary = result["estimates"]["success"]["focused-open"]
        print(
            "Focused minus Open", primary["effect_pp"], "pp, exact p", primary["randomization"]["p"]
        )


if __name__ == "__main__":
    main()
