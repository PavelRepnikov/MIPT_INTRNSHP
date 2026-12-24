"""Cross-check selected-program exceptions against public reset measurements.

The default reads recorded measurements. --measure regenerates them with the
original NumPy vision helpers. Neither mode runs a generated program.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from . import verify_raw as raw
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import verify_raw as raw

require = raw.require
FOLDER = raw.HERE / "inspection"
STAGES = raw.STAGES


def measure(frame):
    helpers = raw.HERE / "helpers" if raw.DATA != raw.HERE.parent else raw.DATA.parent
    if str(helpers) not in sys.path:
        sys.path.insert(0, str(helpers))
    from evaluator import protocol, vision

    obs = protocol.decode(frame, False)
    require(protocol.encode(obs, False) == frame, "sensor encoding")
    lm = vision.landmarks(obs, "peg")
    face = lm is not None and lm["face"] is not None
    target = lm is not None and lm["target"] is not None
    square = face and vision.peg_opening(obs, lm["face"], lm["half"], square=True) is not None
    return tuple(map(int, (lm is not None, face, target, square)))


def location(stage, path, selected):
    """Only the deployed slot at its actual checkpoint, even if an earlier slot had equal code."""
    fields = path.split("/")
    job = "/".join(fields[1:4])
    choice = selected[job]
    if stage == "search" and int(fields[5]) != choice["slot"]:
        return None
    if stage == "validation" and int(fields[4]) != choice["checkpoint"]:
        return None
    return job


def inputs(stage, source, selected, scenes, programs, readings):
    """Check that the helper sees exactly the frame delivered to each selected program."""
    frames, episodes = {}, {}
    for path, member in raw.members(stage, source, frames=True):
        if path.endswith(".bin"):
            require(hashlib.sha256(member[32:]).digest() == member[:32], "saved frame digest")
            frames[int(Path(path).stem)] = member[96:]
        elif path.endswith("/program.py"):
            job = location(stage, path, selected)
            if job:
                require(
                    "candidate:" + hashlib.sha256(member).hexdigest() == selected[job]["policy"],
                    path,
                )
                programs[job] = member.decode("utf-8").splitlines()
        elif Path(path).stem.isdigit():
            job = location(stage, path, selected)
            if job:
                record = raw.checked(member, path)
                scene = int(Path(path).stem)
                require(
                    record["policy"] == selected[job]["policy"]
                    and record["episode"]["seed"] == scene,
                    path,
                )
                require((job, scene) not in episodes, "trial identity")
                episodes[job, scene] = (
                    record["episode"]["outcome"],
                    record.get("fault", {}),
                    record["episode"]["reset_sensor_hash"],
                )
    require(
        frames.keys() == set(scenes) and len(episodes) == len(scenes) * len(selected),
        "selection panel",
    )
    for scene in scenes:
        sensor = hashlib.sha256(frames[scene]).hexdigest()
        if readings is None:
            flags = measure(frames[scene])
        else:
            flags = readings[stage, scene]
        peg, face, target, square = flags
        require(set(flags) <= {0, 1} and max(target, square) <= face <= peg, "reset measurements")
        outcomes = {}
        for job in selected:
            out, fault, observed = episodes[job, scene]
            require(observed == sensor, "effective reset sensor")
            outcomes[job] = out, fault
        yield scene, sensor, flags, outcomes


def distinct_counts(selected, outcomes):
    """Count a given controller once per layout only after checking its repeated uses."""
    by_policy = {}
    require(outcomes.keys() == selected.keys(), "selected outcomes")
    for job, (outcome, fault) in outcomes.items():
        key = selected[job]["policy"]
        sign = (outcome, fault.get("exception"), fault.get("line"))
        require(by_policy.setdefault(key, sign) == sign, "repeated program outcome")
    return Counter(item[0] for item in by_policy.values())


def describe(rows, selected, sets):
    panels = {}
    for name in STAGES:
        current = [r for r in rows if r["stage"] == name]
        comparisons = defaultdict(Counter)
        for row in current:
            group = f"target_{row['target']}_square_{row['square']}"
            comparisons[group].update(
                layouts=1,
                errors=row["errors"],
                wins=row["wins"],
                distinct_errors=row["distinct_errors"],
                distinct_wins=row["distinct_wins"],
            )
        panels[name] = {
            "layouts": len(current),
            "selected_positions": len(current) * len(selected),
            "layouts_with_errors": sum(r["errors"] > 0 for r in current),
            "layout_error_histogram": dict(sorted(Counter(r["errors"] for r in current).items())),
            "by_availability": dict(sorted(comparisons.items())),
            "errors": sum(r["errors"] for r in current),
            "wins": sum(r["wins"] for r in current),
            "distinct_positions": len(current) * len({s["policy"] for s in selected.values()}),
            "distinct_errors": sum(r["distinct_errors"] for r in current),
            "distinct_wins": sum(r["distinct_wins"] for r in current),
            "errors_with_default": sum(r["errors"] for r in current if r["target"]),
            "wins_without_default": sum(r["wins"] for r in current if not r["target"]),
            "affected_selections": len(sets[name]),
            "affected_programs": len({selected[k]["policy"] for k in sets[name]}),
        }
    return panels


def analysis(selection, panels, rows, errors):
    selected = selection["receipt"]["programs"]
    faulty = defaultdict(set)
    signatures = defaultdict(set)
    codes = Counter()
    for r in errors:
        faulty[r["stage"], r["job"]].add(r["scene"])
        signatures[r["stage"], r["job"]].add((r["exception"], r["line"]))
        if r["stage"] == "test":
            codes[r["exception"]] += 1
    sets = {k: {j for j in selected if faulty[k, j]} for k in STAGES}
    later = sets["test"]
    val = sets["validation"]
    sensitivity = []
    for scene in panels["validation"]:
        left = {j for j in val if faulty["validation", j] - {scene}}
        sensitivity.append({"omitted_scene": scene, "seen_again": len(left & later)})
    deployment = {}
    for method in raw.METHODS:
        numerator = 0
        for g in selection["groups"]:
            units = g["methods"][method]["deployed"]
            require(sum(units) == 144, "probabilities")
            numerator += sum(
                w * len(faulty["test", j]) for w, j in zip(units, g["jobs"], strict=True)
            )
        deployment[method] = (
            100 * numerator / (144 * len(selection["groups"]) * len(panels["test"]))
        )
    return {
        "selection": raw.digest(selection),
        "selections": len(selected),
        "programs": len({r["policy"] for r in selected.values()}),
        "panels": describe(rows, selected, sets),
        "validation_and_assessment": {
            "both": len(val & later),
            "validation_only": len(val - later),
            "assessment_only": len(later - val),
            "neither": len(set(selected) - val - later),
        },
        "same_class_and_line": sum(
            signatures["validation", j] == signatures["test", j] for j in later
        ),
        "omit_one_validation_layout": sensitivity,
        "assessment_exception_types": dict(sorted(codes.items())),
        "deployment_error_percent": deployment,
    }


def calculate(readings=None):
    raw.package()
    source = raw.load("replay/source.json")
    reg = raw.load("registration.json")
    selection = raw.load("selection.json")
    require(
        raw.digest(reg) == selection["receipt"]["registration"]
        and raw.digest(selection) == source["selection"],
        "original receipts",
    )
    selected = selection["receipt"]["programs"]
    panels = reg["plan"]["panels"][raw.TASK]
    repetitions = {str(row["seed"]): row["repetition"] for row in reg["plan"]["groups"]}
    rows, errors, programs = [], [], {}
    wins = Counter()
    for stage in STAGES:
        for scene, sensor, flags, outcomes in inputs(
            stage, source, selected, panels[stage], programs, readings
        ):
            peg, face, target, square = flags
            counts = Counter(r[0] for r in outcomes.values())
            distinct = distinct_counts(selected, outcomes)
            require(counts.keys() <= {"success", "truncated", "policy_error"}, "outcome types")
            rows.append(
                {
                    "stage": stage,
                    "scene": scene,
                    "sensor_sha256": sensor,
                    "peg": peg,
                    "face": face,
                    "target": target,
                    "square": square,
                    "errors": counts["policy_error"],
                    "wins": counts["success"],
                    "distinct_errors": distinct["policy_error"],
                    "distinct_wins": distinct["success"],
                }
            )
            for job, (out, fault) in outcomes.items():
                if out == "success":
                    wins[stage, job] += 1
                if out != "policy_error":
                    continue
                _, seed, arm = job.split("/")
                line = fault["line"]
                require(1 <= line <= len(programs[job]), "source location")
                errors.append(
                    {
                        "stage": stage,
                        "scene": scene,
                        "job": job,
                        "rep": repetitions[seed],
                        "arm": arm,
                        **selected[job],
                        "exception": fault["exception"],
                        "line": line,
                        "expression": programs[job][line - 1].strip(),
                    }
                )
    require(len(rows) == 114 and len(programs) == len(selected) == 96, "coverage")
    result = analysis(selection, panels, rows, errors)
    flagged = {r["job"] for r in errors if r["stage"] == "test"}
    result["selected_with_assessment_error"] = [
        {
            "job": job,
            "rep": repetitions[job.split("/")[1]],
            "trial_errors": {
                stage: sum(r["stage"] == stage and r["job"] == job for r in errors)
                for stage in STAGES
            },
            "trial_successes": {stage: wins[stage, job] for stage in STAGES},
        }
        for job in selected
        if job in flagged
    ]
    return rows, errors, result


def encode(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def audit(folder=FOLDER, *, sensors=False, write=False):
    readings = None
    if not sensors:
        require(not write, "remeasure before writing")
        with (folder / "layouts.csv").open(newline="", encoding="utf-8") as f:
            readings = {
                (r["stage"], int(r["scene"])): tuple(
                    int(r[k]) for k in ("peg", "face", "target", "square")
                )
                for r in csv.DictReader(f)
            }
    rows, errors, values = calculate(readings)
    files = {
        "layouts.csv": encode(rows),
        "exceptions.csv": encode(errors),
        "summary.json": (json.dumps(values, indent=2, allow_nan=False) + "\n").encode(),
    }
    for name, payload in files.items():
        path = folder / name
        if write:
            with path.open("xb") as f:
                f.write(payload)
        else:
            require(path.read_bytes() == payload, name)
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", action="store_true", help="Recompute public fits with NumPy")
    parser.add_argument("--write", action="store_true", help="Create the three tables once")
    args = parser.parse_args()
    values = audit(sensors=args.measure or args.write, write=args.write)
    print("Selected controller errors by panel")
    for stage, summary in values["panels"].items():
        print(stage, summary["errors"], "across", summary["layouts_with_errors"], "layouts")
    print("Validation and assessment", values["validation_and_assessment"])


if __name__ == "__main__":
    main()
