"""Join the original source for each leader with the supplemental layout outcomes."""

import argparse
import csv
import json
from pathlib import Path

from evaluator import sandbox
from experiments import records

from . import paired_view, transfer, transfer_audit

TEMPLATE = Path(__file__).with_name("transfer.html")


def _motion(path, design):
    """Keep the original, prespecified outcomes separate from later movement diagnostics."""
    if not path.is_file():
        return {}
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    expected = {
        (str(g["seed"]), role, str(s)): (g[role], g["final"])
        for g in design["roles"]
        for role in ("founder", "selected")
        for s in design["development_scenes"]
    }
    data = {}
    quantities = (
        "before_lift",
        "final_lift",
        "before_entry",
        "final_entry",
        "same_through_lift",
        "same_actions",
        "first_difference",
    )
    for r in rows:
        key = (r["seed"], r["role"], r["scene"])
        if expected.pop(key, None) != (r["before"], r["final"]):
            raise ValueError("Unexpected comparison in motion table")
        data["-".join(key)] = [
            r["changed"],
            r["reset_fit"],
            *[int(r[k]) if r[k] else None for k in quantities],
        ]
    if expected:
        raise ValueError("Incomplete motion table")
    return data


def page(directory, design, programs):
    summary = json.loads((directory / "summary.json").read_text())
    with (directory / "episodes.csv").open(newline="") as stream:
        samples = list(csv.DictReader(stream))
    trials = {(r["program"], int(r["scene"])): r for r in samples}
    if len(trials) != len(samples) or len(trials) != design["episode_cap"]:
        raise ValueError("Invalid trial coverage")
    scenes = design["development_scenes"]
    leaders = {}
    for key, source in programs.items():
        name = sandbox.identifier(source)
        if name != design["policies"][key]:
            raise ValueError(f"Different source for leader {key}")
        outcomes = []
        for scene in scenes:
            row = trials[key, scene]
            outcomes.append(
                [
                    row["outcome"],
                    int(row["steps"]) if row["steps"] else None,
                    row["lifted"] == "1",
                    row["entered"] == "1",
                    row["trace_sha256"],
                ]
            )
        leaders[key] = {"code": source.decode(), "policy": name, "samples": outcomes}
    if leaders.keys() != design["policies"].keys():
        raise ValueError("Missing or extra leader")
    files = {
        f"{key}-{scene}.mp4"
        for _, before, after, scene in summary["examples"]
        for key in (before, after)
    }
    clips = directory / "clips"
    if {p.name for p in clips.glob("*.mp4")} != files:
        raise ValueError("Clips differ from the prespecified examples")
    data = {
        "scenes": scenes,
        "jobs": design["roles"],
        "stats": summary,
        "programs": leaders,
        "motion": _motion(directory / "motion.csv", design),
        "videos": {n: records.file_hash(clips / n) for n in sorted(files)},
    }
    return paired_view.static_page(TEMPLATE, "__TRANSFER_DATA__", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new HTML beside the data and clips folder")
    parser.add_argument("--source", type=Path, default=transfer_audit.PUBLISHED)
    args = parser.parse_args()
    design, programs = transfer.frozen()
    transfer_audit.verify(design, args.source)
    result = page(args.source, design, programs)
    with args.output.open("x") as stream:
        stream.write(result)


if __name__ == "__main__":
    main()
