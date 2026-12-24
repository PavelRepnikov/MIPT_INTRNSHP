"""Recount the five primary comparisons from published test rows, using only Python."""

import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Include only the two main arms of each experiment. Earlier controls and
# ablations may share the same trial, and counting them would inflate n.
ARMS = {
    "discovery": ("local", "transfer"),
    "lessons": ("report", "lesson"),
    "intent": ("record", "audit"),
    "retention": ("recent", "hold"),
    "contrast": ("standard", "paired"),
}
TASKS = {
    "peg": ("grasped", "lifted", "entered"),
    "assembly": (
        "piece_1_grasped",
        "piece_1_lifted",
        "first_piece_assembled",
        "kept",
        "piece_2_lifted",
    ),
    "kits": ("grasped", "lifted", "at_slot", "aligned"),
    "hang": ("frame_lifted", "assembled", "tool_near", "tool_lifted", "hanging"),
}
# Search pairs per task. Pilots 2 and 3 reuse the same panel in all three repetitions.
DESIGN = {
    "discovery": dict.fromkeys(TASKS, 1),
    "lessons": {"peg": 3, "assembly": 3},
    "intent": {"peg": 3, "assembly": 3},
    "retention": {"peg": 8, "assembly": 2},
    "contrast": {"peg": 5, "assembly": 5},
}


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def events(row):
    """Use the native terminal outcome and the first recorded time of each event."""
    if "milestones" in row:
        marks = {token.split("=")[0] for token in row["milestones"].split()}
    else:
        marks = {k[5:] for k, v in row.items() if k.startswith("step_") and v != ""}
    if "first_piece_assembled" in marks and "lost_insert" not in marks:
        marks.add("kept")
    require(row["outcome"] in {"success", "truncated", "policy_error"}, "unexpected test outcome")
    won = row["outcome"] == "success"
    if "success" in row:
        require(int(row["success"]) == won, "native success mismatch")
    if won:
        marks.add("success")
    return marks


def paired(rows, name):
    """Match assignments inside searches. A shared seed alone is not a unique assignment."""
    panel = defaultdict(dict)
    for r in rows:
        arm = r.get("assignment", r.get("arm"))
        if r["stage"] != "test" or arm not in ARMS[name]:
            continue
        start = 1 if name in {"retention", "contrast"} else 0
        index = int(r["index"])
        require(start <= index < start + 128, f"{name}: index outside test panel")
        require(r["seed"].isdigit(), f"{name}: missing or invalid seed")
        key = (r["task"], r.get("unit", r.get("repeat", "1")), index)
        require(arm not in panel[key], f"{name}: duplicate assignment at {key}")
        panel[key][arm] = r
    a, b = ARMS[name]
    for (task, unit, index), pair in sorted(panel.items()):
        require(set(pair) == {a, b}, f"{name}: incomplete pair {task}/{unit}/{index}")
        for key in ("seed", "layout", "reset"):
            if (
                key == "seed"
                or name in {"retention", "contrast"}
                or key in pair[a]
                or key in pair[b]
            ):
                value = pair[a].get(key)
                require(value and value == pair[b].get(key), f"{name}: mismatched {key}")
        yield task, unit, pair[a]["seed"], events(pair[a]), events(pair[b])


def counts(panel, event):
    both = left = right = neither = 0
    for _, _, _, a, b in panel:
        if event in a and event in b:
            both += 1
        elif event in a:
            left += 1
        elif event in b:
            right += 1
        else:
            neither += 1
    return {
        "a": both + left,
        "b": both + right,
        "both": both,
        "only_a": left,
        "only_b": right,
        "neither": neither,
    }


def summary(name, folder):
    if name == "discovery":
        calls = sum(int(r["requests"]) for r in read(folder / "cost.csv"))
    else:
        calls = sum(1 for _ in read(folder / "calls.csv"))
    require(calls == 60, f"{name}: unexpected request count")
    pairs = list(paired(read(folder / "trials.csv"), name))
    require({p[0] for p in pairs} == set(DESIGN[name]), f"{name}: task coverage")
    tables = {}
    for task in ("all", *DESIGN[name]):
        group = [p for p in pairs if task == "all" or p[0] == task]
        methods = {p[:2] for p in group}
        unique = len({(p[0], p[2]) for p in group})
        require(len(group) == 128 * len(methods), f"{name}: test panel")
        if task != "all":
            require(len(methods) == DESIGN[name][task], f"{name}: searches for {task}")
            for unit in methods:
                require(len({p[2] for p in group if p[:2] == unit}) == 128, f"{name}: seeds")
            expected = 128 if name in {"lessons", "intent"} else len(group)
            require(unique == expected, f"{name}: scene count for {task}")
        metrics = {m: counts(group, m) for m in ("success", *TASKS.get(task, ()))}
        tables[task] = {
            "n": len(group),
            "layouts": unique,
            "searches": len(methods),
            "metrics": metrics,
        }
    return {"calls": calls, "tasks": tables}


def collect(root=ROOT):
    pilots = {s: summary(s, root / "pilots" / s / "results") for s in ARMS}
    rows = list(read(root / "engineering/joint/grip/results/test.csv"))
    require(len({r["seed"] for r in rows}) == len(rows) == 2048, "engineering panel")
    require(all(r[k] in {"W", "-"} for r in rows for k in ("parent", "double")), "outcomes")
    reference = {
        "n": len(rows),
        "previous": sum(r["parent"] == "W" for r in rows),
        "success": sum(r["double"] == "W" for r in rows),
    }
    return {"pilots": pilots, "reference": reference}


def csv_table(data):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "pilot",
            "task",
            "metric",
            "arm_a",
            "arm_b",
            "n_per_arm",
            "layouts",
            "search_pairs",
            "a",
            "b",
            "both",
            "only_a",
            "only_b",
            "neither",
        ]
    )
    for s, d in data["pilots"].items():
        for k, t in d["tasks"].items():
            for metric, freq in t["metrics"].items():
                writer.writerow(
                    [s, k, metric, *ARMS[s], t["n"], t["layouts"], t["searches"], *freq.values()]
                )
    return stream.getvalue()


def page(data):
    text = (ROOT / "scripts/results.html.in").read_text(encoding="utf-8")
    content = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    require(text.count("__RESULTS__") == 1, "page template")
    return text.replace("__RESULTS__", content.replace("<", r"\u003c"))


def update(check=True):
    data = collect()
    outputs = {"results.csv": csv_table(data), "results.html": page(data)}
    outdated = []
    for name, body in outputs.items():
        dest = ROOT / "docs" / name
        require(not dest.is_symlink() and dest.resolve() == dest, f"unsafe destination {dest}")
        if dest.exists() and dest.read_bytes() == body.encode():
            continue
        if check:
            outdated.append(name)
        else:
            dest.write_bytes(body.encode())
    require(not outdated, f"Rebuild {', '.join(outdated)} with python3 scripts/results.py --write")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="check the published output (default)")
    mode.add_argument(
        "--write", action="store_true", help="rebuild docs/results.csv and results.html"
    )
    args = parser.parse_args()
    try:
        data = update(not args.write)
        for study, d in data["pilots"].items():
            t = d["tasks"]["all"]
            a, b = ARMS[study]
            score = t["metrics"]["success"]
            print(f"{study:10}  {a} {score['a']}/{t['n']}  {b} {score['b']}/{t['n']}")
        r = data["reference"]
        print(f"Engineering reference only: {r['success']}/{r['n']}")
    except (OSError, ValueError, KeyError) as err:
        parser.exit(1, f"Cannot verify: {err}\n")


if __name__ == "__main__":
    main()
