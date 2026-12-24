"""Descriptive counts alongside the registered paired score. No simulator dependencies."""

from collections import Counter
from statistics import median

from . import metrics, planning, scoring
from .scoring import GAP, PRESENT, STRATA, WIN, motion, require

EVENTS = ("near", "grasped", "lifted", "entered")
MISSING = {GAP, "unavailable"}
GUARDED = ("post", "wrapped", "focused")


def measured(rows):
    observed = [r for r in rows if r["outcome"] not in MISSING]
    return {
        "assigned": len(rows),
        "observed": len(observed),
        "actions": sum(r["steps"] for r in observed),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "milestones": {k: sum(r[k] is not None for r in observed) for k in EVENTS},
        "episodes_with_rounding": sum(r["rounded"] > 0 for r in observed),
        "max_rounded": max((r["rounded"] for r in observed), default=None),
        "policy_s": sum(r["policy_s"] for r in observed),
        "elapsed_s": sum(r["elapsed_s"] for r in observed),
    }


def cost(before, after):
    """Timing is descriptive. Compare only equal motion on entirely observed pairs."""
    differences = [
        1000 * (b["policy_s"] - a["policy_s"])
        for a, b in zip(before, after, strict=True)
        if a["policy"] != b["policy"] and a["outcome"] not in MISSING and motion(a, b)
    ]
    n = len(differences)
    return {
        "paired": n,
        "mean_change_ms": sum(differences) / n if n else None,
        "median_change_ms": median(differences) if n else None,
    }


def protected(before, after, flags):
    counts = Counter()
    for a, b, tag in zip(before, after, flags, strict=True):
        if tag not in PRESENT:
            continue
        if a["outcome"] in MISSING or b["outcome"] in MISSING:
            counts["incomplete"] += 1
        else:
            side = "shared" if a["policy"] == b["policy"] else "separate"
            counts[side] += 1
            counts["matched_" + side] += int(motion(a, b))
            counts["location_change"] += int(
                (a["exception"], a["line"]) != (b["exception"], b["line"])
            )
    return {
        k: counts[k]
        for k in (
            "shared",
            "matched_shared",
            "separate",
            "matched_separate",
            "incomplete",
            "location_change",
        )
    }


def by_stratum(rows, tags):
    out = {k: [] for k in STRATA}
    for r, tag in zip(rows, tags, strict=True):
        if tag is None:
            require(r["outcome"] == GAP, "unknown stratum requires interrupted run")
            continue
        out[tag].append(r)
    return out


def transitions(before, after, tags):
    """Keep changes of success separate from changes of execution outcome."""
    counts = Counter()
    for a, b, f in zip(before, after, tags, strict=True):
        x, y = a["outcome"], b["outcome"]
        if x in MISSING or y in MISSING:
            counts["incomplete"] += 1
            continue
        counts["matched"] += 1
        change = (y == WIN) - (x == WIN)
        if change:
            counts["gain" if change > 0 else "loss"] += 1
            counts["present" if f in PRESENT else "missing"] += change
        elif x == WIN:
            counts["both"] += 1
        else:
            counts["neither"] += 1
    return {
        k: counts[k]
        for k in ("matched", "incomplete", "both", "gain", "loss", "neither", "present", "missing")
    }


def guarded_cost(original, edited, guarded, flags):
    expected = [a if f in PRESENT else b for a, b, f in zip(original, edited, flags, strict=True)]
    return cost(expected, guarded)


def routing_tags(panels, flags):
    # The frozen routing counter validates its tag before skipping a gap.
    # An unobserved reset is in no stratum and cannot count toward either route.
    for i, tag in enumerate(flags):
        if tag is None:
            require(all(seq[i]["outcome"] == GAP for seq in panels.values()), "unknown reset")
    return [t or "neither" for t in flags]


def one_case(panels, flags):
    result = scoring.fixed(panels, routing_tags(panels, flags))
    if None in flags:
        groups = {k: by_stratum(v, flags) for k, v in panels.items()}
        result["strata"] = {
            tag: {r: scoring.compare(groups["parent"][tag], d[tag]) for r, d in groups.items()}
            for tag in STRATA
        }
    return {
        **result,
        "examples": scoring.fixed_examples(panels),
        "work": {role: measured(rows) for role, rows in panels.items()},
        "routing_cost": guarded_cost(panels["parent"], panels["open"], panels["guard"], flags),
        "transitions": {
            name: transitions(panels["parent"], panels[name], flags) for name in ("open", "guard")
        },
    }


def effects(panels, flags):
    old = panels["parent"]
    return {
        "programs": {name: scoring.compare(old, rows) for name, rows in panels.items()},
        "transitions": {
            f"{a}-{b}": transitions(panels[b], panels[a], flags) for a, b in metrics.CONTRASTS
        },
        "routing": scoring.routing(
            old, panels["open"], panels["post"], routing_tags(panels, flags)
        ),
        "protected": {role: protected(old, panels[role], flags) for role in GUARDED},
    }


def comparison(groups, data, families, flags, *, intervals=True):
    """Score one observation per slot, role and layout, even when dispatch was shared."""
    blocks, parents = [], []
    pooled = {k: [] for k in planning.LABELS}
    for group in groups:
        slot = group["slot"]
        values = data[slot]
        require(values.keys() == pooled.keys(), "five roles")
        block = {
            "slot": slot,
            "family": families[slot],
            "entries": group["entries"],
            "outcomes": {k: [r["outcome"] for r in v] for k, v in values.items()},
        }
        blocks.append(block)
        parents.append(
            {
                "slot": slot,
                "family": families[slot],
                "sources": group["sources"],
                **effects(values, flags),
            }
        )
        for k, r in values.items():
            pooled[k].extend(r)
    tags = flags * len(groups)
    total = effects(pooled, tags)
    for name, row in total["programs"].items():
        # These are parent-level conditions. Never test them on a concatenated panel.
        parts = [p["programs"][name] for p in parents]
        row.update(
            adopted=sum(p["sources"][name] != "parent" for p in parents),
            assessable=sum(p["complete_repair"] is not None for p in parts),
            complete_repair=sum(p["complete_repair"] is True for p in parts),
            with_conversion=sum(p["with_conversion"] is True for p in parts),
            exact_with_conversion=sum(
                p["with_conversion"] is True and p["exact_wins"] == p["original_wins"]
                for p in parts
            ),
        )
    buckets = {k: by_stratum(v, tags) for k, v in pooled.items()}
    strata = {}
    for tag in STRATA:
        old = buckets["parent"][tag]
        strata[tag] = {}
        for role, rs in buckets.items():
            r = scoring.compare(old, rs[tag])
            for key in ("complete_repair", "with_conversion"):
                del r[key]
            strata[tag][role] = r
    return {
        **total,
        "by_parent": parents,
        "strata": strata,
        "work_including_shared": {k: measured(v) for k, v in pooled.items()},
        "routing_cost": guarded_cost(pooled["parent"], pooled["open"], pooled["post"], tags),
        "estimates": metrics.estimate(blocks, intervals=intervals),
        "examples": metrics.examples(blocks),
    }


def diagnoses(order, decisions, parents, proposals, flags):
    """Evaluate every proposal, including unavailable slots and unselected twins."""
    gates = {r: Counter() for r in planning.RULES}
    reranked = Counter()
    gate_pairs = Counter()
    routing = Counter()
    preserved = Counter()
    rates = {r: Counter() for r in planning.RULES}
    changed = Counter()
    for slot, result in zip(order, decisions, strict=True):
        require(slot == result["slot"], "choice order")
        parent = parents[slot, "parent"]
        tags = [flags[r["scene"]] for r in parent]
        chosen = result["choices"]
        key = (bool(chosen["open"]), bool(chosen["wrapped"]))
        if all(key):
            reranked["same" if chosen["open"] == chosen["wrapped"] else "different"] += 1
        else:
            reranked[
                {
                    (False, False): "neither",
                    (True, False): "only_open",
                    (False, True): "only_wrapped",
                }[key]
            ] += 1
        for i in range(1, planning.ROUNDS + 1):
            values = {k: proposals[slot, f"{k}{i}"] for k in planning.RULES}
            for rule, rows in values.items():
                ref = result["proposals"][f"{rule}{i}"]
                gate = planning.gate([p["outcome"] for p in parent], [r["outcome"] for r in rows])
                require(ref["gate"] == gate, "candidate score")
                gates[rule][gate] += 1
                rates[rule].update(r["outcome"] for r in rows)
                if gate != "unavailable":
                    c = scoring.compare(parent, rows)
                    changed[rule] += c["observed"] - c["identical"]
            op, wr, fo = values["open"], values["wrapped"], values["focused"]
            pair = [result["proposals"][f"{r}{i}"]["gate"] for r in ("open", "wrapped")]
            gate_pairs["/".join(pair)] += 1
            if op[0]["policy"]:
                twins = [
                    [{**r, "outcome": GAP} if r["outcome"] == "unavailable" else r for r in twin]
                    for twin in (op, wr)
                ]
                routing.update(scoring.routing(parent, *twins, tags))
            if fo[0]["policy"]:
                preserved.update(protected(parent, fo, tags))
    return {
        "gates": {k: dict(v) for k, v in gates.items()},
        "outcomes": {k: dict(v) for k, v in rates.items()},
        "changed_complete": {k: changed[k] for k in planning.RULES},
        "open_wrapped_gates": dict(gate_pairs),
        "open_wrapped_choices": dict(reranked),
        "open_wrapped_routing": dict(routing),
        "focused_protection": dict(preserved),
    }
