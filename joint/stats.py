"""Paired native-success contrasts. Preserve layout and search dependence."""

import numpy as np

from .evolution import METHODS
from .policy import require

BOOT_SEED = 2026121913
DRAWS = 10_000


def successes(row):
    x = np.asarray(list(row["outcomes"]))
    require(
        len(x) == row["starts"]
        and np.isin(x, ["W", "-", "E"]).all()
        and (x == "W").sum() == row["wins"]
        and (x == "E").sum() == row["errors"],
        "assessment indicators",
    )
    return (x == "W").astype(int)


def contrasts(delta, *, draws=DRAWS):
    """Resample whole layout columns and, for method comparisons, search rows."""
    n, m = delta.shape
    rng = np.random.default_rng(BOOT_SEED)
    by_group = delta.sum(axis=1)
    totals = np.empty(draws, dtype=int)
    for begin in range(0, draws, 250):
        out = totals[begin : begin + 250]
        rows = rng.multinomial(n, np.ones(n) / n, size=len(out))
        columns = rng.multinomial(m, np.ones(m) / m, size=len(out))
        out[:] = ((rows @ delta) * columns).sum(axis=1)
    low, high = np.quantile(totals, [0.025, 0.975])
    return {
        "n": int(delta.size),
        "gains": int((delta == 1).sum()),
        "losses": int((delta == -1).sum()),
        "delta": int(delta.sum()),
        "interval": [round(float(v / delta.size), 8) for v in (low, high)],
        "by_group": by_group.tolist(),
    }


def assess(plan, data):
    groups = {
        m: np.stack([successes(data["groups"][f"{g['seed']}/{m}"]) for g in plan["groups"]])
        for m in METHODS
    }
    methods = {m: contrasts(groups["joint"] - groups[m]) for m in METHODS[1:]}
    controls = {k: successes(r)[None, :] for k, r in data["policies"].items()}
    practical = {
        k: contrasts(controls["selected"] - x) for k, x in controls.items() if k != "selected"
    }
    interaction = contrasts(
        controls["selected"]
        - controls["start_grasp"]
        - controls["no_refit"]
        + controls["start_grasp_no_refit"]
    )
    return {
        "joint_minus": methods,
        "selected_minus": practical,
        "grasp_by_refit": {k: interaction[k] for k in ("n", "delta", "interval")},
    }
