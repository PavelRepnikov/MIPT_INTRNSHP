"""Publish the pickup search history, layout pairs, program exports and cost tables."""

import argparse
import csv
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median

from evaluator import protocol, robot, sandbox
from report.diagnostics import _csv
from search import logs

from .. import check, diagnose, stats, summary
from ..policy import require
from . import ablate, carry, controller, run
from . import design as d

OUT = d.HERE / "results"
LABELS = {
    "prior": "Earlier controller",
    "parent": "Timing winner",
    "fixed": "Best fixed pickup",
    "single": "One threshold",
    "double": "Two thresholds",
}


def history(data):
    cases = len(data["matched"])
    best = 0
    for r in data["screen"]:
        wins = r["wins"]
        signals = r["outcomes"]
        gains = sum(c == "W" for c in signals[::2])
        losses = sum(c != "W" for c in signals[1::2])
        require(wins == cases // 2 + gains - losses, "pickup screen pairs")
        best = max(best, wins)
        yield {
            "slot": r["slot"],
            "ancestor": r["parent"],
            "focus": r["focus"],
            "retained": int(r["slot"] in data["finalists"]),
            "assigned": data["census"]["starts"] + r["slot"] * cases,
            "wins": wins,
            "best": best,
            "gains": gains,
            "losses": losses,
            "errors": r["errors"],
            **(r["grasp"] or vars(controller.ORIGINAL)),
            "policy": r["policy"],
            "outcomes": signals,
        }


def panels(plan, data):
    mine, fit = plan["groups"]
    matched = {s: i + 1 for i, s in enumerate(data["matched"])}
    for stage, scenes, x, results in (
        ("census", mine["screen"], data["observed"], [data["census"]]),
        ("calibration", fit["screen"], data["features"], data["calibration"]),
    ):
        for index, (s, f) in enumerate(zip(scenes, x, strict=True)):
            yield {
                "panel": stage,
                "layout": index + 1,
                "seed": s,
                "volume_cm3": f[0],
                "reach_mm": f[1],
                "matched_position": matched.get(s),
                **{
                    f"slot_{i}": next(
                        (r["outcomes"][index] for r in results if r.get("slot", 0) == i), None
                    )
                    for i in data["finalists"]
                },
            }


def regions(choice):
    """Recount all fixed pickups on each region of the frozen calibration rule."""
    rule = choice["rules"]["double"]
    groups = {}
    for i, x in enumerate(choice["features"]):
        groups.setdefault(carry.route(rule, x), []).append(i)
    original = next(row["outcomes"] for row in choice["calibration"] if row["slot"] == 0)
    for (name, selected), indices in groups.items():
        for row in choice["calibration"]:
            marks = row["outcomes"]
            require(len(marks) == len(original) == len(choice["features"]), "calibration matrix")
            yield {
                "region": name,
                "chosen": selected,
                "slot": row["slot"],
                "starts": len(indices),
                "wins": sum(marks[i] == "W" for i in indices),
                "gains": sum(marks[i] == "W" and original[i] != "W" for i in indices),
                "losses": sum(marks[i] != "W" and original[i] == "W" for i in indices),
            }


def test_rows(folder, plan, choice, data):
    policies = data["policies"]
    for i, (seed, x) in enumerate(zip(plan["assessment"], data["features"], strict=True)):
        pairs = {k: diagnose.trajectory(folder, seed, row["policy"]) for k, row in policies.items()}
        row = {"layout": i + 1, "seed": seed, "volume_cm3": x[0], "reach_mm": x[1]}
        start = (folder / "starts" / f"{seed}.bin").read_bytes()
        lm = robot.landmarks(protocol.decode(start[96:], False), "peg")
        observed = [0, 0] if lm is None else list(controller.dimensions(lm["pose"], lm["half"]))
        require(x == observed, "published initial measurements")
        for j, field in enumerate(("length_mm", "width_mm")):
            row[field] = None if lm is None else round(float(lm["half"][j]) * 2000, 3)
        for k, r in pairs.items():
            ep = r["episode"]
            result = policies[k]["outcomes"][i]
            require((result == "W") == (ep["outcome"] == "success"), "pickup trial outcome")
            detail = diagnose.row(r, pairs["parent"], None, i + 1, k)
            require(detail["same_prefix_state"], "paired pickup prefix")
            row.update(
                {
                    k: result,
                    k + "_steps": len(ep["actions"]),
                    k + "_stage": diagnose.category(ep),
                    k + "_first_change": detail["first_difference_from_selected"],
                    k + "_grasped": ep["milestones"].get("grasped"),
                    k + "_lifted": ep["milestones"].get("lifted"),
                    k + "_entered": ep["milestones"].get("entered"),
                    k + "_warning": r["end"],
                    **{
                        k + "_" + field: detail[field]
                        for field in ("camera_last5", "peg_last5", "best_gap_mm", "best_command")
                    },
                }
            )
            if k in data["direct"]:
                name, slot = carry.route(choice["rules"][k], x)
                direct = data["direct"][k]
                require(slot == direct["slots"][i], "branch check")
                row[k + "_measurement"] = name
                row[k + "_slot"] = slot
                row[k + "_matched"] = int(direct["matched"][i])
        yield row


def changes(rows, mode):
    result = []
    keys = sorted({(r[mode + "_measurement"], r[mode + "_slot"]) for r in rows})
    for name, slot in keys:
        branch = [r for r in rows if r[mode + "_measurement"] == name]
        gains = sum(r[mode] == "W" and r["parent"] != "W" for r in branch)
        losses = sum(r[mode] != "W" and r["parent"] == "W" for r in branch)
        result.append(
            {
                "rule": mode,
                "measurement": name,
                "slot": slot,
                "starts": len(branch),
                "parent_wins": sum(r["parent"] == "W" for r in branch),
                "wins": sum(r[mode] == "W" for r in branch),
                "gains": gains,
                "losses": losses,
                "net": gains - losses,
                "matched": sum(r[mode + "_matched"] for r in branch),
                "unchanged_actions": sum(r[mode + "_first_change"] is None for r in branch),
            }
        )
    require(sum(r["starts"] for r in result) == len(rows), "exhaustive pickup branches")
    return result


def mechanics(rows, observed):
    """Compare tilt only on layouts where both policies are still holding the peg."""
    cases = [r for r in rows if r["double_slot"]]
    require(len(observed) == 2 * len(cases), "two pickup observations per changed case")
    groups = {}
    for i, row in enumerate(cases):
        pair = observed[2 * i : 2 * i + 2]
        for k, r in zip(("parent", "double"), pair, strict=True):
            require(
                int(r["layout"]) == row["layout"]
                and int(r["seed"]) == row["seed"]
                and r["program"] == k
                and r["category"] == row[k + "_stage"]
                and int(r["slot"]) == (row["double_slot"] if k == "double" else 0)
                and r["measurement"] == row["double_measurement"]
                and [int(r[a]) for a in ("volume_cm3", "reach_mm")]
                == [row["volume_cm3"], row["reach_mm"]],
                "linked pickup observations",
            )
        groups.setdefault(row["double_measurement"], []).append(pair)
    output = {}
    for key, pairs in groups.items():
        aligned = [pair for pair in pairs if all(r["held_74"] == "1" for r in pair)]
        result = {"starts": len(pairs), "both_held": len(aligned)}
        for j, k in enumerate(("parent", "double")):
            angles = [float(p[j]["down_deg_74"]) for p in aligned]
            result[k] = {
                "held_74": sum(p[j]["held_74"] == "1" for p in pairs),
                "fit_and_held_74": sum(p[j]["held_74"] == p[j]["fit_74"] == "1" for p in pairs),
                "paired_tilt": round(median(angles), 3) if angles else None,
                "paired_fits": sum(p[j]["fit_74"] == "1" for p in aligned),
                "stages": dict(Counter(p[j]["category"] for p in pairs)),
            }
        output[key] = result
    return output


def content():
    lock = logs.read(d.LOCK)
    selection = logs.read(d.RECEIPTS["search"])
    test = logs.read(d.RECEIPTS["assessment"])
    require(
        test["previous"] == logs.digest(selection) and selection["previous"] == logs.digest(lock),
        "pickup report order",
    )
    return lock, selection, test


def misses(rows, name):
    remaining = [row for row in rows if row[name] != "W"]
    return {
        "total": len(remaining),
        "warning": sum(r[name + "_warning"] is not None for r in remaining),
        "camera_last5": sum(r[name + "_camera_last5"] for r in remaining),
        "peg_last5": sum(r[name + "_peg_last5"] for r in remaining),
        "all_miss": sum(all(r[k] != "W" for k in LABELS) for r in remaining),
        "by_first_match": dict(Counter(r["double_measurement"] for r in remaining)),
        "by_stage": dict(Counter(r[name + "_stage"] for r in remaining)),
    }


def grip_by_lift(record, original):
    """Exploratory cross-tabulation of existing attempts on the same switched starts."""
    data = record["data"]
    rows = data["results"]
    n = len(data["cases"])
    require(
        n
        and rows["rear_mm"]["changed"] == rows["rise_mm"]["changed"] == n
        and rows["height10"]["changed"] == rows["ramp"]["changed"] == 0,
        "only offset and lift vary in this analysis",
    )
    baseline = ablate.subset(original, [i - 1 for i, *_ in data["cases"]])
    lift = rows["rear_mm"]["score"]
    offset = rows["rise_mm"]["score"]
    full = data["full"]
    short_lift = stats.successes(full) - stats.successes(lift)
    original_lift = stats.successes(offset) - stats.successes(baseline)
    cross = stats.contrasts((short_lift - original_lift)[None, :])
    marks = [r["outcomes"] for r in (baseline, lift, offset, full)]
    return {
        "n": n,
        "wins": [[baseline["wins"], lift["wins"]], [offset["wins"], full["wins"]]],
        "offset_at_original_lift": run.difference(offset, baseline),
        "lift_at_original_offset": run.difference(lift, baseline),
        "interaction": {k: cross[k] for k in ("delta", "interval")},
        "patterns": dict(Counter("".join(t) for t in zip(*marks, strict=True))),
    }


def restored_rows(record, original):
    """Keep the original panel number, even when both branches choose one edit."""
    data = record["data"]
    for j, (layout, seed, branch, slot) in enumerate(data["cases"]):
        yield {
            "layout": layout,
            "seed": seed,
            "branch": branch,
            "slot": slot,
            "parent": original["outcomes"][layout - 1],
            "double": data["full"]["outcomes"][j],
            **{"restore_" + k: r["score"]["outcomes"][j] for k, r in data["results"].items()},
        }


def build(dest, root):
    check.grip_check(False)
    lock, selection, test = content()
    fields = check.field_check(d.HERE / "ablation", lock, selection, test)
    choice, data = selection["data"], test["data"]
    rows = list(test_rows(root / "assessment", lock["plan"], choice, data))
    with carry.OUT.open(newline="") as stream:
        obs = list(csv.DictReader(stream))
    branches = [row for mode in ("single", "double") for row in changes(rows, mode)]
    summary_rows = summary.accounting({"search": selection, "assessment": test, "ablation": fields})
    selected = data["preferred"]
    report = {
        "registration": logs.digest(lock),
        "selection": logs.digest(selection),
        "assessment": logs.digest(test),
        "ablation": logs.digest(fields),
        "grip_by_lift": grip_by_lift(fields, data["policies"]["parent"]),
        "fields": {
            name: {k: v for k, v in r.items() if k != "score"}
            for name, r in fields["data"]["results"].items()
        },
        "preferred": selected,
        "rules": choice["rules"],
        "regions": list(regions(choice)),
        "branches": branches,
        "validation": {k: r["wins"] for k, r in choice["validation"].items()},
        "test": {k: r["wins"] for k, r in data["policies"].items()},
        "comparisons": data["comparisons"],
        "stages": {k: dict(Counter(row[k + "_stage"] for row in rows)) for k in data["policies"]},
        "before_74": mechanics(rows, obs),
        "misses": misses(rows, selected),
        "cost": summary_rows,
    }
    for k, r in report["comparisons"].items():
        a, b = k.split("/")
        require(r == run.difference(data["policies"][a], data["policies"][b]), "pickup interval")
    _csv(dest / "trials.csv", list(history(choice)))
    _csv(dest / "training.csv", list(panels(lock["plan"], choice)))
    _csv(dest / "regions.csv", report["regions"])
    _csv(
        dest / "validation.csv",
        [
            {
                "layout": j + 1,
                "seed": s,
                **{k: r["outcomes"][j] for k, r in choice["validation"].items()},
            }
            for j, s in enumerate(lock["plan"]["groups"][0]["validate"])
        ],
    )
    _csv(dest / "test.csv", rows)
    if fields["data"]["cases"]:
        _csv(dest / "ablation.csv", list(restored_rows(fields, data["policies"]["parent"])))
    _csv(dest / "branches.csv", branches)
    _csv(dest / "cost.csv", summary_rows)
    logs.write(dest / "summary.json", report)
    for k, source in run.restore(choice).items():
        require(sandbox.identifier(source) == data["policies"][k]["policy"], "same pickup program")
        (dest / f"{k}.py.txt").write_bytes(source)
        if k == selected:
            (dest / "preferred.py.txt").write_bytes(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "unused pickup results folder")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        folder = Path(tmp) / "results"
        folder.mkdir()
        build(folder, args.root)
        if args.verify:
            require(
                {p.name: p.read_bytes() for p in folder.iterdir()}
                == {p.name: p.read_bytes() for p in args.out.iterdir()},
                "identical pickup exports",
            )
        else:
            folder.rename(args.out)
    print("Verified" if args.verify else "Wrote", args.out)


if __name__ == "__main__":
    main()
