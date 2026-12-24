"""An offline calculator for repeated draws of whole searches and common peg starts."""

import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

from study import design

from . import diagnostics, refit_view, standalone
from .check_main import require, rows

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "next_budget.html"
SCENARIOS = ((20, 210), (30, 100), (40, 45), (50, 12), (30, 45), (40, 100), (30, 200))
COMPONENTS = ("search", "start", "interaction")


def budget(m, n):
    if not all(type(v) is int and v > 0 for v in (m, n)):
        raise ValueError("Use positive integer counts")
    return {
        "repetitions": m,
        "starts": n,
        "slots": 30 * m,
        "requests": 24 * m,
        "search": 3 * m * 80,
        "validation": 3 * m * 40,
        "assessment": 3 * m * n,
        "assigned": 3 * m * (120 + n),
    }


def decompose(matrix):
    """Use exact integer sums before rendering population mean squares."""
    require(len(matrix) > 0, "non-empty panel")
    m, n = len(matrix), len(matrix[0])
    require(n > 0 and all(len(row) == n for row in matrix), "rectangular panel")
    totals = [sum(row) for row in matrix]
    columns = [sum(col) for col in zip(*matrix, strict=True)]
    average = Fraction(sum(totals), m * n)

    def variance(groups, each):
        return Fraction(sum(v * v for v in groups), len(groups) * each**2) - average**2

    vr = variance(totals, n)
    vc = variance(columns, m)
    total = variance([k for row in matrix for k in row], 1)
    vi = total - vr - vc
    require(min(vr, vc, vi) >= 0, "variance components")
    return {
        "effect_pp": float(average),
        "rows": m,
        "columns": n,
        "positive": sum(v > 0 for v in totals),
        "tied": sum(v == 0 for v in totals),
        "negative": sum(v < 0 for v in totals),
        "components": {"search": float(vr), "start": float(vc), "interaction": float(vi)},
    }


def precision(data, m, n):
    costs = budget(m, n)
    components = data["components"]
    parts = [components[k] / v for k, v in zip(COMPONENTS, (m, n, m * n), strict=True)]
    total = sum(parts)
    return {
        **costs,
        "sd_pp": math.sqrt(total),
        **{
            key + "_percent": 100 * v / total if total else 0
            for key, v in zip(COMPONENTS, parts, strict=True)
        },
    }


def contrast(programs, cases, scenes, *, score_lost=False):
    """Return original phase minus fresh and phase minus masked phase on the same starts."""
    selected = {}
    for p in programs:
        if p["role"] != "selected":
            continue
        task, _, method = p["job"].split("/")
        key = p["repetition"], method
        require(task == design.PRIMARY[0] and key not in selected, "one selected peg program")
        selected[key] = p["conditions"]
    lookup = {
        (r["policy"], r["scene"]): int(r["native"] or (r["lost"] and score_lost)) for r in cases
    }
    require(len(lookup) == len(cases), "unique executions")
    require(len(scenes) == len(set(scenes)), "distinct assessment starts")
    indices = sorted({r for r, _ in selected})
    require(len(selected) == len(indices) * 2, "paired methods")
    phase, mask = [], []
    for i in indices:
        full = selected[i, "phase"]["full"]
        held = selected[i, "phase"]["hide_peg"]
        fresh = selected[i, "fresh"]["full"]
        for table, other in ((phase, fresh), (mask, held)):
            table.append([100 * (lookup[full, s] - lookup[other, s]) for s in scenes])
    return {"phase": phase, "estimate": mask}


def variation(data):
    before, after = (precision(data, *spec)["sd_pp"] for spec in ((30, 100), (40, 45)))
    return after - before


def summarize(matrix):
    data = decompose(matrix)
    omit = [variation(decompose(matrix[:i] + matrix[i + 1 :])) for i in range(len(matrix))]
    data["change_pp"] = variation(data)
    data["omit_one_pp"] = [min(omit), max(omit)]
    data["scenarios"] = [precision(data, *spec) for spec in SCENARIOS]
    return data


def derive(root=HERE / "refit"):
    plan, _, cases, _ = refit_view.reconstruct(root)
    scenes = plan["panels"][design.PRIMARY[0]]
    require(len(scenes) == 108 and sum(v["lost"] for v in cases) == 1, "development coverage")
    data = {}
    scenarios, points = [], []
    for label in ("zero", "win"):
        tables = contrast(plan["programs"], cases, scenes, score_lost=label == "win")
        data[label] = {k: summarize(v) for k, v in tables.items()}
        for name, stats in data[label].items():
            require(stats["rows"] == 30, "matched cohort")
            scenarios.extend({"lost": label, "contrast": name, **r} for r in stats["scenarios"])
        points.extend(
            {
                "lost": label,
                "repetition": i + 1,
                "scene": s,
                "phase_minus_fresh_pp": tables["phase"][i][j],
                "full_minus_hidden_pp": tables["estimate"][i][j],
            }
            for i in range(30)
            for j, s in enumerate(scenes)
        )
    require(data["zero"]["estimate"] == data["win"]["estimate"], "unaffected intervention")
    require(
        math.isclose(
            data["zero"]["phase"]["effect_pp"] - data["win"]["phase"]["effect_pp"], 100 / (30 * 108)
        ),
        "one missing fresh execution",
    )
    return data, scenarios, points


def publish(folder, *, verify):
    data, scenarios, points = derive()
    page = standalone.page(TEMPLATE.read_text(), data)
    if not verify:
        folder.mkdir(parents=True, exist_ok=False)
        diagnostics._json(folder / "summary.json", data)
        diagnostics._csv(folder / "scenarios.csv", scenarios)
        diagnostics._csv(folder / "paired.csv", points)
        with (folder / "index.html").open("x") as stream:
            stream.write(page)
    else:
        require(page == (folder / "index.html").read_text(), "budget page")
        require(data == json.loads((folder / "summary.json").read_text()), "variance components")
        for file, table in (("scenarios", scenarios), ("paired", points)):
            expected = [{k: str(v) for k, v in r.items()} for r in table]
            require(expected == rows(folder / f"{file}.csv"), "budget " + file)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=HERE / "next" / "results")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = publish(args.folder, verify=args.verify)
    for name, val in result["zero"].items():
        print(
            name,
            val["effect_pp"],
            "points, change in SD",
            val["change_pp"],
            "omitting one",
            val["omit_one_pp"],
        )


if __name__ == "__main__":
    main()
