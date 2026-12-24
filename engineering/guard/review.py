"""Audit both comparisons with standard Python. Use --intervals to include NumPy draws."""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Support the independent review directory with python -I -S guard/review.py.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from guard import check, details, exposure, metrics, planning, trajectory
from guard.analysis import MISSING
from guard.scoring import FAULTS, GAP, KNOWN, WIN, require
from guard.sourcecheck import HERE, compressed, digest, read


def inventory(root):
    listing = root / "SHA256SUMS"
    expected = set()
    for line in listing.read_text().splitlines():
        sha, name = line.split("  ", 1)
        p = root / name
        require(
            re.fullmatch(r"[a-zA-Z0-9._/-]+", name)
            and p.resolve().is_relative_to(root.resolve())
            and p.relative_to(root).as_posix() == name
            and name not in expected
            and not p.is_symlink()
            and p.is_file()
            and check.sha(p) == sha,
            "review file " + name,
        )
        expected.add(name)
    actual = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and p != listing and "__pycache__" not in p.parts
    }
    require(expected == actual, "review file inventory")


def separation(base=HERE):
    """Check disjoint sources, full seed reserves and realized layouts across experiments."""
    case = base / "case"
    fixed = read(case / "registration.json")
    plan = read(base / "registration.json")["plan"]
    catalogue = read(base / "catalogue.json")
    reserved = "recovery/" + str(fixed["slot"])
    parents, excluded = catalogue["parents"], catalogue["excluded"]
    blocked = {r["policy"] for r in excluded} | set(fixed["policies"].values())
    require(
        fixed["policies"]["parent"] in {r["policy"] for r in excluded}
        and all(r["family"] == reserved for r in excluded)
        and all(r["policy"] not in blocked and r["family"] != reserved for r in parents),
        "reserved fixed family",
    )
    seeds = [
        *fixed["schedule"]["scenes"],
        *map(int, plan["controls"]),
        *plan["survey"],
        *plan["test"],
    ]
    require(len(seeds) == len(set(seeds)), "overlapping seed reserves")
    layouts = [r["layout"] for r in read(base / "panels.json")["data"]["measurements"]]
    for root in (case, base):
        layouts.extend(h for h in read(root / "assessment.json")["data"]["layouts"] if h)
    require(len(layouts) == len(set(layouts)), "overlapping physical layouts")


def media(base, summary):
    folder = base / "videos"
    index = read(folder / "index.json")
    examples = summary["results"]["examples"]
    require(
        index["examples"] == examples and index["receipt"] == summary["receipts"]["test"],
        "example receipt",
    )
    groups = {}
    for category, ref in examples.items():
        if ref:
            key = (170, ref) if base != HERE else tuple(ref)
            groups.setdefault(key, []).append(category)
    require(list(groups) == [(r["slot"], r["index"]) for r in index["clips"]], "example order")
    scenes = read(base / "assessment.json")["data"]["scenes"]
    expected = {"index.json"}
    for r in index["clips"]:
        info = r["grid"]
        programs = r["programs"]
        require(
            r["scene"] == scenes[r["index"] - 1]
            and groups[r["slot"], r["index"]] == r["categories"]
            and info["fps"] == 20
            and info["frames"] == 21 + max(programs[k]["steps"] for k in info["roles"])
            and r["playbacks"] == len({p["policy"] for p in programs.values()}),
            "video assignment",
        )
        for asset in (info, *programs.values()):
            name = asset["file"]
            require(
                re.fullmatch(r"[a-z0-9-]+\.mp4", name)
                and check.sha(folder / name) == asset["sha256"],
                "movie bytes",
            )
            expected.add(name)
            if "program" in asset:
                program = asset["program"]
                require(
                    re.fullmatch(r"[a-z0-9-]+\.py\.txt", program)
                    and "candidate:" + check.sha(folder / program) == asset["policy"],
                    "movie source",
                )
                expected.add(program)
    require({p.name for p in folder.iterdir()} == expected, "video coverage")
    return len(groups)


FIELDS = ("actions", "state_hashes", "milestones", "reset_sensor_hash", "outcome")


def check_change(row):
    """Derive the native transition from the two outcomes before counting flags."""
    old, new = row["before"], row["after"]
    flags = [row[k + "_changed"] for k in FIELDS]
    same = row["classification"] == "exact"
    if not new:
        require(
            row["classification"] == "missing"
            and not any([*flags, row["fresh_identity"], row["after_steps"], row["native_changed"]]),
            "missing repetition",
        )
        return
    require(
        new in KNOWN - {GAP}
        and row["classification"] in {"exact", "runtime", "unexplained"}
        and row["native_changed"] == str((old == WIN) != (new == WIN))
        and row["outcome_changed"] == str(old != new)
        and set(flags) <= {"True", "False"}
        and (not same or ("True" not in flags and row["before_steps"] == row["after_steps"])),
        "repeated outcome and changes",
    )


def verify_stage(folder, base, stage, summary, rows):
    """Match comparisons to each original run and each first repetition, including duplicates."""
    by_path = {}
    panels = defaultdict(list)
    for r in check.table(base / "results" / (stage + ".csv.xz")):
        panels[int(r["slot"]), r["role"]].append(r["outcome"])
        if r["outcome"] not in MISSING:
            path = f"{stage}/{check.SIMULATOR}/{int(r['slot']):04}/{r['role']}/{r['scene']}.json"
            by_path[path] = r
    unique = {}
    path = folder / (stage + ".json.xz")
    packets = compressed(path)
    for r in rows:
        check_change(r)
        first = by_path.pop(r["original"])
        panel = panels[int(first["slot"]), first["role"]]
        panel[int(first["index"]) - 1] = r["after"] or GAP
        key = digest([stage, check.SIMULATOR, first["policy"], int(first["scene"])])
        require(
            key == r["key"]
            and r["before"] == first["outcome"]
            and r["before_steps"] == first["steps"]
            and first["scene"] == r["scene"]
            and r["policy"] == first["policy"]
            and r["first"] == str(key not in unique),
            "replay address",
        )
        packet = packets[key]
        if key not in unique:
            unique[key] = r
            if "pending" in packet:
                require(
                    packet == {"pending": key}
                    and not any((r["after"], r["elapsed_s"], r["rounded_channels"])),
                    "charged replay gap",
                )
            else:
                require(
                    packet["original"] == first["record"]
                    and ("record" in packet) == (r["classification"] != "exact")
                    and r["after"],
                    "replay base",
                )
                capture = packet.get("record", packet)["capture"]
                clock = packet["record"]["episode"] if "record" in packet else packet["clock"]
                require(
                    r["rounded_channels"] == str(capture["rounded_channels"])
                    and 0 <= capture["rounded_channels"] <= 8
                    and r["elapsed_s"] == str(clock["elapsed_s"])
                    and 0 <= clock["elapsed_s"] < float("inf"),
                    "repeated reset and clock",
                )
                if "record" in packet:
                    fresh = packet["record"]
                    require(
                        digest(fresh) == packet["digest"]
                        and fresh["episode"]["outcome"] == r["after"]
                        and len(fresh["episode"]["actions"]) == int(r["after_steps"]),
                        "changed repetition",
                    )
        else:
            require(not r["elapsed_s"], "duplicate execution time")
        require(
            all(
                r[k] == unique[key][k]
                for k in ("after", "after_steps", "fresh_identity", "rounded_channels")
            )
            and (r["classification"] == "exact") == (r["original_identity"] == r["fresh_identity"]),
            "repeat consistency",
        )
    changed = [r for r in rows if r["native_changed"] == "True"]
    require(
        not by_path
        and unique.keys() == packets.keys()
        and summary["executions_reserved"] == len(unique)
        and summary["executions_completed"] == sum(bool(r["after"]) for r in unique.values())
        and summary["actions"] == sum(int(r["after_steps"] or "0") for r in unique.values())
        and summary["elapsed_s_sum"] == sum(float(r["elapsed_s"] or "0") for r in unique.values())
        and summary["comparisons"] == len(rows)
        and summary["native_changed"] == len(changed)
        and summary["unique_native_changed"] == len({r["key"] for r in changed})
        and summary["original_only_wins"] == sum(r["before"] == WIN for r in changed)
        and summary["repeat_only_wins"] == sum(r["after"] == WIN for r in changed)
        and summary["changed"]
        == {k: sum(r[k + "_changed"] == "True" for r in rows) for k in FIELDS}
        and summary["classifications"] == dict(Counter(r["classification"] for r in rows))
        and summary["sha256"] == check.sha(path)
        and summary["timing"] == read(folder / (stage + "-timing.json")),
        "repetition counts",
    )
    return dict(panels)


def paired(before, after):
    observed = [(x, y) for x, y in zip(before, after, strict=True) if GAP not in (x, y)]
    return {
        "paired": len(observed),
        "wins": sum(y == WIN for x, y in observed),
        "faults": sum(y in FAULTS for x, y in observed),
        "lost": sum(x == WIN and y != WIN for x, y in observed),
        "converted": sum(x in FAULTS and y == WIN for x, y in observed),
    }


def diagnostics(decisions, repeated):
    """Reconstruct eligibility and each round choice from the repeated eight-start panels."""
    gates, choices = Counter(), Counter()
    for row in decisions:
        s = row["slot"]
        before = repeated["parents"][s, "parent"]
        candidates, uncertain = {}, set()
        for rule in planning.RULES:
            for i in range(1, planning.ROUNDS + 1):
                name = f"{rule}{i}"
                original = row["proposals"][name]
                after = repeated["repairs"][s, name]
                candidates[name] = {"policy": original["policy"], "outcomes": after}
                if not original["policy"]:
                    gates["unavailable"] += 1
                elif GAP in before or GAP in after:
                    gates["unverified"] += 1
                    uncertain.add(rule)
                else:
                    same = planning.gate(before, after) == original["gate"]
                    gates["match" if same else "changed"] += 1
        selected = planning.choose(before, candidates)
        for rule, chosen in row["choices"].items():
            status = "match" if chosen == selected[rule] else "changed"
            choices["unverified" if rule in uncertain else status] += 1
    return {"gates": dict(gates), "choices": dict(choices)}


def repeat_results(base, repeated):
    """Keep deployment fixed for the test even if a repeated selection would change."""
    test = repeated["test"]
    if "parents" not in repeated:
        return {
            "paired_outcomes": {
                role: paired(test[slot, "parent"], seq) for (slot, role), seq in test.items()
            }
        }
    data = read(base / "deployment.json")["data"]
    families = {r["slot"]: r["family"] for r in read(base / "catalogue.json")["parents"]}
    blocks = []
    for group in data["assignments"]:
        slot = group["slot"]
        files = {p["policy"]: test[slot, p["name"]] for p in group["programs"]}
        outcomes = {role: files[policy] for role, policy in group["entries"].items()}
        blocks.append({**group, "outcomes": outcomes, "family": families[slot]})
    return {
        "diagnostics": diagnostics(data["decisions"], repeated),
        "original_deployments_with_repeated_tests": metrics.estimate(blocks, intervals=False),
    }


def replication(base, summary):
    folder = base / "replication"
    info = read(folder / "manifest.json")
    require(
        info["workers"] == 4
        and info["study"] == summary["study"]
        and info["registration"] == summary["registration"]
        and info["receipts"] == summary["receipts"],
        "repetition receipt",
    )
    by_stage = defaultdict(list)
    with (folder / "comparisons.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            by_stage[row["stage"]].append(row)
    outcomes = json.loads((folder / "summary.json").read_bytes())
    report = outcomes.pop("stages")
    require(
        report.keys() == set(summary["receipts"]) - {"survey"}
        and not by_stage.keys() - report.keys(),
        "repetition stages",
    )
    repeated = {
        stage: verify_stage(folder, base, stage, values, by_stage[stage])
        for stage, values in report.items()
    }
    require(outcomes == repeat_results(base, repeated), "repeated decisions and assessment")
    return sum(r["executions_completed"] for r in report.values())


def verify(base, *, intervals=False):
    lock = read(base / "registration.json")
    for name, value in lock["inputs"].items():
        if name.startswith("guard/"):
            require(check.sha(HERE.parent / name) == value, "registered file " + name)
    summary = check.verify(base, intervals=intervals)
    positions = trajectory.verify(base)
    videos = media(base, summary)
    repeats = replication(base, summary)
    print(
        summary["study"],
        summary["work"]["test"]["observed"],
        "assessment runs,",
        repeats,
        "repetitions,",
        positions["recordings"],
        "distance replays,",
        videos,
        "video examples",
    )
    return summary["results"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intervals", action="store_true")
    args = parser.parse_args()
    if (HERE.parent / "SHA256SUMS").is_file():
        inventory(HERE.parent)
    fixed = verify(HERE / "case")
    print("Fixed skill-preserving recovery", fixed["skill_preserving_recovery"])
    study = verify(HERE, intervals=args.intervals)
    separation()
    exposure.describe()
    details.verify()
    primary = study["estimates"]["success"]["focused-open"]
    print(
        f"Focused minus Open {primary['effect_pp']:+.4f} pp. Exact p = {primary['randomization']['p']:.6g}"
    )
    if not args.intervals:
        print("Use --intervals with NumPy to recompute the crossed intervals.")


if __name__ == "__main__":
    main()
