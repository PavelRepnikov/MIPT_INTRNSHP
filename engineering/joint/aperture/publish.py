"""Trace both repairs to the original matched attempts and export the new programs."""

import argparse
import tempfile
from pathlib import Path

from evaluator import sandbox
from report.diagnostics import _csv
from search import logs

from .. import design as main
from .. import diagnose, summary
from ..policy import require
from ..route.run import signature
from . import design as d
from . import fit, run

OUT = d.HERE / "results"


def content():
    lock = logs.read(d.LOCK)
    choice = logs.read(d.RECEIPTS["search"])
    primary = logs.read(main.RECEIPTS["assessment"])
    tested = logs.read(d.RECEIPTS["assessment"])
    require(
        lock["refinement"] == primary["previous"]
        and choice["previous"] == logs.digest(lock)
        and tested["previous"] == logs.digest([logs.digest(choice), logs.digest(primary)])
        and tested["layouts"] == primary["layouts"],
        "repair receipt sequence",
    )
    return lock, choice, primary, tested


def materials(folder, videos):
    """Bind the camera examples and summaries to both sealed test panels."""
    lock, selection, primary, tested = content()
    extra = logs.read(folder / "results/summary.json")
    rays = logs.read(folder / "rays.json")
    data = tested["data"]
    require(
        extra["assessment"] == logs.digest(tested) == rays["assessment"] == videos["aperture"]
        and extra["training"] == logs.digest(selection)
        and extra["primary"] == logs.digest(primary) == videos["assessment"]
        and extra["choice"] == selection["data"]["choice"]
        and extra["paired"] == data["paired"]
        and extra["controls"] == data["controls"]
        and extra["conditional"] == conditional(lock["plan"]["assessment"], data)
        and extra["eligible"] == len(data["eligible"])
        and [row["seed"] for row in rays["examples"]] == data["eligible"]
        and rays["program"] == data["policies"]["selected"]["policy"]
        and rays["spec"] == extra["choice"]["fit"],
        "same guarded estimator",
    )
    for j, row in enumerate(rays["examples"]):
        i = row["layout"] - 1
        require(
            0 <= i < len(lock["plan"]["assessment"])
            and lock["plan"]["assessment"][i] == row["seed"]
            and primary["data"]["policies"]["selected"]["outcomes"][i] == row["original"]
            and data["policies"]["selected"]["outcomes"][i] == row["repaired"]
            and row["midpoint"]["policy"] == data["controls"]["center"]["policy"]
            and row["midpoint"]["outcome"] == data["controls"]["center"]["outcomes"][j],
            "same opening example",
        )
    return {
        "report": extra,
        "rays": rays["examples"],
        "validation": selection["data"]["validate"],
        "supplied": len(run.initial()),
    }


def conditional(scenes, data):
    """Compare the repair with each control on just the pre-action eligible subset."""
    starts = data["eligible"]
    assigned = set(starts)
    require([s for s in scenes if s in assigned] == starts, "conditional control order")
    if not starts:
        require(not data["controls"], "no eligible controls")
        return {}
    outcomes = data["policies"]["selected"]["outcomes"]
    subset = "".join(x for s, x in zip(scenes, outcomes, strict=True) if s in assigned)
    selected = {
        "starts": len(starts),
        "wins": subset.count("W"),
        "errors": subset.count("E"),
        "outcomes": subset,
    }
    return {k: run.difference(selected, data["controls"][k]) for k in run.CONTROLS}


def trials(chosen):
    for panel in ("screen", "validate"):
        for r in chosen[panel]:
            yield {
                "panel": panel,
                "slot": r["slot"],
                "parent": r["parent"],
                "rule_name": fit.RULES[r["fit"]["rule"]],
                "images": " ".join(map(str, fit.WINDOWS[r["fit"]["window"]])),
                **r["fit"],
                **summary.compact(r),
                "outcomes": r["outcomes"],
            }


def pairs(root, original, lock, primary, test):
    ids = {s: i for i, s in enumerate(test["eligible"])}
    for j, scene in enumerate(lock["plan"]["assessment"]):
        row = {"layout": j + 1, "seed": scene, "eligible": int(scene in ids)}
        for name, new in test["policies"].items():
            old = primary["policies"][name]
            a = diagnose.trajectory(original / "assessment", scene, old["policy"])
            b = diagnose.trajectory(root / "assessment", scene, new["policy"])
            change, same = diagnose.divergence(a, b)
            for record, scores in ((a, old), (b, new)):
                require(
                    (record["episode"]["outcome"] == "success") == (scores["outcomes"][j] == "W"),
                    "repair outcome",
                )
            row.update(
                {
                    name: old["outcomes"][j],
                    f"{name}_patched": new["outcomes"][j],
                    f"{name}_first_change": change,
                    f"{name}_prefix_match": int(same),
                    f"{name}_identical": int(signature({"result": a}) == signature({"result": b})),
                }
            )
        for name in run.CONTROLS:
            row[name] = test["controls"][name]["outcomes"][ids[scene]] if scene in ids else None
        yield row


def indicators(table, key):
    eligible = [r for r in table if r["eligible"]]
    unaffected = [r for r in table if not r["eligible"]]
    times = [r[key + "_first_change"] for r in eligible if r[key + "_first_change"] is not None]
    return {
        "original": sum(r[key] == "W" for r in table),
        "repaired": sum(r[key + "_patched"] == "W" for r in table),
        "eligible_original": sum(r[key] == "W" for r in eligible),
        "eligible_repaired": sum(r[key + "_patched"] == "W" for r in eligible),
        "changed": len(times),
        "earliest": min(times, default=None),
        "prefix_mismatches": sum(not r[key + "_prefix_match"] for r in table),
        "outside_mismatches": sum(not r[key + "_identical"] for r in unaffected),
    }


def build(folder, root, original):
    lock, training, primary, assessed = content()
    selection = training["data"]
    result = assessed["data"]
    table = list(pairs(root, original, lock, primary["data"], result))
    costs = summary.accounting({"estimator search": training, "estimator test": assessed})
    metrics = {k: indicators(table, k) for k in result["policies"]}
    report = {
        "registration": logs.digest(lock),
        "training": logs.digest(training),
        "assessment": logs.digest(assessed),
        "primary": logs.digest(primary),
        "choice": selection["choice"],
        "eligible": len(result["eligible"]),
        "outcomes": metrics,
        "controls": result["controls"],
        "conditional": conditional(lock["plan"]["assessment"], result),
        "paired": result["paired"],
        "against_prior": result["against_prior"],
        "cost": costs,
    }
    for k, data in {"trials": trials(selection), "test": table, "cost": costs}.items():
        _csv(folder / f"{k}.csv", list(data))
    logs.write(folder / "summary.json", report)
    for k, src in run.sources(d.bases(lock), selection["choice"]["fit"]).items():
        require(sandbox.identifier(src) == result["policies"][k]["policy"], "repair export")
        with (folder / f"{k}.py.txt").open("xb") as handle:
            handle.write(src)


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--primary", type=Path, default=main.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "new destination")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        folder = Path(tmp) / "results"
        folder.mkdir()
        build(folder, args.root, args.primary)
        if args.verify:
            require(
                {p.name: p.read_bytes() for p in folder.iterdir()}
                == {p.name: p.read_bytes() for p in args.out.iterdir()},
                "repair results",
            )
        else:
            folder.rename(args.out)
    print("Verified" if args.verify else "Wrote", args.out)


if __name__ == "__main__":
    main_cli()
