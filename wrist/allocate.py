"""Apply the earlier founder rule before validation and score it after assessment."""

import argparse
import csv
import json
import tempfile
from pathlib import Path

from experiments import records
from report import branch_eval, branch_plan
from search import logs
from search.repair import rules
from study import design, register

from . import protocol

HERE = protocol.HERE / "allocation"
PLAN = HERE / "PLAN.md"
LOCK = HERE / "choices.json"
EDITS = ("phase", "wrist")


def _founders(root, job):
    rows = []
    for slot in branch_plan.FOUNDERS:
        folder = logs.folder(root / "search" / job.key, slot)
        row = logs.read(folder / "decision.json")
        request = logs.read(folder / "request.json")
        response = logs.read(folder / "response.json")
        if (
            row["operation"] != "initialize"
            or row["slot"] != slot
            or row["request_sha256"] != logs.digest(request)
            or response["request"] != row["request_sha256"]
        ):
            raise ValueError("Invalid founder")
        count = None
        if row["status"] == "evaluated":
            if [r["seed"] for r in row["trials"]] != list(job.scenes):
                raise ValueError("Wrong search panel")
            count = rules.review(row["trials"])["reached"]["place"]
        rows.append(
            {
                "request": row["request_sha256"],
                "generation": logs.digest(response["generation"]),
                "policy": row.get("policy"),
                "status": row["status"],
                "wins": row["successes"],
                "arrivals": count,
            }
        )
    return rows


def pair(repetition, arm, left, right):
    if arm not in EDITS or len(left) != 3 or len(right) != 3:
        raise ValueError("Expected three founders per arm")
    for a, b in zip(left, right, strict=True):
        if any(a[k] != b[k] for k in ("request", "generation", "policy")):
            raise ValueError("Different initial programs")

    def decide(values):
        return arm if branch_plan.choose(values) == "phase" else "fresh"

    edit = [r["arrivals"] for r in left]
    fresh = [r["arrivals"] for r in right]
    return {
        "rep": repetition,
        "arm": arm,
        "edit_arrivals": edit,
        "fresh_arrivals": fresh,
        "choice": decide(edit),
        "other_view": decide(fresh),
        "mismatch": left != right,
    }


def derive(root=protocol.ROOT):
    study = protocol.verify()
    plan = study["plan"]
    if logs.read(root / "manifest.json")["identity"]["registration"] != logs.digest(study):
        raise ValueError("Unexpected pilot")
    seal = logs.read(root / "search" / "seal.json")
    data = {(j.repetition, j.condition): _founders(root, j) for j in design.jobs(plan)}
    choices = [
        pair(i, arm, data[i, arm], data[i, "fresh"])
        for i in range(1, len(plan["groups"]) + 1)
        for arm in EDITS
    ]
    return {
        "question": register.publication(PLAN),
        "code": register.publication(Path(__file__)),
        "pilot": register.publication(protocol.LOCK),
        "seal": seal,
        "choices": choices,
        "rule": records.file_hash(Path(branch_plan.__file__)),
        "reference": records.file_hash(Path(branch_eval.__file__)),
    }


def lock():
    if LOCK.exists() or any((protocol.ROOT / s).exists() for s in ("validation", "test")):
        raise ValueError("Freeze the choices once between search and validation")
    protocol.require_clean()
    data = derive()
    logs.write(LOCK, data)
    return data


def verify():
    data = derive()
    if data != logs.read(LOCK):
        raise ValueError("Founder rule or choices have changed")
    revision = register.publication(LOCK)
    for k in ("question", "code", "pilot"):
        register.git("merge-base", "--is-ancestor", data[k], revision + "^")
    if protocol.SELECTION.exists():
        register.git(
            "merge-base", "--is-ancestor", revision, register.publication(protocol.SELECTION) + "^"
        )
    return data


def compare(rows, view="choice"):
    """Keep the original assigned starts, even for empty or interrupted arms."""
    if not rows:
        return None
    n = len(rows)
    m = sum(r[view] != "fresh" for r in rows)
    sites = rows[0]["sites"]
    if not sites or any(r["sites"] != sites for r in rows):
        raise ValueError("Different denominators")
    out = {}
    for key in ("wins", "input", "output", "unknown", "attempts"):
        edit = sum(r["edit_" + key] for r in rows)
        fresh = sum(r["fresh_" + key] for r in rows)
        rule = sum(r[("fresh_" if r[view] == "fresh" else "edit_") + key] for r in rows)
        out[key] = {
            "edit": edit,
            "fresh": fresh,
            "rule": rule,
            "random": (m * edit + (n - m) * fresh) / n,
        }
    delta = [r["edit_wins"] - r["fresh_wins"] for r in rows]
    dist = branch_eval.distribution(delta, m)
    observed = out["wins"]["rule"] - out["wins"]["fresh"]
    if (
        observed not in dist
        or sum(k * v for k, v in dist.items()) * n != m * sum(delta) * dist.total()
    ):
        raise ValueError("Invalid assignment distribution")
    below = sum(v for k, v in dist.items() if k < observed)
    scale = 100 / (sites * n)
    weights = [int(r[view] != "fresh") * n - m for r in rows]
    lost = [w * r["edit_lost"] for w, r in zip(weights, rows, strict=True)]
    lost.extend(-w * r["fresh_lost"] for w, r in zip(weights, rows, strict=True))
    effect = (out["wins"]["rule"] - out["wins"]["random"]) * scale
    return {
        "pairs": n,
        "edits": m,
        "positions": n * sites,
        **out,
        "rate": {k: v * scale for k, v in out["wins"].items()},
        "effect_pp": effect,
        "interruption_bounds_pp": [
            effect + scale * sum(fn(0, v) for v in lost) / n for fn in (min, max)
        ],
        "below": below,
        "tied": dist[observed],
        "above": dist.total() - below - dist[observed],
        "allocations": dist.total(),
    }


def analysis(rows):
    full = compare(rows)
    return {
        "primary": full,
        "omit_one_pp": [compare(rows[:i] + rows[i + 1 :])["effect_pp"] for i in range(len(rows))],
        "fresh_view": compare(rows, "other_view"),
        "matched_only": compare([r for r in rows if not r["mismatch"]]),
    }


def assess(data, results):
    def read(name):
        with (results / name).open() as stream:
            return list(csv.DictReader(stream))

    costs = {}
    for r in read("slots.csv"):
        key = int(r["rep"]), r["arm"]
        group = costs.setdefault(key, {"input": 0, "output": 0, "attempts": 0, "unknown": 0})
        for k in ("input", "output", "attempts"):
            group[k] += int(r[k] or 0)
        group["unknown"] += int(r["input"] == "")
    trials = {}
    for r in read("trials.csv"):
        key = int(r["rep"]), r["arm"]
        group = trials.setdefault(key, {})
        if r["scene"] in group:
            raise ValueError("Repeated assessment")
        group[r["scene"]] = r["outcome"]
    expected = protocol.schedule()["panels"][design.PRIMARY[0]]["test"]
    pairs = []
    for p in data["choices"]:
        row = {k: v for k, v in p.items() if not k.endswith("arrivals")}
        for source, arm in (("edit", p["arm"]), ("fresh", "fresh")):
            key = p["rep"], arm
            outcomes = trials[key]
            if list(map(int, outcomes)) != expected:
                raise ValueError("Incomplete assessment")
            row["sites"] = len(outcomes)
            for k, v in costs[key].items():
                row[source + "_" + k] = v
            row[source + "_wins"] = sum(x == "success" for x in outcomes.values())
            row[source + "_lost"] = sum(x == "interrupted" for x in outcomes.values())
        pairs.append(row)
    summary = {arm: analysis([p for p in pairs if p["arm"] == arm]) for arm in EDITS}
    return pairs, summary


def export(results, out):
    pairs, summary = assess(verify(), results)
    out.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    with (out / "pairs.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(pairs[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(pairs)
    for arm, section in summary.items():
        print(arm, section["primary"]["rate"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "analyze", "check"))
    parser.add_argument("--results", type=Path, default=protocol.HERE / "results")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if args.action == "analyze":
        export(args.results, args.out)
    elif args.action == "check":
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "allocation"
            export(args.results, folder)
            same_directory(args.out, folder)
    else:
        info = lock() if args.action == "freeze" else verify()
        print(len(info["choices"]), "founder decisions")


if __name__ == "__main__":
    main()
