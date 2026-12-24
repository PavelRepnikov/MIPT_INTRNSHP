"""What can validation recover from several independent searches at a given cost?"""

import argparse
import csv
import json
import tempfile
from collections import Counter
from fractions import Fraction
from math import comb
from pathlib import Path

from experiments import records
from report import diagnostics
from search import logs
from study import design, register, workflow

from . import protocol

HERE = protocol.HERE / "pooling"
PLAN = HERE / "PLAN.md"
LOCK = HERE / "weights.json"
SIZES = (1, 2, 4, 8)
STARTS = 32


def weights(scores, k):
    """Probability of being the top-scoring draw with uniform tie breaks."""
    n = len(scores)
    if not 1 <= k <= n or any(not isinstance(s, int) or not -1 <= s <= 20 for s in scores):
        raise ValueError("Invalid subset size or validation score")
    ways = comb(n, k)
    result = {}
    worse = 0
    for s, count in sorted(Counter(scores).items()):
        result[s] = Fraction(comb(worse + count, k) - comb(worse, k), count * ways)
        worse += count
    values = [result[s] for s in scores]
    if sum(values) != 1:
        raise ArithmeticError("Incomplete probability mass")
    return values


def locked_rows(plan, root, selection):
    out = []
    for arm in protocol.METHODS:
        rows = []
        for job in design.jobs(plan):
            if job.condition != arm:
                continue
            panel = logs.read(root / "validation" / job.key / "panel.json")
            choice = selection[job.key]
            if workflow.choose(panel["curve"]) != choice or choice != panel["selected"]:
                raise ValueError("Not the committed selection")
            if choice["slot"] is None:
                score = -1
            else:
                (item,) = (r for r in panel["curve"] if r["checkpoint"] == choice["checkpoint"])
                if [t["scene"] for t in item["trials"]] != plan["panels"][job.task]["validation"]:
                    raise ValueError("Different validation panel")
                score = sum(t["outcome"] == "success" for t in item["trials"])
                if score != item["wins"]:
                    raise ValueError("Different validation score")
            rows.append(
                {"job": job.key, "rep": job.repetition, "arm": arm, **choice, "score": score}
            )
        for size in SIZES:
            p = weights([r["score"] for r in rows], size)
            for row, w in zip(rows, p, strict=True):
                row[f"weight_{size}"] = str(w)
        out.extend(rows)
    return out


def derive():
    study = protocol.verify()
    root = protocol.ROOT
    receipt = logs.read(root / "selection.json")
    commit = protocol.selection(receipt)
    seal = logs.read(root / "validation" / "seal.json")
    if (
        seal != receipt["validation"]
        or seal["pending"]
        or receipt["registration"] != logs.digest(study)
    ):
        raise ValueError("Different selection or unsealed validation")
    plan = study["plan"]
    if len(plan["probe_layouts"]) != STARTS:
        raise ValueError("Different diagnostic denominator")
    return {
        "question": register.publication(PLAN),
        "code": records.file_hash(Path(__file__)),
        "selection": commit,
        "validation": seal,
        "sizes": list(SIZES),
        "rows": locked_rows(plan, root, receipt["programs"]),
    }


def freeze():
    if LOCK.exists() or (protocol.ROOT / "test").exists():
        raise FileExistsError("Freeze the weights before assessment")
    protocol.require_clean()
    data = derive()
    logs.write(LOCK, data)
    return data


def verify():
    data = logs.read(LOCK)
    if data != derive():
        raise ValueError("Different selection weights")
    revision = register.publication(LOCK)
    for k in ("question", "selection"):
        register.git("merge-base", "--is-ancestor", data[k], revision + "^")
    return data


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def join(data, slots, proposals):
    costs = {}
    for row in slots:
        cost = costs.setdefault(row["job"], Counter())
        cost["calls"] += 1
        for key in ("input", "output"):
            cost[key] += int(row[key] or 0)
        cost["unknown"] += int(not row["input"])
    programs = {(r["job"], int(r["slot"])): r for r in proposals}
    if len(programs) != len(proposals):
        raise ValueError("Repeated diagnostic program")
    for item in data["rows"]:
        job, choice = item["job"], item["slot"]
        if costs[job]["calls"] != 10:
            raise ValueError("Different proposal budget")
        wins = lost = 0
        if choice is not None:
            row = programs[job, choice]
            if (
                row["full"] != item["policy"]
                or int(row["original_starts"]) != STARTS
                or row["candidate"] != "True"
            ):
                raise ValueError("Changed diagnostic selection")
            wins, lost = int(row["full_native"]), int(row["full_lost"])
            if not 0 <= wins <= wins + lost <= STARTS:
                raise ValueError("Invalid outcome counts")
        yield {**item, **costs[job], "wins": wins, "lost": lost}


def returns(rows, k, *, verify_weights=True):
    n = len(rows)
    p = weights([r["score"] for r in rows], k)
    if verify_weights and any(
        Fraction(r[f"weight_{k}"]) != w for w, r in zip(p, rows, strict=True)
    ):
        raise ValueError("Different frozen probability")

    def chance(values):
        return sum(v * w for v, w in zip(values, p, strict=True))

    scale = Fraction(100, STARTS)
    rate = scale * chance(r["wins"] for r in rows)
    d = [w - Fraction(1, n) for w in p]
    delta = rate - scale * Fraction(sum(r["wins"] for r in rows), n)
    losses = [scale * w * r["lost"] for w, r in zip(d, rows, strict=True)]
    result = {
        "searches": k,
        "subsets": comb(n, k),
        "proposals": k * 10,
        "assignments": k * 120,
        **{
            "expected_" + key: k * sum(r[key] for r in rows) / n
            for key in ("input", "output", "unknown")
        },
        "rate": float(rate),
        "rate_upper": float(rate + scale * chance(r["lost"] for r in rows)),
        "vs_one_pp": float(delta),
        "low_pp": float(delta + sum(min(0, x) for x in losses)),
        "high_pp": float(delta + sum(max(0, x) for x in losses)),
    }
    for name, threshold in (("one", 1), ("five", 5)):
        positive = [int(r["wins"] >= threshold) for r in rows]
        result["chosen_" + name] = float(chance(positive))
        result["available_" + name] = float(1 - Fraction(comb(n - sum(positive), k), comb(n, k)))
    return result


def estimate(rows):
    results, omitted = [], []
    for arm in protocol.METHODS:
        group = [r for r in rows if r["arm"] == arm]
        if [r["rep"] for r in group] != list(range(1, protocol.REPEATS + 1)):
            raise ValueError("Incomplete search pool")
        for size in SIZES:
            results.append({"arm": arm, **returns(group, size)})
        for i, row in enumerate(group):
            smaller = group[:i] + group[i + 1 :]
            effect = returns(smaller, 4, verify_weights=False)["vs_one_pp"]
            omitted.append({"arm": arm, "omitted": row["rep"], "four_vs_one_pp": effect})
    return results, omitted


def export(slots, archive, out):
    lock = verify()
    rows = list(join(lock, read(slots), read(archive)))
    results, omitted = estimate(rows)
    out.mkdir(parents=True)
    diagnostics._csv(out / "programs.csv", rows)
    diagnostics._csv(out / "budgets.csv", results)
    diagnostics._csv(out / "omissions.csv", omitted)
    (out / "summary.json").write_text(
        json.dumps(
            {
                arm: {
                    "budgets": [r for r in results if r["arm"] == arm],
                    "four_vs_one_omit_pp": [
                        r["four_vs_one_pp"] for r in omitted if r["arm"] == arm
                    ],
                }
                for arm in protocol.METHODS
            },
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )
    print(len(results), "method and budget combinations,", len(omitted), "omissions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify", "analyze", "check"))
    parser.add_argument("--slots", type=Path, default=protocol.HERE / "results" / "slots.csv")
    parser.add_argument(
        "--archive", type=Path, default=protocol.HERE / "archive" / "results" / "programs.csv"
    )
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if args.action == "analyze":
        export(args.slots, args.archive, args.out)
    elif args.action == "check":
        from report.release import same_directory

        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "tables"
            export(args.slots, args.archive, folder)
            same_directory(args.out, folder)
    else:
        info = freeze() if args.action == "freeze" else verify()
        print(len(info["rows"]), "sets of frozen weights")


if __name__ == "__main__":
    main()
