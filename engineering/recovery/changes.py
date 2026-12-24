"""Supplementary within-start comparisons. Private measurements never enter a prompt."""

from collections import Counter, defaultdict

from . import protocol as p
from .metrics import ERRORS, MISSING
from .protocol import require

FLAGS = ("near", "grasped", "lifted", "entered")


def kind(outcome):
    if outcome in ERRORS:
        return "fault"
    if outcome in MISSING:
        return "missing"
    return "success" if outcome == "success" else "completed_failure"


def arm_steps(actions):
    return sum(any(v != 0 for v in a[:6]) for a in actions)


def common(before, after):
    for i, (x, y) in enumerate(zip(before, after, strict=False)):
        if x != y:
            return i
    return min(len(before), len(after))


def compare(before, after):
    """Count only accepted commands. Include the reset in the physical prefix."""
    fields = (
        "common_commands",
        "common_states",
        "continuation",
        "changed_exception",
        "suffix_arm_steps",
    )
    if not (before and after):
        return dict.fromkeys(fields)
    a, b = before["episode"], after["episode"]
    require(
        all(a[k] == b[k] for k in ("seed", "layout_hash", "reset_sensor_hash"))
        and a["state_hashes"][0] == b["state_hashes"][0],
        "paired start",
    )
    n, m = len(a["actions"]), len(b["actions"])
    commands = common(a["actions"], b["actions"])
    states = common(a["state_hashes"], b["state_hashes"])
    continuation = n > 0 and commands == n and states == n + 1 and m > n
    x, y = [r["fault"].get("exception") for r in (before, after)]
    return dict(
        zip(
            fields,
            (
                commands,
                states,
                int(continuation),
                int(x != y) if x and y else None,
                arm_steps(b["actions"][n:]) if continuation else None,
            ),
            strict=True,
        )
    )


def comparison(old, new, parent, child, gate):
    out = {k: new[k] for k in ("pair", "slot", "arm", "index", "scene", "availability")}
    require(all(old[k] == out[k] for k in out if k != "arm"), "common layout")
    out.update(
        gate=gate,
        before=old["outcome"],
        proposed=new["outcome"],
        deployed=new["outcome"] if gate == "adopt" else old["outcome"],
    )
    for k in ("exception", "steps", "arm_steps", *FLAGS):
        out["parent_" + k], out[k] = old[k], new[k]
    return {**out, **compare(parent, child)}


def transitions(rows, field):
    grouped = defaultdict(Counter)
    for r in rows:
        grouped[kind(r["before"])][kind(r[field])] += 1
    return {key: dict(grouped[key]) for key in sorted(grouped)}


def physical(rows):
    result = {
        "attempts": len(rows),
        "zero_parent_steps": sum(r["parent_steps"] == 0 for r in rows),
        "continued": sum(r["continuation"] for r in rows),
        "continued_no_arm": sum(r["suffix_arm_steps"] == 0 for r in rows),
        "zero_arm_movement": sum(r["arm_steps"] == 0 for r in rows),
        "ran_to_limit": sum(r["steps"] == 100 for r in rows),
    }
    for k in FLAGS:
        result[k] = sum(r[k] is not None for r in rows)
        result["new_" + k] = sum(r[k] is not None and r["parent_" + k] is None for r in rows)
        result["lost_" + k] = sum(r[k] is None and r["parent_" + k] is not None for r in rows)
    return result


def behavior(rows, field):
    # For deployment, a change after a controller fault implies adoption.
    clear = [
        r
        for r in rows
        if r["before"] in ERRORS and kind(r[field]) in ("completed_failure", "success")
    ]
    return {
        "transitions": transitions(rows, field),
        "changed_exception": sum(
            r["changed_exception"] == 1 for r in rows if field == "proposed" or r["gate"] == "adopt"
        ),
        "fault_to_success": physical([r for r in clear if r[field] == "success"]),
        "fault_to_completed_failure": physical([r for r in clear if r[field] != "success"]),
    }


def by_layout(rows):
    result = {}
    for availability in sorted({r["availability"] for r in rows}):
        group = [r for r in rows if r["availability"] == availability]
        result[availability] = {
            "layouts": len({r["scene"] for r in group}),
            "positions": len(group),
            "transitions": transitions(group, "deployed"),
            "parent_faults": sum(r["before"] in ERRORS for r in group),
            "parent_success": sum(r["before"] == "success" for r in group),
            "deployed_faults": sum(r["deployed"] in ERRORS for r in group),
            "deployed_success": sum(r["deployed"] == "success" for r in group),
        }
    return result


def complete(pairs):
    """Require both actual trajectories for each start, including for rejected programs."""
    return [
        group
        for group in pairs.values()
        if all(r["before"] not in MISSING and r["proposed"] not in MISSING for r in group)
    ]


def net(group):
    return sum((r["proposed"] == "success") - (r["before"] == "success") for r in group)


def retention(groups):
    adopted = [group for group in groups if group[0]["gate"] == "adopt"]
    rejected = [group for group in groups if group[0]["gate"] != "adopt"]
    result = {}
    for key, items in (("adopted", adopted), ("rejected", rejected)):
        result[key] = {
            "complete": len(items),
            "net_gains": sum(net(g) > 0 for g in items),
            "net_losses": sum(net(g) < 0 for g in items),
            "net_ties": sum(net(g) == 0 for g in items),
        }
        for k in ("grasped", "lifted"):
            never = [g for g in items if all(r[k] is None for r in g)]
            result[key]["never_" + k] = len(never)
            result[key]["parent_only_" + k] = sum(
                any(r["parent_" + k] is not None for r in g) for g in never
            )
    return result


def examples(rows):
    """Resolve the illustration priorities without ranking by effect size."""
    chosen = {}
    missing = []

    def select(label, options):
        r = next(iter(options), None)
        if r is None:
            missing.append(label)
            return
        key = (r["pair"], r["arm"], r["index"])
        item = chosen.setdefault(
            key,
            {
                k: r[k]
                for k in ("pair", "slot", "arm", "index", "scene", "gate", "before", "proposed")
            },
        )
        item.setdefault("reasons", []).append(label)

    adopted = [
        r
        for r in rows
        if r["gate"] == "adopt" and r["before"] not in MISSING and r["proposed"] not in MISSING
    ]
    faults = [r for r in adopted if r["arm"] == "context" and r["before"] in ERRORS]
    select(
        "context_fault_recovery",
        (
            r
            for outcome in ("success", "completed_failure")
            for r in faults
            if kind(r["proposed"]) == outcome
        ),
    )
    for arm in ("context", "usual", "masked"):
        selected = [r for r in adopted if r["arm"] == arm]
        select(
            arm + "_gain",
            (r for r in selected if r["proposed"] == "success" and r["before"] != "success"),
        )
        select(
            arm + "_loss",
            (r for r in selected if r["proposed"] != "success" and r["before"] == "success"),
        )
        groups = defaultdict(list)
        for r in rows:
            if r["arm"] == arm and r["gate"] != "adopt":
                groups[r["slot"]].append(r)
        select(
            arm + "_missed",
            (
                r
                for g in complete(groups)
                if net(g) > 0
                for r in g
                if r["proposed"] == "success" and r["before"] != "success"
            ),
        )
    return {"selected": list(chosen.values()), "absent": missing}


def sensitivity(pairs):
    by_panel = defaultdict(list)
    for r in pairs:
        if r["arm"] in ("usual", "context"):
            by_panel[r["panel"]].append(r)
    results = []
    for panel in sorted(by_panel):
        others = [r for key, group in by_panel.items() if key != panel for r in group]
        n = sum(r["positions"] for r in others if r["arm"] == "context")

        def difference(field, subset):
            return sum(r[field] if r["arm"] == "context" else -r[field] for r in subset)

        results.append(
            {
                "excluded_panel": panel,
                "omitted": len(by_panel[panel]) // 2,
                "remaining": len(others) // 2,
                "positions_per_arm": n,
                "success_pp": 100 * difference("deployed_wins", others) / n if n else None,
                "fault_reduction_pp": -100 * difference("deployed_faults", others) / n
                if n
                else None,
            }
        )
    return results


def describe(rows, pairs):
    result = {"omit_panel": sensitivity(pairs), "arms": {}}
    protected = {row["slot"]: row["challenge_wins"] > 0 for row in pairs if row["arm"] == "parent"}
    for arm in p.ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        groups = defaultdict(list)
        for r in subset:
            groups[r["slot"]].append(r)
        by_wins = {}
        for value in (False, True):
            group = [r for r in pairs if r["arm"] == arm and protected[r["slot"]] == value]
            accepted = [r for r in group if r["status"] == "accepted"]
            by_wins["with_wins" if value else "without_wins"] = {
                "assigned": len(group),
                "accepted": len(accepted),
                "gates": dict(Counter(r["gate"] for r in accepted)),
            }
        result["arms"][arm] = {
            "proposed": behavior(subset, "proposed"),
            "deployed": behavior(subset, "deployed"),
            "availability": by_layout(subset),
            "retention": retention(complete(groups)),
            "challenge": by_wins,
        }
    return result


def ability(before, after):
    """Report parent capabilities explicitly, even when a proposal is missing."""
    witnessed = not set(before).intersection(MISSING)
    observed = witnessed and not set(after).intersection(MISSING)
    fault = bool(set(before).intersection(ERRORS))
    win = "success" in before
    clean = not set(after).intersection(ERRORS)
    preserved = all(b == "success" for a, b in zip(before, after, strict=True) if a == "success")
    convert = any(a in ERRORS and b == "success" for a, b in zip(before, after, strict=True))
    repaired = fault and clean and preserved
    return {
        "parent_complete": int(witnessed),
        "parent_fault": int(fault) if witnessed else None,
        "parent_fault_and_win": int(fault and win) if witnessed else None,
        "paired_complete": int(observed),
        "resolved_kept_positive": int(repaired and win) if observed else None,
        "resolved_no_prior_win": int(repaired and not win) if observed else None,
        "any_fault_to_win": int(convert) if observed else None,
        "resolved_with_conversion": int(repaired and convert) if observed else None,
    }


def evidence(group):
    complete = [r for r in group if r["paired_complete"]]
    return {
        "programs": len(group),
        "complete": len(complete),
        "changed_all_phases": sum(r["phases_changed"] == 4 for r in complete),
        **{
            key: sum(r[key] for r in complete)
            for key in (
                "parent_fault",
                "parent_fault_and_win",
                "resolved_kept_positive",
                "resolved_no_prior_win",
                "any_fault_to_win",
                "resolved_with_conversion",
            )
        },
    }


def programs(rows):
    parents = [r for r in rows if r["arm"] == "parent" and r["parent_complete"]]
    result = {
        "complete_parents": len(parents),
        "parent_fault": sum(r["parent_fault"] for r in parents),
        "parent_fault_and_win": sum(r["parent_fault_and_win"] for r in parents),
        "arms": {},
    }
    for arm in p.ARMS:
        group = [r for r in rows if r["arm"] == arm]
        result["arms"][arm] = {
            "direct": evidence(group),
            "adopted": evidence([r for r in group if r["gate"] == "adopt"]),
        }
    return result
