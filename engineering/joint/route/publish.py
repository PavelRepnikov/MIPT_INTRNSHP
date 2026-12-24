"""Export the selector's rule, the evidence for each decision and both live programs."""

import argparse
import tempfile
from pathlib import Path

from evaluator import sandbox
from report.diagnostics import _csv
from search import logs

from .. import design as primary
from .. import summary
from ..policy import require
from . import design as d
from . import geometry, run

OUT = d.HERE / "results"


def paths(tree, conditions=()):
    if isinstance(tree, int):
        yield tree, list(conditions)
        return
    k, cut, left, right = tree
    yield from paths(left, (*conditions, [k, "<=", cut]))
    yield from paths(right, (*conditions, [k, ">", cut]))


def follows(x, conditions):
    return all((x[k] <= cut) == (op == "<=") for k, op, cut in conditions)


def leaves(rule, data):
    rows = []
    for chosen, conditions in paths(rule):
        ids = [j for j, x in enumerate(data["features"]) if follows(x, conditions)]
        require(all(data["routed"][j] == chosen for j in ids), "observed decision")
        a = data["adaptive"]["outcomes"]
        b = data["fixed"]["outcomes"]
        rows.append(
            {
                "program": chosen,
                "conditions": conditions,
                "starts": len(ids),
                "adaptive": sum(a[i] == "W" for i in ids),
                "fixed": sum(b[i] == "W" for i in ids),
                "gains": sum(a[i] == "W" and b[i] != "W" for i in ids),
                "losses": sum(a[i] != "W" and b[i] == "W" for i in ids),
            }
        )
    require(sum(r["starts"] for r in rows) == len(data["routed"]), "exhaustive branches")
    return rows


def frame(number, seed, x):
    return {
        "layout": number,
        "seed": seed,
        **{key: v / 10 for (key, _, _), v in zip(geometry.FEATURES, x, strict=True)},
    }


def tables(lock, training, assessment):
    info = training["data"]
    selection = info["selection"]
    data = assessment["data"]
    plan = lock["plan"]
    library = []
    for row, r in zip(lock["library"], info["programs"], strict=True):
        library.append(
            {
                "index": row["index"],
                "slot": row["slot"],
                "policy": row["policy"],
                "wins": r["wins"],
                "errors": r["errors"],
                "win_steps": r["win_steps"],
                "fixed": int(row["index"] == selection["fixed"]),
                "uses": data["routed"].count(row["index"]),
                **row["recipe"],
            }
        )
    calibration = [
        {
            **frame(i + 1, s, info["features"][i]),
            **{f"program_{k}": r["outcomes"][i] for k, r in enumerate(info["programs"])},
        }
        for i, s in enumerate(plan["groups"][0]["screen"])
    ]
    tested = [
        {
            **frame(i + 1, s, data["features"][i]),
            "chosen": data["routed"][i],
            "adaptive": data["adaptive"]["outcomes"][i],
            "fixed": data["fixed"]["outcomes"][i],
            "same_trajectory": int(s not in data["mismatched"]),
        }
        for i, s in enumerate(plan["assessment"])
    ]
    costs = summary.accounting({"calibration": training, "selector test": assessment})
    report = {
        "training": logs.digest(training),
        "assessment": logs.digest(assessment),
        "features": [list(row) for row in geometry.FEATURES],
        "selection": selection,
        "leaves": leaves(selection["tree"], data),
        "cost": costs,
        "fixed": data["fixed"],
        "adaptive": data["adaptive"],
        "comparisons": data["comparisons"],
        "mismatches": len(data["mismatched"]),
    }
    return report, {"library": library, "calibration": calibration, "test": tested, "cost": costs}


def content():
    lock = logs.read(d.LOCK)
    training = logs.read(d.RECEIPTS["search"])
    assessment = logs.read(d.RECEIPTS["assessment"])
    main = logs.read(primary.RECEIPTS["assessment"])
    require(
        training["previous"] == logs.digest(lock)
        and assessment["previous"] == logs.digest([logs.digest(training), logs.digest(main)])
        and main["layouts"] == assessment["layouts"],
        "same held-out experiment",
    )
    return lock, training, assessment


def build(folder):
    lock, training, assessment = content()
    report, results = tables(lock, training, assessment)
    for name, rows in results.items():
        _csv(folder / f"{name}.csv", rows)
    logs.write(folder / "summary.json", report)
    for name, source in (
        ("adaptive", run.source(lock, report["selection"])),
        ("fixed", run.programs(lock)[report["selection"]["fixed"]]),
    ):
        require(sandbox.identifier(source) == report[name]["policy"], "exported program")
        with (folder / f"{name}.py.txt").open("xb") as f:
            f.write(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "empty output")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        folder = Path(tmp) / "results"
        folder.mkdir()
        build(folder)
        if args.verify:
            require(
                {p.name: p.read_bytes() for p in folder.iterdir()}
                == {p.name: p.read_bytes() for p in args.out.iterdir()},
                "selector exports",
            )
        else:
            folder.rename(args.out)
    print("Verified" if args.verify else "Wrote", args.out)


if __name__ == "__main__":
    main()
