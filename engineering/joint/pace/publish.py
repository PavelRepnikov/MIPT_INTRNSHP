"""Report timing outcomes, their protected prefix, and exploratory pre-push alignment."""

import argparse
import csv
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median

from evaluator import sandbox
from report.diagnostics import _csv
from search import logs

from .. import check, diagnose, summary
from ..policy import require
from . import design as d
from . import run

OUT = d.HERE / "results"
LABELS = {
    "prior": "Prior controller",
    "repaired_prior": "Prior + opening repair",
    "challenger": "Challenger",
    "parent": "Challenger + opening repair",
    "wait": "Always wait five",
    "feedback": "Wait for alignment",
    "learned": "Learned timing",
}
TIMED = ("learned", "feedback", "wait")
BANDS = ("Under 3 mm", "3 to <12 mm", "12 to <20 mm", "20 mm or more", "Unavailable")
MILESTONE = {
    **diagnose.FAILURE,
    "no_entry": "Target found, no entry",
    "missing": "Lift without a target",
}


def band(lag):
    if lag is None:
        return BANDS[-1]
    return BANDS[sum(lag >= x for x in (3, 12, 20))]


def content():
    lock = logs.read(d.LOCK)
    choice = logs.read(d.RECEIPTS["search"])
    test = logs.read(d.RECEIPTS["assessment"])
    development = logs.read(d.HERE / "development.json")
    observations = logs.read(d.HERE / "observations.json")
    require(
        lock["calibration"] == development["panel"]
        and logs.digest(test) == observations["panel"]
        and logs.digest(lock) == observations["registration"] == development["registration"]
        and choice["previous"]
        == logs.digest([logs.digest(lock), logs.digest(logs.read(d.main.RECEIPTS["assessment"]))])
        and test["previous"] == logs.digest(choice)
        and test["data"]["preferred"] == choice["data"]["preferred"]
        and observations["policy"] == lock["programs"]["parent"]
        and development["policy"] == lock["programs"]["challenger"]
        and [row["seed"] for row in development["rows"]] == lock["plan"]["groups"][0]["screen"]
        and [row["seed"] for row in observations["rows"]] == lock["plan"]["assessment"],
        "timing inputs",
    )
    return lock, choice, test, development, observations


def trials(chosen):
    fields = chosen["choice"]["learned"]["pace"]
    for panel in ("screen", "validate"):
        for r in chosen[panel]:
            yield {
                "panel": panel,
                "slot": r["slot"],
                "origin": r["origin"],
                "parent": r["parent"],
                "learned": int(r["slot"] == chosen["choice"]["learned"]["slot"]),
                "preferred": int(r["slot"] == chosen["choice"]["preferred"]["slot"]),
                **(r["pace"] or dict.fromkeys(fields)),
                **summary.compact(r),
                "outcomes": r["outcomes"],
            }


def pairs(root, observations, policies):
    folder = root / "assessment"
    for j, reading in enumerate(observations):
        s = reading["seed"]
        trials = {k: diagnose.trajectory(folder, s, p["policy"]) for k, p in policies.items()}
        parent = trials["parent"]
        require(
            logs.digest(parent["episode"]) == reading["episode"]
            and reading["success"] == int(policies["parent"]["outcomes"][j] == "W"),
            "replayed parent",
        )
        y, z = reading["error_mm"] or (None, None)
        row = {
            "layout": j + 1,
            "seed": s,
            "target": int(reading["target"]),
            "wrist_fit": int(reading["updated"]),
            "side_mm": y,
            "vertical_mm": z,
            "lag_mm": reading["lag_mm"],
            "band": band(reading["lag_mm"]),
        }
        for k, data in trials.items():
            ep = data["episode"]
            row[k] = policies[k]["outcomes"][j]
            require((row[k] == "W") == (ep["outcome"] == "success"), "matched timing wins")
            row[k + "_steps"] = len(ep["actions"])
            row[k + "_entered"] = ep["milestones"].get("entered")
            if k in TIMED:
                other = parent["episode"]
                same = all(
                    ep[f][:stop] == other[f][:stop]
                    for f, stop in (("actions", 81), ("state_hashes", 82))
                )
                change, matched = diagnose.divergence(parent, data)
                row[k + "_same_through_81"] = int(same)
                row[k + "_first_change"] = change
                row[k + "_matched_until_change"] = int(matched)
        final = diagnose.row(trials["learned"], parent, None, j + 1, "learned")
        # A failed pickup takes precedence. Split lifted attempts with no entry
        # according to whether the parent had a transport target.
        reason = final["category"]
        row["learned_category"] = (
            "missing" if reason == "no_entry" and not row["target"] else reason
        )
        for field in (
            "grasped",
            "lifted",
            "camera_last5",
            "peg_last5",
            "best_gap_mm",
            "best_command",
        ):
            row["learned_" + field] = final[field]
        row["learned_recovery"] = int(final["eligible_after"] is not None)
        row["programs_succeeded"] = sum(row[name] == "W" for name in policies)
        yield row


def indicators(table, policies):
    outcomes = {}
    for k, scores in policies.items():
        durations = [r[k + "_steps"] for r in table if r[k] == "W"]
        entry = {
            **summary.compact(scores),
            "median_commands_on_wins": median(durations) if durations else None,
            "entered": sum(r[k + "_entered"] is not None for r in table),
        }
        if k in TIMED:
            times = [r[k + "_first_change"] for r in table if r[k + "_first_change"] is not None]
            entry.update(
                changed=len(times),
                earliest=min(times, default=None),
                prefix_mismatches=sum(1 - r[k + "_same_through_81"] for r in table),
                mismatched_states=sum(1 - r[k + "_matched_until_change"] for r in table),
            )
        require(len(durations) == scores["wins"] and sum(durations) == scores["win_steps"], k)
        outcomes[k] = entry
    return outcomes


def residual(table):
    """Characterize misses after selection, without treating any label as a cause."""
    failed = [r for r in table if r["learned"] != "W"]
    groups = Counter(r["learned_category"] for r in failed)
    return {
        "misses": len(failed),
        "groups": {k: groups[k] for k in MILESTONE if k != "success"},
        "all_failed": sum(not r["programs_succeeded"] for r in failed),
        "recovery": sum(r["learned_recovery"] for r in table),
        **{
            f: sum(r[f] for r in failed)
            for f in ("learned_camera_last5", "learned_peg_last5", "activated")
        },
    }


def by_alignment(table):
    result = []
    for name in BANDS:
        rows = [r for r in table if r["band"] == name]
        if not rows:
            continue
        result.append(
            {
                "band": name,
                "layouts": len(rows),
                **{
                    k: sum(row[k] == "W" for row in rows)
                    for k in ("parent", "wait", "feedback", "learned")
                },
                "gains": sum(row["learned"] == "W" and row["parent"] != "W" for row in rows),
                "losses": sum(row["learned"] != "W" and row["parent"] == "W" for row in rows),
            }
        )
    return result


def build(folder, root):
    lock, selection, assessed, development, observations = content()
    costs = summary.accounting({"timing search": selection, "independent test": assessed})
    result = assessed["data"]
    chosen = selection["data"]
    table = list(pairs(root, observations["rows"], result["policies"]))
    decisions = logs.read(d.HERE / "decisions.json")
    check.check_decisions(decisions, observations, chosen, result["policies"])
    timing = {r["seed"]: r for r in decisions["rows"]}
    for row in table:
        detail = timing.get(row["seed"])
        readings = detail["readings"] if detail else []
        if detail:
            identifier = result["policies"]["learned"]["policy"]
            episode = diagnose.trajectory(root / "assessment", row["seed"], identifier)["episode"]
            require(
                logs.digest(episode) == detail["episode"]
                and len(episode["actions"]) - 81 == detail["commands_checked"],
                "decision replay",
            )
        row["activated"] = int(bool(detail))
        row["extra_fits_tried"] = sum(r["fit"] is not None for r in readings)
        row["extra_fits_accepted"] = sum(r["fit"] is True for r in readings)
        row["timed_drive_start"] = detail["drive"] if detail else None
        row["last_offset_mm"] = max(map(abs, readings[-1]["error_mm"])) if detail else None
    alignment = by_alignment(table)
    report = {
        "registration": logs.digest(lock),
        "selection": logs.digest(selection),
        "assessment": logs.digest(assessed),
        "development": logs.digest(development),
        "observations": logs.digest(observations),
        "decisions": logs.digest(decisions),
        "choice": chosen["choice"],
        "preferred": result["preferred"],
        "outcomes": indicators(table, result["policies"]),
        "comparisons": result["comparisons"],
        "alignment": alignment,
        "residual": residual(table),
        "cost": costs,
    }
    for k, data in {
        "trials": trials(chosen),
        "test": table,
        "alignment": alignment,
        "cost": costs,
    }.items():
        _csv(folder / f"{k}.csv", list(data))
    logs.write(folder / "summary.json", report)
    sources = run.programs(d.bases(), chosen["choice"])
    for k in ("learned", "wait", "feedback", "preferred"):
        which = chosen["preferred"] if k == "preferred" else k
        source = sources[which]
        require(sandbox.identifier(source) == result["policies"][which]["policy"], "timing export")
        with (folder / f"{k}.py.txt").open("xb") as handle:
            handle.write(source)


def materials(folder, videos):
    _, choice, tested, development, observations = content()
    report = logs.read(folder / "results/summary.json")
    decisions = logs.read(folder / "decisions.json")
    require(
        report["assessment"] == videos["pace"] == logs.digest(tested)
        and report["selection"] == logs.digest(choice)
        and report["development"] == logs.digest(development)
        and report["observations"] == logs.digest(observations)
        and report["decisions"] == logs.digest(decisions)
        and report["preferred"] == tested["data"]["preferred"]
        and report["comparisons"] == tested["data"]["comparisons"],
        "same timing test",
    )
    with (folder / "results/test.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    measurements = []
    for row, item in zip(rows, observations["rows"], strict=True):
        require(int(row["seed"]) == item["seed"], "timing layout order")
        measurements.append(
            [
                item["seed"],
                item["lag_mm"],
                item["updated"],
                item["error_mm"],
                int(row["learned_first_change"]) if row["learned_first_change"] else None,
            ]
        )
    return {
        "labels": LABELS,
        "milestones": MILESTONE,
        "categories": [row["learned_category"] for row in rows],
        "report": report,
        "history": list(trials(choice["data"])),
        "outcomes": {k: v["outcomes"] for k, v in tested["data"]["policies"].items()},
        "measurements": measurements,
        "decisions": {r["seed"]: r for r in decisions["rows"]},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "new destination")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        folder = Path(tmp) / "results"
        folder.mkdir()
        build(folder, args.root)
        if args.verify:
            require(
                {p.name: p.read_bytes() for p in folder.iterdir()}
                == {p.name: p.read_bytes() for p in args.out.iterdir()},
                "timing results",
            )
        else:
            folder.rename(args.out)
    print("Verified" if args.verify else "Wrote", args.out)


if __name__ == "__main__":
    main()
