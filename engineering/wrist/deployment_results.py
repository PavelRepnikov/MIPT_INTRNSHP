"""Conditional performance on new scenes with deployment probabilities fixed in advance."""

from collections import Counter, defaultdict
from fractions import Fraction

import numpy as np

from . import mixture
from .check import read, require


def outcomes(plan, cases):
    scenes = plan["scenes"]
    programs = {r["policy"] for r in plan["schedule"]}
    expected = {(p, s) for p in programs for s in scenes}
    observations = {(r["policy"], int(r["scene"])): r["outcome"] for r in cases}
    require(len(observations) == len(cases) == plan["episodes"], "deployment count")
    require(expected == set(observations), "deployment assignments")
    wins, missing = {}, {}
    for p in sorted(programs):
        v = [observations[p, s] for s in scenes]
        wins[p] = [int(x == "success") for x in v]
        missing[p] = v.count("interrupted")
    wins[None], missing[None] = [0] * len(scenes), 0
    return wins, missing


def probabilities(rows, size, *, original):
    scores = {(r["rep"], r["arm"]): r["score"] for r in rows}
    routes = {(r["rep"], r["arm"]): r["route"] for r in rows if r["arm"] in mixture.EDITS}
    picked, entered = mixture.distribution(scores, routes, size)
    if original:
        for r in rows:
            key = r["rep"], r["arm"]
            for name, result in (("chosen", picked), ("charged", entered)):
                frozen = r[f"{name}_{size}"]
                require(set(frozen).issubset(mixture.RULES), "unexpected rule")
                for rule in mixture.RULES:
                    require(
                        Fraction(frozen.get(rule, "0")) == result[rule].get(key, 0), "locked mass"
                    )
    return picked, entered


def costs(path, rows):
    charges = defaultdict(Counter)
    for r in read(path / "results" / "slots.csv"):
        key = int(r["rep"]), r["arm"]
        charges[key]["count"] += 1
        for field in ("input", "output", "attempts"):
            charges[key][field] += int(r[field] or 0)
        charges[key]["unknown"] += int(not r["input"])
    require(
        len(charges) == len(rows) and all(c["count"] == 10 for c in charges.values()),
        "search costs",
    )
    return charges


def omissions(rows, k, averages):
    for omit in [(i,) for i in sorted({r["rep"] for r in rows})] + [(17, 38)]:
        cohort = [r for r in rows if r["rep"] not in omit]
        weights, _ = probabilities(cohort, k, original=False)
        rates = {
            name: sum(p * averages[i] for i, p in group.items()) for name, group in weights.items()
        }
        for arm in mixture.EDITS:
            value = rates[arm + "_rule"]
            yield {
                "omitted": " ".join(map(str, omit)),
                "searches": k,
                "arm": arm,
                "edits": sum(r["route"] == arm for r in cohort),
                "rate": float(value),
                "reference": float(rates[arm + "_random"]),
                "fresh": float(rates["fresh"]),
                "effect_pp": float(value - rates[arm + "_random"]),
                "vs_fresh_pp": float(value - rates["fresh"]),
            }


def missing_bound(rows, lost, left, right, starts):
    """The same missing episode must have the same outcome under every weighting."""
    terms = Counter()
    for r in rows:
        key = r["rep"], r["arm"]
        terms[r["policy"]] += left.get(key, 0) - right.get(key, 0)
    return [
        float(sum(fn(0, w) * lost[policy] for policy, w in terms.items()) * 100 / starts)
        for fn in (min, max)
    ]


def tables(plan, cases, root):
    rows = plan["probabilities"]
    starts = len(plan["scenes"])
    outcomes_by_source, lost = outcomes(plan, cases)
    charges = costs(root, rows)
    sources = {(r["rep"], r["arm"]): r["policy"] for r in rows}
    averages = {i: Fraction(100 * sum(outcomes_by_source[p]), starts) for i, p in sources.items()}
    draws = np.random.default_rng(plan["bootstrap_seed"]).integers(
        starts, size=(plan["draws"], starts)
    )
    budgets, contributions, differences, by_scene = [], [], [], []
    for size in plan["sizes"]:
        picked, entered = probabilities(rows, size, original=True)
        methods, contrasts = {}, {}
        performances = {}
        for name in mixture.RULES:
            p, q = picked[name], entered[name]
            series = [
                float(sum(w * outcomes_by_source[sources[i]][s] for i, w in p.items()) * 100)
                for s in range(starts)
            ]
            performances[name] = np.asarray(series)
            methods[name] = {
                "rate": float(sum(w * averages[i] for i, w in p.items())),
                "empty": float(sum(w for i, w in p.items() if not sources[i])),
                "expected": {
                    key: float(sum(w * charges[i][key] for i, w in q.items()))
                    for key in ("input", "output", "unknown", "attempts")
                },
            }
        for j, s in enumerate(plan["scenes"]):
            by_scene.append(
                {
                    "scene": s,
                    "searches": size,
                    **{name: float(performances[name][j]) for name in mixture.RULES},
                }
            )
        differences.extend(omissions(rows, size, averages))
        for arm in mixture.EDITS:
            method, random = arm + "_rule", arm + "_random"
            p, q = picked[method], picked[random]
            contributions_by_rep = Counter()
            for r in rows:
                if r["arm"] not in ("fresh", arm):
                    continue
                i = r["rep"], r["arm"]
                change = p.get(i, 0) - q.get(i, 0)
                c = change * averages[i]
                contributions_by_rep[i[0]] += c
                contributions.append(
                    {
                        "searches": size,
                        "arm": arm,
                        "rep": i[0],
                        "job": r["job"],
                        "selected_arm": i[1],
                        "policy": r["policy"],
                        "validation": r["score"],
                        "wins": sum(outcomes_by_source[sources[i]]),
                        "lost": lost[sources[i]],
                        "rule_probability": str(p.get(i, 0)),
                        "mix_probability": str(q.get(i, 0)),
                        "contribution_pp": float(c),
                    }
                )
            score = float(sum(contributions_by_rep.values()))
            delta = performances[method] - performances[random]
            require(abs(score - delta.mean()) < 1e-10, "conditional deployment mean")
            errs = missing_bound(rows, lost, p, q, starts)
            subset = [r for r in differences if r["arm"] == arm and r["searches"] == size]
            omit = [r["effect_pp"] for r in subset if " " not in r["omitted"]]
            contrasts[arm] = {
                "effect_pp": score,
                "layout_95_pp": np.quantile(delta[draws].mean(axis=1), [0.025, 0.975]).tolist(),
                "missing_bounds_pp": [score + x for x in errs],
                "vs_fresh_pp": methods[method]["rate"] - methods["fresh"]["rate"],
                "omit_one_range_pp": [min(omit), max(omit)],
                "omit_17_38_pp": subset[-1]["effect_pp"],
                "by_rep_pp": {str(k): float(v) for k, v in sorted(contributions_by_rep.items())},
            }
        budgets.append(
            {
                "searches": size,
                "proposals": size * 10,
                "assignments": size * 120,
                "methods": methods,
                "contrasts": contrasts,
            }
        )
    return (
        {"budgets": budgets, "starts": starts, "distinct": len(plan["schedule"])},
        contributions,
        differences,
        by_scene,
    )


def verify(root):
    """Check the deployment plan, published outcomes and exact expectations without a GPU."""
    from . import audit_tables, check

    folder = root / "deployment"
    plan, checksum = check.load(folder / "plan.json")
    original, _ = check.load(root / "registration.json")
    panel = original["plan"]
    reserved = set(panel["probe_layouts"]) | {g["seed"] for g in panel["groups"]}
    for block in panel["panels"].values():
        for starts in block.values():
            reserved.update(starts)
    require(
        len(set(plan["scenes"])) == len(plan["scenes"]) == 128
        and not reserved.intersection(plan["scenes"]),
        "new deployment starts",
    )
    require(
        (plan["sizes"], plan["draws"], plan["bootstrap_seed"]) == ([1, 4], 10000, 2026121614),
        "deployment design",
    )
    scores, _ = check.load(root / "pooling" / "weights.json")
    allocation, _ = check.load(root / "allocation" / "choices.json")
    routes = {(r["rep"], r["arm"]): r["choice"] for r in allocation["choices"]}
    for r, frozen in zip(plan["probabilities"], scores["rows"], strict=True):
        require(
            all(r[k] == frozen[k] for k in ("rep", "arm", "slot", "score", "policy", "job")),
            "deployment source",
        )
        require(r["route"] == routes.get((r["rep"], r["arm"])), "continuation rule")
    require(
        {r["policy"] for r in plan["schedule"]}
        == {r["policy"] for r in scores["rows"] if r["policy"]},
        "policy coverage",
    )
    cases = read(folder / "results" / "trials.csv")
    for r in cases:
        require(
            r["native"] == str(r["outcome"] == "success")
            and r["lost"] == str(r["outcome"] == "interrupted"),
            "deployment outcome",
        )
    stats = audit_tables.summary(folder)
    require(
        stats["plan"] == checksum
        and stats["usage"]["episodes"] == 9984
        and stats["usage"]["requests"] == 0,
        "deployment evidence",
    )
    expected = tables(plan, cases, root)[0]
    require(all(stats[k] == v for k, v in expected.items()), "deployment summaries")
    return {"deployment_assignments": len(cases), "deployment_layouts": len(plan["scenes"])}
