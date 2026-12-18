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

from guard import check, details, trajectory
from guard.analysis import MISSING
from guard.scoring import require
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


def verify_stage(folder, base, stage, summary, rows):
    """Match comparisons to each original run and each first repetition, including duplicates."""
    by_path = {}
    for r in check.table(base / "results" / (stage + ".csv.xz")):
        if r["outcome"] not in MISSING:
            path = f"{stage}/{check.SIMULATOR}/{int(r['slot']):04}/{r['role']}/{r['scene']}.json"
            by_path[path] = r
    unique = {}
    path = folder / (stage + ".json.xz")
    packets = compressed(path)
    for r in rows:
        first = by_path.pop(r["original"])
        key = digest([stage, check.SIMULATOR, first["policy"], int(first["scene"])])
        require(
            key == r["key"]
            and r["before"] == first["outcome"]
            and r["before_steps"] == first["steps"]
            and first["scene"] == r["scene"]
            and r["policy"] == first["policy"]
            and (r["first"] == "True") == (key not in unique),
            "replay address",
        )
        packet = packets[key]
        if key not in unique:
            unique[key] = r
            if "pending" in packet:
                require(packet == {"pending": key} and not r["after"], "charged replay gap")
            else:
                require(packet["original"] == first["record"], "replay base")
        require(
            (r["after"], r["after_steps"], r["fresh_identity"])
            == tuple(unique[key][k] for k in ("after", "after_steps", "fresh_identity"))
            and (r["classification"] == "exact") == (r["original_identity"] == r["fresh_identity"]),
            "repeat consistency",
        )
    fields = ("actions", "state_hashes", "milestones", "reset_sensor_hash", "outcome")
    require(
        not by_path
        and unique.keys() == packets.keys()
        and summary["executions_reserved"] == len(unique)
        and summary["executions_completed"] == sum(bool(r["after"]) for r in unique.values())
        and summary["actions"] == sum(int(r["after_steps"] or "0") for r in unique.values())
        and summary["comparisons"] == len(rows)
        and summary["native_changed"] == sum(r["native_changed"] == "True" for r in rows)
        and summary["changed"]
        == {k: sum(r[k + "_changed"] == "True" for r in rows) for k in fields}
        and summary["classifications"] == dict(Counter(r["classification"] for r in rows))
        and summary["sha256"] == check.sha(path)
        and summary["timing"] == read(folder / (stage + "-timing.json")),
        "repetition counts",
    )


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
    report = json.loads((folder / "summary.json").read_bytes())["stages"]
    require(
        report.keys() == set(summary["receipts"]) - {"survey"}
        and not by_stage.keys() - report.keys(),
        "repetition stages",
    )
    for stage, values in report.items():
        verify_stage(folder, base, stage, values, by_stage[stage])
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
    details.verify()
    primary = study["estimates"]["success"]["focused-open"]
    print(
        f"Focused minus Open {primary['effect_pp']:+.4f} pp. Exact p = {primary['randomization']['p']:.6g}"
    )
    if not args.intervals:
        print("Use --intervals with NumPy to recompute the crossed intervals.")


if __name__ == "__main__":
    main()
