"""Cross-check the registered estimates with different algorithms and raw column indexing."""

import bisect
import csv
import json
import lzma
from collections import defaultdict
from itertools import product

from .scoring import require
from .sourcecheck import HERE, read


def assignments(changes):
    """Count all assignments, including zero-change flips, in at most two lists of 4096 sums."""

    def sums(seq):
        return sorted(
            sum(v * k for v, k in zip(seq, signs, strict=True))
            for signs in product((-1, 1), repeat=len(seq))
        )

    cut = len(changes) // 2
    left, right = sums(changes[:cut]), sums(changes[cut:])
    size = len(left) * len(right)
    delta = abs(sum(changes))
    if delta == 0:
        return size, size
    extreme = sum(
        bisect.bisect_right(right, -delta - x) + len(right) - bisect.bisect_left(right, delta - x)
        for x in left
    )
    return extreme, size


def interval(rows, groups, seed, draws):
    """Use random multiplicities of parents and layouts, independent of grouped row indexing."""
    import numpy as np

    cols = len(rows[0])
    unique = sorted(set(groups))
    lookup = [unique.index(g) for g in groups]
    rng = np.random.default_rng(seed)
    permuted = rng.integers(len(unique), size=(draws, len(unique)))
    weights = np.array([np.bincount(ids, minlength=len(unique))[lookup] for ids in permuted])
    observed = np.asarray(rows, dtype=np.int64)
    values = []
    for first in range(0, draws, 128):
        counts = weights[first : first + 128]
        sampled = rng.integers(cols, size=(len(counts), cols))
        frequencies = np.array([np.bincount(v, minlength=cols) for v in sampled])
        wins = np.sum((counts @ observed) * frequencies, axis=1)
        values.extend(100 * wins / (counts.sum(axis=1) * cols))
    if max(values) == min(values):
        return None
    return np.quantile(values, [0.025, 0.975], method="linear").tolist()


def verify(*, intervals=False):
    """Join directly by source and seed. Never take method totals from the scoring module."""
    registration = read(HERE / "registration.json")
    choices = read(HERE / "deployment.json")["data"]["assignments"]
    family = {r["slot"]: r["family"] for r in read(HERE / "catalogue.json")["parents"]}
    groups = [family[g["slot"]] for g in choices]
    scenes = read(HERE / "assessment.json")["data"]["scenes"]
    outcome = defaultdict(dict)
    with lzma.open(HERE / "results" / "test.csv.xz", "rt", newline="") as file:
        for record in csv.DictReader(file):
            key = int(record["slot"]), record["policy"]
            s = int(record["scene"])
            require(s not in outcome[key], "distinct observations")
            outcome[key][s] = record["outcome"]
    require(all(set(v) == set(scenes) for v in outcome.values()), "common physical layout index")
    result = json.loads((HERE / "results" / "summary.json").read_bytes())["results"]
    scores = result["estimates"]
    sample = len(choices) * len(scenes)
    primary = None
    for target, events in (
        ("success", {"success"}),
        ("faults", {"policy_error", "invalid_action", "policy_timeout"}),
    ):
        for name, estimate in scores[target].items():
            first, second = name.split("-")
            matrix = []
            for g in choices:
                x, y = [outcome[g["slot"], g["entries"][k]] for k in (first, second)]
                matrix.append([(x[s] in events) - (y[s] in events) for s in scenes])
            totals = list(map(sum, matrix))
            require(
                estimate["positions"] == sample
                and estimate["difference"] == sum(totals)
                and estimate["effect_pp"] == 100 * sum(totals) / sample
                and totals == [p["difference"] for p in estimate["sensitivity"]["parents"]],
                "independent paired estimate",
            )
            if target == "success" and name == "focused-open":
                primary = assignments(totals)
                tail, m = primary
                registered = estimate["randomization"]
                require(
                    registered["p"] == tail / m
                    and registered["tail"] * (2 ** totals.count(0)) == tail
                    and registered["assignments"] * (2 ** totals.count(0)) == m
                    and estimate["observed_half_point"]
                    == (estimate["effect_pp"] >= registration["useful_pp"]),
                    "exhaustive randomization",
                )
            if intervals:
                bounds = interval(
                    matrix,
                    groups,
                    registration["plan"]["seeds"]["bootstrap"],
                    registration["bootstrap"],
                )
                saved = estimate["crossed_95_pp"]
                require(
                    (saved is None and bounds is None)
                    or (
                        saved is not None
                        and bounds is not None
                        and all(abs(x - y) < 1e-10 for x, y in zip(saved, bounds, strict=True))
                    ),
                    "frequency-weighted interval",
                )
    require(primary is not None, "primary assessment")
    return primary
