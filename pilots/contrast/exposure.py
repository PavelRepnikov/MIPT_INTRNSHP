"""What distinct starts, parent comparisons and sibling contrasts did DeepSeek see?"""

from collections import defaultdict
from itertools import combinations

from discovery.design import check
from retention import ancestry, transfer

from . import export, plan, stats


def comparison(a, b):
    if a["fault"] or b["fault"]:
        return "fault"
    if a["lift"] != b["lift"]:
        return "different_lift"
    if not a["lift"]:
        return "neither_lift"
    if a["next"] != b["next"]:
        return "different_next"
    return "same_next"


def records(req, versions, index, info):
    """Previous eligible family on each actual history including the shared start."""
    forward = req["aliases"]
    actual = {v: k for k, v in forward.items()}
    path = info["unit"]
    label = req["latest"]
    latest = actual[label]
    base = actual[req["base"][0]] + req["base"][1:]
    by = {k: v["indices"] for k, v in req["sample"].items()}
    supplied = export.samples(req)
    training = {
        v["name"]: v["train"]
        for r in versions.values()
        if r["name"] in forward
        for v in r["versions"]
    }
    groups = versions[latest]["versions"]
    pairs = [("parent", base, v["name"]) for v in groups]
    pairs.extend(("sibling", a["name"], b["name"]) for a, b in combinations(groups, 2))
    for mode, one, two in pairs:
        left = index[path, "fork", one]
        right = index[path, "fork", two]
        for a, b in zip(left, right, strict=True):
            i = a["index"]
            check(b["index"] == i and a["seed"] == b["seed"], "matched training positions")
            local = [forward[k[0]] + k[1:] for k in (one, two)]
            hand = {
                k: int(
                    all(str(i) in ids.get(n, ()) for n in local)
                    and all(training[v][i - 1].get("hand") for v in (one, two))
                )
                for k, ids in by.items()
            }
            observed = all(supplied.get(n, {}).get(str(i), {}).get("hand") for n in local)
            check(
                observed == bool(hand[req["arm"]]),
                "hand evidence actually seen",
            )
            yield {
                **info,
                "kind": mode,
                "left": one,
                "right": two,
                "index": i,
                "group": comparison(a, b),
                "both_H": int(a["H"] and b["H"]),
                "lift_change": b["lift"] - a["lift"],
                "next_change": b["next"] - a["next"],
                "ordered_change": b["after"] - a["after"],
                "same_motion": int(a["motion"] == b["motion"]),
                **hand,
                "seen": hand[req["arm"]],
                "with_readings": int(
                    observed
                    and all(
                        isinstance(supplied[n][str(i)].get("readings"), list)
                        and bool(supplied[n][str(i)]["readings"])
                        for n in local
                    )
                ),
            }


def summary(rows):
    data = defaultdict(list)
    for r in rows:
        for phase in ("all", "first" if r["turn"] == 1 else "later"):
            for group in ("any", r["group"]):
                for arm in ("all", r["arm"]):
                    data[phase, r["kind"], group, arm].append(r)
    for (phase, kind, group, arm), values in data.items():
        for label, subset in stats.groups(values):
            if not subset:
                continue

            def distinct(selection, *, scenes=False):
                return len(
                    {
                        (r["unit"], r["index"])
                        if scenes
                        else (r["unit"], r["index"], r["left"], r["right"])
                        for r in selection
                    }
                )

            yield {
                "task": label,
                "phase": phase,
                "kind": kind,
                "group": group,
                "arm": arm,
                "rows": len(subset),
                "pairs": distinct(subset),
                "layouts": distinct(subset, scenes=True),
                "both_H": sum(r["both_H"] for r in subset),
                **{
                    f"{mode}_{what}": count
                    for mode in (*plan.ARMS, "seen")
                    for exposed in ([r for r in subset if r[mode]],)
                    for what, count in [
                        ("rows", len(exposed)),
                        ("pairs", distinct(exposed)),
                        ("layouts", distinct(exposed, scenes=True)),
                    ]
                },
                "gained": sum(r["paired"] > r["standard"] for r in subset),
                "lost": sum(r["paired"] < r["standard"] for r in subset),
                "with_readings": sum(r["with_readings"] for r in subset),
            }


def reuse(req, rows, card, child):
    """Compare exact token windows outside comments, with no transfer claim implied."""
    mapping = {val: key for key, val in req["aliases"].items()}
    sources = {
        k: card["text"] if k == "X" else rows[mapping[k]]["text"]
        for k in req["shown"]
        if k not in req["cuts"]
    }
    measured = {"tokens": None, "base_overlap": None, "donor_overlap": None, "longest": None}
    details = []
    if child["versions"]:
        n, coverage = ancestry.attribution(child["text"], sources)
        base = req["aliases"][child["base"][0]]
        measured.update(tokens=n, base_overlap=coverage.get(base), donor_overlap=coverage.get("X"))
        if "X" in sources:
            match, details = transfer.matches(
                child["text"], sources["X"], [text for k, text in sources.items() if k != "X"]
            )
            check(match == coverage["X"], "independent donor spans")
            measured["longest"] = max((x["tokens"] for x in details), default=0)
    return measured, details


def build(data, index, calls, cases):
    detail = []
    overlaps = []
    spans = {}
    budgets = []
    for c in calls:
        path, key = c["unit"], c["name"]
        u = data["units"][path]
        info = {k: c[k] for k in ("slot", "unit", "task", "case", "turn", "arm", "name")}
        req = data["files"][f"{path}/requests/{key}/request.json"]
        rows = data["rows"][path]
        measurements = list(records(req, rows, index, info))
        detail.extend(measurements)
        samples = req["sample"][req["arm"]]
        latest = req["latest"]
        positions = {i for ids in samples["indices"].values() for i in ids}
        families = sum(
            all(
                i in samples["indices"].get(n, ())
                for n in (req["base"], *(f"{latest}.{v}" for v in range(3)))
            )
            for i in positions
        )
        budgets.append(
            {
                **info,
                "base": req["base"],
                "latest": latest,
                "examples": samples["size"],
                "positions": len(positions),
                "full_families": families,
                "fallback": int(req["fallback"]),
                "token_gap": req["sample"]["standard"]["tokens"]
                - req["sample"]["paired"]["tokens"],
                **{
                    k: sum(r["seen"] for r in measurements if r["kind"] == k)
                    for k in ("parent", "sibling")
                },
            }
        )
        donor = cases[u["donor"]]["cards"]["B"]
        measured, examples = reuse(req, rows, donor, rows[key])
        overlaps.append(
            {
                **info,
                "base": rows[key]["base"],
                "mentions_X": c["mentions_X"],
                "donor": u["donor"],
                "shown": c["donor_source"],
                **measured,
            }
        )
        spans[str(c["slot"])] = examples
    return {
        "exposure": detail,
        "exposure_groups": list(summary(detail)),
        "delivery": budgets,
        "overlap": overlaps,
        "windows": {"size": ancestry.N, "matches": spans},
    }
