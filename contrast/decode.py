"""Can a diagnostic fitted on one task recognize a lift on the other? No model calls."""

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np

from discovery.design import check
from intent import markers

from . import around, dataset, export, intervals, plan, signals
from . import check as independent

TASKS = ("peg", "assembly")
STAGES = ("fork", "validation")
REPEATS = range(17)
BASE = ("bias", "H", "positive", "negative", "relative_time", "before", "after")
EXTRA = tuple(f"{k}_{j}" for j in ("before", "at", "after") for k in ("z_dm", "gap_dm", "command"))
SCOPE = plan.HERE / "DECODE_RU.md"


def fit(features, labels):
    """Newton's method for the pre-specified penalized negative log likelihood."""
    x, y = np.asarray(features, float), np.asarray(labels, float)
    check(
        x.ndim == 2 and len(x) > 0 and y.shape == (len(x),) and np.all(np.isin(y, [0, 1])),
        "binary classification data",
    )
    check(np.all(np.isfinite(x)) and np.all(x[:, 0] == 1), "finite features with intercept")
    w = np.zeros(x.shape[1])
    eye = np.eye(len(w))

    def loss(b):
        return np.logaddexp(0.0, (1.0 - 2.0 * y) * (x @ b)).sum() + (b @ b) / 2

    for _ in range(80):
        p = predict(x, w)
        g = x.T @ (p - y) + w
        if np.max(np.abs(g)) < 1e-8:
            return w
        h = x.T @ ((p * (1 - p))[:, None] * x) + eye
        step = np.linalg.solve(h, g)
        value = loss(w)
        scale = 1.0
        while loss(w - scale * step) > value - 0.0001 * scale * (g @ step) + 1e-12:
            scale /= 2.0
            check(scale > 1e-12, "line search")
        w -= scale * step
    raise ValueError("Logistic fit failed to converge")


def predict(x, weights):
    return np.exp(-np.logaddexp(0.0, -(np.asarray(x) @ weights)))


def features(hold, kind, t, n, samples):
    """Only public information enters x. Missing offsets are identical for both windows."""
    check(hold in (0, 1) and kind in ("L+", "L0", "R") and 0 <= t < n, "marked step")
    points = {j: (z / 100, gap / 100, sign or 0) for j, z, gap, sign in samples}
    check(
        len(points) == len(samples) and 0 in points and set(points) <= set(around.OFFSETS),
        "known hand offsets",
    )
    base = [
        1,
        hold,
        int(kind == "L+"),
        int(kind == "L0"),
        t / n,
        int(-5 in points),
        int(10 in points),
    ]
    return base + [x for i in around.OFFSETS for x in points.get(i, (0, 0, 0))]


def prepare(trial, recorded):
    """Extract the marker and all fixed draws from this single original trajectory."""
    stage, task = trial["stage"], trial["task"]
    check(stage in STAGES and task in TASKS and trial["arm"] != "anchor", "development only")
    ep = recorded["episode"]
    report = signals.read(recorded)
    actual, status = markers.observe(recorded)
    hold = int(actual["hold"] is not None)
    check(
        report["status"] == "matched"
        and report["run"] == 1
        and hold == int(trial["H"])
        and status == trial["outcome"]
        and trial["fault"] == "0",
        "same eligible execution",
    )
    kind, t = intervals.mark(report, recorded["notes"])
    hand, actions = recorded["hand"], ep["actions"]
    n = len(actions)
    check(int(trial["steps"]) == len(hand) - 1 == n and n >= 15, "hand and action time")
    offsets = [i for i in around.OFFSETS if 0 <= t + i <= n]

    def make(center):
        return features(hold, kind, t, n, intervals.sample(hand, actions, center, offsets))

    unit = trial["unit"]
    key = unit if stage == "fork" else unit + "/validation"
    controls = [
        intervals.random_time(
            key + (f"/control-{i}" if i else ""), int(trial["turn"]), int(trial["index"]), n
        )
        for i in REPEATS
    ]
    check(all(5 <= v <= n - 10 for v in controls), "all offsets available at control time")
    event = make(t)
    label = "lifted" if task == "peg" else "piece_1_lifted"
    lifted = int(label in ep["milestones"])
    check(lifted == int(trial["lift"]), "same measured lift")
    ids = {k: trial[k] for k in ("unit", "task", "stage", "version", "index", "record")}
    info = {
        **ids,
        "kind": kind,
        "time": t,
        "steps": n,
        "control_time": controls[0],
        "observations": len(offsets),
        "lift": lifted,
    }
    return info, {
        "base": event[: len(BASE)],
        "event": event,
        **{f"control{i}": make(center) for i, center in enumerate(controls)},
    }


def collect(trials, fetch):
    episodes = []
    eligible = set()
    for trial in trials:
        if (
            trial["stage"] not in STAGES
            or trial["arm"] == "anchor"
            or trial["fault"] != "0"
            or trial["run"] != "1"
            or trial["status"] != "matched"
        ):
            continue
        if trial["record"] in eligible:
            continue
        eligible.add(trial["record"])
        episodes.append(prepare(trial, fetch(trial)))
    return episodes


def value(x):
    return round(float(x), 10)


def score(records, prediction):
    target = np.array([info["lift"] for info in records])
    check(
        len(target) > 0 and all(p.shape == target.shape for p in prediction.values()),
        "same outcomes",
    )
    return {name: float(np.mean((p - target) ** 2)) for name, p in prediction.items()}


def risks(errors):
    return {
        "base": value(errors["base"]),
        "event": value(errors["event"]),
        "control": value(errors["control0"]),
        "control_minus_event": value(errors["control0"] - errors["event"]),
        "base_minus_event": value(errors["base"] - errors["event"]),
    }


def estimate(episodes, units):
    groups = defaultdict(list)
    identities = set()
    for info, x in episodes:
        check(
            info["stage"] in STAGES
            and info["task"] in TASKS
            and units[info["unit"]]["task"] == info["task"]
            and info["record"] not in identities,
            "disjoint development recordings",
        )
        identities.add(info["record"])
        groups[info["task"], info["stage"]].append((info, x))

    scores, sensitivity, forecasts, coefficients = [], [], [], {}
    unavailable = dict.fromkeys(
        ("base", "event", "control", "control_minus_event", "base_minus_event")
    )
    transferred = []
    for source in TASKS:
        train = groups[source, "fork"]
        check(train, "source training episodes")
        names = tuple(train[0][1].keys())
        labels = [r["lift"] for r, _ in train]
        weights = {name: fit([x[name] for _, x in train], labels) for name in names}
        coefficients[source] = {name: list(map(value, w)) for name, w in weights.items()}
        for target in TASKS:
            test = groups[target, "validation"]
            check(test, "target validation episodes")
            info = [r for r, _ in test]
            predictions = {
                name: predict([x[name] for _, x in test], w) for name, w in weights.items()
            }
            for i, r in enumerate(info):
                forecasts.append(
                    {
                        **r,
                        "source": source,
                        **{name: value(p[i]) for name, p in predictions.items()},
                    }
                )
            common = {
                "source": source,
                "target": target,
                "n_fit": len(train),
                "fit_lifts": sum(labels),
            }
            grouped = []
            for unit in sorted(k for k, u in units.items() if u["task"] == target):
                ids = [i for i, r in enumerate(info) if r["unit"] == unit]
                group = [info[i] for i in ids]
                stats = {}
                if ids:
                    stats = score(group, {k: p[ids] for k, p in predictions.items()})
                    grouped.append(stats)
                scores.append(
                    {
                        **common,
                        "unit": unit,
                        "n": len(ids),
                        "lifts": sum(r["lift"] for r in group),
                        **(risks(stats) if ids else unavailable),
                    }
                )
            check(grouped, "target units")
            macro = {name: mean(g[name] for g in grouped) for name in names}
            scores.append(
                {
                    **common,
                    "unit": "mean",
                    "n": len(test),
                    "lifts": sum(r["lift"] for r in info),
                    **risks(macro),
                }
            )
            if source != target:
                transferred.append(macro)
                sensitivity.extend(draws(source, target, macro))
    averaged = {name: mean(g[name] for g in transferred) for name in transferred[0]}
    sensitivity.extend(draws("both", "both", averaged))
    parameters = {
        "base": list(BASE),
        "expanded": list(BASE + EXTRA),
        "penalty": 1,
        "weights": coefficients,
        "scope": independent.sha(SCOPE.read_bytes()),
    }
    return {
        "decode_models": parameters,
        "decode_scores": scores,
        "decode_controls": sensitivity,
        "decode_predictions": forecasts,
    }


def draws(source, target, macro):
    for i in REPEATS:
        control = macro[f"control{i}"]
        yield {
            "source": source,
            "target": target,
            "draw": i,
            "base": value(macro["base"]),
            "event": value(macro["event"]),
            "control": value(control),
            "control_minus_event": value(control - macro["event"]),
            "base_minus_event": value(macro["base"] - macro["event"]),
        }


def same_windows(episodes, ledger, costs):
    """Match the earlier message projections for every eligible training row in common."""
    index = {
        (r["unit"], r["version"], int(r["index"])): (r, x)
        for r, x in episodes
        if r["stage"] == "fork"
    }
    for row in costs:
        slot = row["slot"]
        for mode, model in (("event", "event"), ("random", "control0")):
            for v, layout, kind, t, center, samples in ledger["by_slot"][slot][mode]["rows"]:
                if t is None:
                    continue
                r, x = index[row["unit"], row["prior"] + "." + str(v), layout]
                check(
                    (kind, t, center)
                    == (r["kind"], r["time"], r["time" if mode == "event" else "control_time"])
                    and x[model] == features(x["base"][1], kind, t, r["steps"], samples),
                    "same recorded timing comparison",
                )


def derive(root):
    independent.verify()

    def fetch(t):
        original = independent.read(dataset.path_for(root, t))
        check(t["record"] == independent.digest(original), "unchanged development record")
        return original["result"]

    records = collect(independent.table(export.OUT / "trials.csv"), fetch)
    same_windows(
        records,
        independent.read(export.OUT / "intervals.json"),
        independent.table(export.OUT / "interval_cost.csv"),
    )
    return estimate(records, dataset.units())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    outputs = derive(args.root)
    for name, rows in outputs.items():
        export.write(export.OUT, name, rows, args.save)
    for r in outputs["decode_scores"]:
        if r["unit"] == "mean":
            print(r)
    print("Transfer", outputs["decode_controls"][-17])


if __name__ == "__main__":
    main()
