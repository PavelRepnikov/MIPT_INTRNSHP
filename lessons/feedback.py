"""Retrospective controller feedback from action streams. Never added to pilot prompts."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from discovery.design import check
from search import logs

from . import diagnostics, journal, plan, tables

OUT = plan.HERE / "feedback.json"


def observe(actions):
    """Observe issued commands. Zero arm input is different from zero observed motion."""
    if actions is None:
        return None
    if not actions:
        return {"steps": 0, "arm": 0, "turn": 0, "close": None}
    values = np.asarray(actions, dtype=float)
    check(values.shape == (len(actions), 7) and np.isfinite(values).all(), "seven finite commands")
    closed = np.flatnonzero(values[:, 6] < 0)
    return {
        "steps": len(actions),
        "arm": int(np.count_nonzero(values[:, :6].any(axis=1))),
        "turn": int(np.count_nonzero(values[:, 3:6].any(axis=1))),
        "close": int(closed[0]) if len(closed) else None,
    }


def compare(x, y, a, b):
    """No-access pairs stay missing. Prefix equality uses exact recorded values."""
    category, _ = tables.difference(x, y)
    if a is None or b is None or a["close"] is None or b["close"] is None:
        equal = None
    else:
        n = a["close"] + 1
        equal = a["close"] == b["close"] and x[:n] == y[:n]
    return category, equal


def summarize(variants):
    """A portable, version-local measurement. Inputs contain only the robot's actions."""
    check(1 <= len(variants) <= 3 and variants[0], "one to three variants")
    summaries = []
    measurements = [[observe(a) for a in v] for v in variants]
    for v, readings in enumerate(measurements):
        available = [a for a in readings if a is not None]
        valid = [a for a in available if a["steps"]]
        counts = {
            "v": v,
            "missing": len(readings) - len(available),
            "empty": len(available) - len(valid),
            "nonempty": len(valid),
            "zero_arm": sum(a["arm"] == 0 for a in valid),
            "zero_rotation": sum(a["turn"] == 0 for a in valid),
            "steps": sum(a["steps"] for a in valid),
            "arm_steps": sum(a["arm"] for a in valid),
            "rotation_steps": sum(a["turn"] for a in valid),
            "starts_with_close": sum(a["close"] is not None for a in valid),
        }
        if v:
            paired = [
                compare(*p)
                for p in zip(variants[0], variants[v], measurements[0], readings, strict=True)
            ]
            counts["vs_v0"] = {
                **dict(Counter(kind for kind, _ in paired)),
                "both_close": sum(e is not None for _, e in paired),
                "equal_through_first_close": sum(e is True for _, e in paired),
            }
        summaries.append(counts)
    return summaries


def packet(text, problem, variants):
    """A possible next-turn message, with no free text or hidden simulator data."""
    if not variants:
        sites = diagnostics.explain(text, problem)
        return {
            "admitted": False,
            "reserved_names": [
                {k: entry[k] for k in ("symbol", "line", "kind")} for entry in sites[:4]
            ],
        }
    checks = summarize(variants)
    unused = diagnostics.locations(text, helpers=True)
    return {
        "admitted": True,
        "top_level_helper_lines_without_name_reads": [p["line"] for p in unused[:8]],
        "commands": checks,
    }


def render(item):
    message = (
        "Action audit. Counts refer to starts unless labeled steps. "
        "Arm means any nonzero value among the first six outputs. "
        "The last output controls the fingers. "
        "Changed uses a 1e-5 threshold within the common prefix. "
        "Close uses the first negative finger command and exact prefix equality, including it. "
        "A reserved name cannot be a parameter, even when it is only read. "
        "No physical cause is inferred.\n"
    )
    text = message + json.dumps(item, allow_nan=False, separators=(",", ":"), sort_keys=True)
    check(len(text.encode()) <= 2048, "feedback byte budget")
    return text


def collect(root):
    fork = journal.receipt(root, "fork")
    programs = []
    for i in journal.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            for stage in ("prefix", "fork"):
                bindings = {
                    (r["version"], r["index"]): r for r in tables.assignments(root, i, task, stage)
                }
                seal = journal.stage(base, stage, task)
                for name, row in seal["data"]["rows"].items():
                    inputs = []
                    for v in row["versions"]:
                        panel = []
                        for n in range(plan.SPEC.train):
                            ref = bindings[v["name"], n]
                            path = journal.episode_path(base, stage, task, v["policy"], ref["seed"])
                            raw = logs.read(path)
                            check(logs.digest(raw) == ref["record"], "original action sequence")
                            result = raw["result"]
                            panel.append(result["episode"]["actions"] if result else None)
                        inputs.append(panel)
                    item = packet(row["text"], row["problem"], inputs)
                    render(item)
                    programs.append({"repeat": i, "id": name, "packet": item})
    return {"fork": fork, "programs": programs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--show", nargs=2, metavar=("REPEAT", "ID"))
    args = parser.parse_args()
    saved = collect(args.root)
    if args.write:
        check(not OUT.exists(), "new feedback file")
        logs.write(OUT, saved)
    check(logs.read(OUT) == saved, "feedback reconstructed from actions")
    if args.show:
        repeat, name = args.show
        rows = [r for r in saved["programs"] if r["repeat"] == int(repeat) and r["id"] == name]
        check(len(rows) == 1, "unique controller")
        print(render(rows[0]["packet"]))
    else:
        measures = [v for r in saved["programs"] for v in r["packet"].get("commands", [])]
        for k in ("nonempty", "empty", "missing", "zero_arm", "zero_rotation", "steps"):
            print(k, sum(v[k] for v in measures))


if __name__ == "__main__":
    main()
