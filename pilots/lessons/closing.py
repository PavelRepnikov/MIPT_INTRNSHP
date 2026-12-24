"""Post-hoc first closing signals for every cited program on train and selection starts."""

import argparse
from pathlib import Path

from discovery import closed_loop
from discovery.design import check

from . import check as independent
from . import diagnostics, films, journal, plan, publish, tables

OUT = plan.HERE / "closing.csv"


def compare(left, right):
    """Keep an absent closing command distinct from two equal action prefixes."""
    readings = diagnostics.matched((left, right))
    a, b = readings["closes"]
    kind, tick = tables.difference(
        *(result["episode"]["actions"] if result else None for result in (left, right))
    )
    return {
        "step_0": a["step"] if a else None,
        "step_v": b["step"] if b else None,
        "z_0_mm": a["hand_mm"][2] if a else None,
        "z_v_mm": b["hand_mm"][2] if b else None,
        "delta_z_mm": b["hand_mm"][2] - a["hand_mm"][2] if a and b else None,
        "same_through_close": readings["same_commands_through_close"],
        "difference": kind,
        "first_changed_action": tick if kind == "changed" else None,
    }


def panels(trials, cited):
    """Match the three actual versions on task, repeat, stage, layout and seed."""
    source = {}
    for trial in trials:
        if trial["stage"] not in ("fork", "validation"):
            continue
        name, _, v = trial["version"].partition(".")
        key = trial["repeat"], name
        if key in cited:
            jobs = source.setdefault((*key, trial["stage"], trial["index"]), {})
            check(v in ("0", "1", "2") and int(v) not in jobs, "one record per version")
            jobs[int(v)] = trial
    for repeat, name in sorted(cited):
        for stage, count in (("fork", plan.SPEC.train), ("validation", plan.SPEC.validation)):
            for index in range(count):
                group = source.pop((repeat, name, stage, index), {})
                check(set(group) == {0, 1, 2}, "three versions for this pilot")
                jobs = [group[v] for v in (0, 1, 2)]
                check(len({(r["task"], r["seed"]) for r in jobs}) == 1, "same start")
                yield name, jobs
    check(not source, "no additional starts")


def collect(root):
    independent.verify()
    cited = {
        (int(c["repeat"]), c["id"])
        for c in independent.table(publish.OUT / "transfer.csv")
        if c["status"] == "paired"
    }
    rows = []
    for name, jobs in panels(films.rows(), cited):
        ref = jobs[0]
        base = journal.folder(root, ref["repeat"])
        original = [
            closed_loop.original(base, r) if r["outcome"] != "interrupted" else None for r in jobs
        ]
        for v in (1, 2):
            reading = compare(original[0], original[v])
            if v == 1:
                check(reading["difference"] == jobs[1]["v1_difference"], "same contrast")
                if reading["difference"] == "changed":
                    check(str(reading["first_changed_action"]) == jobs[1]["v1_step"], "same step")
            rows.append(
                {
                    "repeat": ref["repeat"],
                    "name": name,
                    "stage": ref["stage"],
                    "index": ref["index"],
                    "seed": ref["seed"],
                    "v": v,
                    **reading,
                    "record_0": ref["record"],
                    "record_v": jobs[v]["record"],
                }
            )
    return rows


def verify(root, *, write=False):
    rows = collect(root)
    raw = publish.csv_bytes(rows)
    if write:
        with OUT.open("xb") as file:
            file.write(raw)
    check(OUT.read_bytes() == raw, "first closing commands from the original episodes")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows = verify(args.root, write=args.write)
    for key in sorted({(x["repeat"], x["name"], x["v"]) for x in rows}):
        for stage in ("fork", "validation"):
            group = [
                x for x in rows if (x["repeat"], x["name"], x["v"]) == key and x["stage"] == stage
            ]
            equal = [x["same_through_close"] for x in group]
            print(
                *key,
                stage,
                "equal",
                equal.count(True),
                "missing",
                equal.count(None),
                "of",
                len(group),
            )


if __name__ == "__main__":
    main()
