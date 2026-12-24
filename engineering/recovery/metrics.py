"""Prespecified paired endpoints. This module reads no programs or private simulator state."""

from collections import Counter

import numpy as np
from scipy.stats import t as student

from . import protocol as p
from .protocol import require

ERRORS = ("policy_error", "invalid_action", "policy_timeout")
MISSING = ("interrupted", "unavailable")
PRIMARY = ("context", "usual")
DRAWS = 10000


def randomization(counts):
    """Two-sided exact test under the sharp null for a randomized pair of prompt positions."""
    distribution = Counter({0: 1})
    for diff in counts:
        if diff:
            update = Counter()
            for value, count in distribution.items():
                update[value + diff] += count
                update[value - diff] += count
            distribution = update
    observed = abs(sum(counts))
    total = sum(distribution.values())
    extreme = sum(c for k, c in distribution.items() if abs(k) >= observed)
    return {"two_sided_p": extreme / total, "extreme": extreme, "assignments_excluding_ties": total}


def interval(values):
    return [float(v) for v in np.quantile(values, [0.025, 0.975], method="linear")]


def omit(values, scale):
    if len(values) < 2:
        return None
    return [
        float(scale * (sum(values) - x) / (len(values) - 1)) for x in (max(values), min(values))
    ]


def contrast(diff):
    """A row is one matched parent. Every column is one shared assessment start."""
    n, m = diff.shape
    require(n > 0 and m > 0 and np.isin(diff, [-1, 0, 1]).all(), "paired data")
    counts = [int(x) for x in diff.sum(axis=1)]
    avg = 100 * sum(counts) / (n * m)
    result = {
        "effect_pp": avg,
        "better": sum(x > 0 for x in counts),
        "tied": counts.count(0),
        "worse": sum(x < 0 for x in counts),
        "net_by_parent": counts,
        "student_95_pp": None,
        "parent_bootstrap_pp": None,
        "crossed_bootstrap_pp": None,
        "omit_parent_pp": omit(counts, 100 / m),
        "omit_layout_pp": omit(diff.sum(axis=0).tolist(), 100 / n),
        **randomization(counts),
    }
    # Avoid reporting a zero-width confidence interval from unvarying observed rows.
    rng = np.random.default_rng(p.SEEDS["bootstrap"])
    rows = rng.integers(n, size=(DRAWS, n))
    cols = rng.integers(m, size=(DRAWS, m))
    if n > 1 and len(set(counts)) > 1:
        rates = np.array(counts, dtype=float) * 100 / m
        half = float(student.ppf(0.975, n - 1) * rates.std(ddof=1) / np.sqrt(n))
        result["student_95_pp"] = [avg - half, avg + half]
        result["parent_bootstrap_pp"] = interval(rates[rows].mean(axis=1))
    if n > 1 and m > 1:
        samples = np.empty(DRAWS)
        for start in range(0, DRAWS, 100):
            idx = slice(start, start + 100)
            samples[idx] = diff[rows[idx, :, None], cols[idx, None, :]].mean(axis=(1, 2)) * 100
        if np.ptp(samples):
            result["crossed_bootstrap_pp"] = interval(samples)
    return result


def compare(parent, child):
    """Matched actual outcomes. Unavailable revisions do not cure a failure."""
    old = np.isin(parent, ERRORS)
    new = np.isin(child, ERRORS)
    missing = np.isin(child, MISSING)
    before = parent == "success"
    after = child == "success"
    ok = ~new & ~missing
    return {
        "attempts": int(parent.size),
        "wins": int(after.sum()),
        "wins_percent": 100 * int(after.sum()) / parent.size,
        "faults": int(new.sum()),
        "faults_percent": 100 * int(new.sum()) / parent.size,
        "exceptions": int((child == "policy_error").sum()),
        "no_observation": int(missing.sum()),
        "parents_with_win": int(after.any(axis=1).sum()),
        "parents_with_fault": int(new.any(axis=1).sum()),
        "parents_observed_fault_free": int(ok.all(axis=1).sum()),
        "parents_with_net_win_gain": int((after.sum(axis=1) > before.sum(axis=1)).sum()),
        "parents_with_net_win_loss": int((after.sum(axis=1) < before.sum(axis=1)).sum()),
        "wins_kept": int((before & after).sum()),
        "wins_gained": int((~before & after).sum()),
        "wins_lost": int((before & ~after).sum()),
        "parent_fault_to_success": int((old & after).sum()),
        "parent_fault_to_clean_failure": int((old & ok & ~after).sum()),
        "fault_persisted": int((old & new).sum()),
        "parent_fault_unobserved": int((old & missing).sum()),
        "new_fault": int((~old & ~np.isin(parent, MISSING) & new).sum()),
    }


def matrices(blocks):
    m = len(blocks[0]["test"]["parent"])
    original = {arm: np.array([b["test"][arm] for b in blocks], dtype="U32") for arm in p.OPTIONS}
    deployed = {k: v.copy() for k, v in original.items()}
    for i, b in enumerate(blocks):
        require(b["gate"].keys() == set(p.ARMS), "arm coverage")
        for arm in p.OPTIONS:
            outcomes = b["test"][arm]
            require(
                len(outcomes) == m
                and set(outcomes)
                <= {"truncated", "success", "terminated", "step_limit", *ERRORS, *MISSING},
                "test outcomes",
            )
            if arm != "parent":
                reason = b["gate"][arm]
                require(reason in ("adopt", "unavailable", "no_reduction", "lost_success"), "gate")
                if reason == "adopt":
                    require("unavailable" not in outcomes, "deployed source")
                else:
                    # All arrays below use common-width strings for parent fallback.
                    deployed[arm][i] = original["parent"][i]
    return original, deployed


def paired(deployed, left, right, *, faults=False):
    a, b = deployed[left], deployed[right]
    signs = [np.isin(x, ERRORS) if faults else x == "success" for x in (a, b)]
    diff = signs[0].astype(int) - signs[1].astype(int)
    result = contrast(diff)
    result.update(left=left, right=right)
    # Conservative endpoints allow even shared gaps to vary independently.
    m1, m2 = a == "interrupted", b == "interrupted"
    result["interruption_bounds_pp"] = [
        float(result["effect_pp"] - 100 * m2.sum() / a.size),
        float(result["effect_pp"] + 100 * m1.sum() / a.size),
    ]
    return result


def estimate(blocks):
    if not blocks:
        return {"parents": 0, "primary": None, "secondary": None}
    require(len({b["slot"] for b in blocks}) == len(blocks), "independent parent labels")
    raw, deploy = matrices(blocks)
    parent = raw["parent"]
    diagnostic = {a: np.array([b["diagnostic"][a] for b in blocks]) for a in p.OPTIONS}
    original = diagnostic["parent"]
    require(all(v.shape == (len(blocks), 8) for v in diagnostic.values()), "diagnostic shape")
    result = {
        "parents": len(blocks),
        "starts": parent.shape[1],
        "positions_per_arm": int(parent.size),
        "primary": paired(deploy, *PRIMARY),
        "secondary": paired(deploy, "usual", "context", faults=True),
        "ablation": paired(deploy, "usual", "masked"),
        "ablation_fault_reduction": paired(deploy, "masked", "usual", faults=True),
        "vs_parent": {a: paired(deploy, a, "parent") for a in p.ARMS},
        "direct_success": paired(raw, *PRIMARY),
        "deployed": {k: compare(parent, x) for k, x in deploy.items()},
        "direct": {k: compare(parent, x) for k, x in raw.items()},
        "diagnostic": {k: compare(original, x) for k, x in diagnostic.items()},
        "policies": {},
        "strata": {},
    }
    for arm in p.ARMS:
        decisions = Counter(b["gate"][arm] for b in blocks)
        adopted = np.array([b["gate"][arm] == "adopt" for b in blocks])
        post = raw[arm]
        original_error = np.isin(parent, ERRORS)
        clean = ~np.isin(post, (*ERRORS, *MISSING)).any(axis=1)
        preserved = ~((parent == "success") & (post != "success")).any(axis=1)
        result["policies"][arm] = {
            "gates": dict(sorted(decisions.items())),
            "screen_clean": int((adopted & ~np.isin(diagnostic[arm], ERRORS).any(axis=1)).sum()),
            "test_clean_among_adopted": int((adopted & clean).sum()),
            "test_parent_fault_recurred": int(original_error.any(axis=1).sum()),
            "adopted_repaired_retaining_wins": int(
                (adopted & clean & preserved & original_error.any(axis=1)).sum()
            ),
            "held_out_additional_win_and_no_loss": int(
                (
                    adopted & preserved & ((post == "success") & (parent != "success")).any(axis=1)
                ).sum()
            ),
        }
    for flag in ("missing_target", "partial"):
        for value in (True, False):
            which = np.array([b[flag] == value for b in blocks])
            if which.any():
                result["strata"][f"{flag}_{int(value)}"] = {
                    "parents": int(which.sum()),
                    "deployed": {a: compare(parent[which], x[which]) for a, x in deploy.items()},
                }
    return result
