"""Independent, standard-library review of the phase intervention tables.

Run beside the published receipts with python3 -I -S check.py.
Add --intervals in an environment containing NumPy to check resampling too.
"""

import argparse
import csv
import hashlib
import json
import lzma
import random
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("masked", "usual", "context")
RULES = ("full", "site", "other", "subset")
BITS = {"perceive": 1, "grasp": 2, "transport": 4, "place": 8}
FAULTS = {"policy_error", "policy_timeout", "invalid_action"}
GAPS = {"unavailable", "interrupted"}
WIN = "success"
OBSERVED = FAULTS | {"success", "truncated", "step_limit", "terminated"}
METRICS = ("success", "fault", "grasped", "lifted")
LABELS = ["parent", *(f"{a}_{r}" for a in ARMS for r in RULES)]


def require(ok, label):
    if not ok:
        raise ValueError(f"Phase check failed at {label}")


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def read(path):
    item = json.loads(path.read_bytes())
    require(item.pop("checksum") == digest(item), path.name)
    return item


def records(path):
    opener = lzma.open if path.suffix == ".xz" else open
    with opener(path, "rt", newline="") as stream:
        return list(csv.DictReader(stream))


def stats(row):
    return sum(x == WIN for x in row), sum(x in FAULTS for x in row)


def choose(results, site):
    """Independently apply per-start win protection before ranking any variants."""
    full = max(results)
    base = results[0]
    require(len(base) == 8 and GAPS.isdisjoint(base), "complete parent")
    require(set(results) == {i for i in range(16) if i | full == full}, "complete subset lattice")
    valid = {}
    _, faults = stats(base)
    for k, row in results.items():
        require(len(row) == 8, "eight charged starts")
        if not k or not GAPS.isdisjoint(row):
            continue
        n, f = stats(row)
        retained = all(a != WIN or b == WIN for a, b in zip(base, row, strict=True))
        if f < faults and retained:
            valid[k] = (n, -f, -k.bit_count(), -k)
    winner = max(valid, key=valid.get, default=0)
    return {
        "selected": dict(
            zip(
                RULES,
                [v if v in valid else 0 for v in (full, full & site, full & ~site, winner)],
                strict=True,
            )
        ),
        "passing": sorted(valid),
        "smaller_as_good": sorted(
            k
            for k in valid
            if k != full
            and valid[k][0] >= stats(results[full])[0]
            and -valid[k][1] <= stats(results[full])[1]
        ),
    }


def phase(bit):
    return " ".join(name for name, v in BITS.items() if bit & v)


def check_screen(root, directory, screen):
    parents = read(root.parent / "pairs.json")["data"]["pairs"]
    originals = read(root.parent / "deployment.json")["data"]["decisions"]
    base = defaultdict(list)
    meta = {}
    for row in records(root.parent / "results" / "diagnostics.csv"):
        if row["pair"]:
            base[int(row["slot"]), row["arm"]].append(row["outcome"])
    for row in records(root.parent / "results" / "proposals.csv"):
        if row["pair"]:
            meta[int(row["slot"]), row["arm"]] = row
    actual = {}
    for i, job in enumerate(screen["jobs"]):
        key = job["slot"], job["name"][:-2], int(job["name"][-2:])
        require(key not in actual, "unique combination")
        actual[key] = (i + 1, job["policy"])
    counts, matches = Counter(), []
    for number, row in enumerate(records(directory / "screen.csv"), 1):
        k = slot, arm, mask = int(row["slot"]), row["arm"], int(row["mask"])
        position, policy = actual.pop(k)
        require(
            int(row["order"]) == position == number
            and row["policy"] == (policy or "")
            and row["functions"] == phase(mask),
            "scheduled combination",
        )
        values = row["outcomes"].split()
        require(
            len(values) == 8
            and (bool(policy) or set(values) == {"unavailable"})
            and set(values) <= (OBSERVED | GAPS)
            and values.count("policy_error") == len(row["exceptions"].split()),
            "screen panel",
        )
        require(stats(values) == (int(row["wins"]), int(row["faults"])), "screen counts")
        counts[arm] += 1
        matches.append((k, values))
    require(
        not actual and counts == {"masked": 494, "usual": 430, "context": 506}, "all combinations"
    )
    require(screen["positions"] == 8 * len(matches), "screen positions")
    pooled = Counter(o for _, v in matches for o in v)
    require(
        screen["executions"].get("episodes", 0) == sum(pooled[k] for k in OBSERVED)
        and screen["executions"].get("native", 0) == pooled[WIN],
        "screen execution cost",
    )
    panels = dict(matches)
    published = {
        int(r["slot"]): BITS[r["phase"]] for r in records(root.parent / "locations" / "parents.csv")
    }
    jobs = {(j["slot"], j["name"][:-2], int(j["name"][-2:])): j["policy"] for j in screen["jobs"]}
    rows = []
    for i, (pair, original, group) in enumerate(
        zip(parents, originals, screen["decisions"], strict=True), 1
    ):
        slot = pair["slot"]
        site = group["site"]
        require(
            slot == original["slot"] == group["slot"]
            and site == published[slot]
            and group["parent"] == pair["policy"] == original["parent"],
            "matched slot",
        )
        for arm in ARMS:
            proposal = group["arms"][arm]
            full = sum(BITS[k] for k in meta[slot, arm]["changed"].split())
            require(proposal["full"] == full, "changed functions")
            original_arm = original["arms"][arm]
            vectors = {0: base[slot, "parent"]}
            policies = {}
            if full:
                vectors[full] = base[slot, arm]
                policies[str(full)] = original_arm["policy"]
                for k in range(1, full):
                    if k | full == full:
                        vectors[k] = panels.pop((slot, arm, k))
                        policies[str(k)] = jobs[slot, arm, k]
            require(policies == proposal["policies"], "program per mask")
            selected = choose(vectors, site)
            require(
                all(proposal[k] == v for k, v in selected.items())
                and bool(selected["selected"]["full"]) == (original_arm["gate"] == "adopt"),
                "choices",
            )
            fields = {
                "pair": i,
                "slot": slot,
                "arm": arm,
                "site": phase(site),
                "changed_mask": full,
                "changed_site": int(bool(full & site)),
                "proper_subsets": max(0, len(vectors) - 2),
                "incomplete": sum(not GAPS.isdisjoint(v) for v in vectors.values()),
                "parent_faults": stats(vectors[0])[1],
                "passing": len(selected["passing"]),
                "can_omit_site": int(any(not (k & site) for k in selected["passing"])),
                "smaller_as_good": int(bool(selected["smaller_as_good"])),
            }
            for rule, k in selected["selected"].items():
                n, f = stats(vectors[k])
                fields.update({rule + "_mask": k, rule + "_wins": n, rule + "_faults": f})
            rows.append(fields)
    require(not panels and len(rows) == 144, "screen coverage")
    return rows


def screening(rows):
    full = [r for r in rows if r["full_mask"]]
    part = [r for r in rows if r["subset_mask"]]
    smaller = [r for r in full if r["subset_mask"] != r["full_mask"]]
    return {
        "pairs": len(rows),
        "valid": sum(bool(r["changed_mask"]) for r in rows),
        "incomplete_panels": sum(r["incomplete"] for r in rows),
        "proper_subsets": sum(r["proper_subsets"] for r in rows),
        "adoptions": {k: sum(bool(r[k + "_mask"]) for r in rows) for k in RULES},
        "diagnostic_insertions": {k: sum(r[k + "_wins"] for r in rows) for k in RULES},
        "diagnostic_faults": {k: sum(r[k + "_faults"] for r in rows) for k in RULES},
        "passing_with_site_untouched": sum(r["can_omit_site"] for r in rows),
        "full_adoptions": {
            "site_unchanged": sum(not r["changed_site"] for r in full),
            "can_omit_site": sum(r["can_omit_site"] for r in full),
            "smaller_as_good": sum(r["smaller_as_good"] for r in full),
            "chose_smaller": len(smaller),
            "gate": dict(
                Counter(
                    ("both" if r["other_mask"] else "site_only")
                    if r["site_mask"]
                    else ("other_only" if r["other_mask"] else "neither")
                    for r in full
                )
            ),
        },
        "new_adoptions": sum(not r["full_mask"] for r in part),
        "selected_phase_counts": dict(Counter(str(r["subset_mask"].bit_count()) for r in part)),
        "selected_phase_names": dict(Counter(phase(r["subset_mask"]) for r in part)),
    }


def fresh(rows, screen, test, lock):
    """Expand policy sharing into the exact assigned trial vectors."""
    rng = random.Random(lock["order"])
    panels = defaultdict(list)
    scenes = test["scenes"]
    require(scenes == lock["new_layouts"] and len(set(scenes)) == 64, "new scenes")
    require(len(set(test["layouts"])) == 64, "layout identity")
    jobs = iter(test["jobs"])
    per_pair = []
    for group, chosen in zip(screen["decisions"], test["assignments"], strict=True):
        slot = group["slot"]
        plan = {"parent": group["parent"]}
        for arm in ARMS:
            proposal = group["arms"][arm]
            for rule in RULES:
                k = proposal["selected"][rule]
                plan[f"{arm}_{rule}"] = proposal["policies"][str(k)] if k else group["parent"]
        order = list(dict.fromkeys(plan.values()))
        rng.shuffle(order)
        require(chosen == {"slot": slot, "entries": plan, "order": order}, "arm assignments")
        names = {}
        for i, policy in enumerate(order):
            name = f"policy{i:02d}"
            job = next(jobs)
            require(
                job == {"slot": slot, "policy": policy, "name": name, "reason": ""},
                "execution order",
            )
            names[policy] = name
        per_pair.append((slot, {label: names[policy] for label, policy in plan.items()}))
    require(next(jobs, None) is None, "execution coverage")
    resets, costs = {}, Counter()
    for r in rows:
        k = int(r["slot"]), r["name"]
        index = len(panels[k])
        require(
            index < 64 and int(r["index"]) == index + 1 and int(r["scene"]) == scenes[index],
            "panel order",
        )
        value = r["outcome"]
        require(
            value in FAULTS | {"success", "truncated", "step_limit", "terminated", "interrupted"},
            "measured outcome",
        )
        known = value not in GAPS
        if known:
            require(
                r["layout"] == test["layouts"][index]
                and len(r["reset"]) == len(r["motion"]) == 64
                and resets.setdefault(index, r["reset"]) == r["reset"],
                "reset and motion",
            )
            n = int(r["steps"])
            require(0 <= n <= 100 and 0 <= int(r["arm_steps"]) <= n, "command count")
            costs.update(episodes=1, actions=n, native=int(value == WIN))
        else:
            require(not r["motion"] and not r["steps"], "missing trial")
            costs["lost_attempts"] += 1
        obs = {
            "policy": r["policy"],
            "outcome": value,
            "motion": r["motion"],
            WIN: value == WIN,
            "fault": value in FAULTS,
            "observed": known,
        }
        for event in ("grasped", "lifted"):
            if r[event]:
                require(known and 0 <= int(r[event]) <= n, "milestone step")
            obs[event] = bool(r[event])
        panels[k].append(obs)
    require(
        len(rows) == 64 * len(test["jobs"]) and len(panels) == len(test["jobs"]), "record count"
    )
    for j in test["jobs"]:
        series = panels[j["slot"], j["name"]]
        require(
            len(series) == 64 and all(t["policy"] == j["policy"] for t in series), "source coverage"
        )
    require(all(v == test["executions"].get(k, 0) for k, v in costs.items()), "execution costs")
    output = {k: [panels[slot, names[k]] for slot, names in per_pair] for k in LABELS}
    require(
        len(per_pair) == 48 and test["positions"] == lock["comparison_positions"] == 39936,
        "assignment budget",
    )
    return output


def compare(before, after):
    """Within-parent gains, losses and ties on the identical starts."""
    result = {
        "different_source": int(before[0]["policy"] != after[0]["policy"]),
        "incomplete": 0,
        "same_outcome": 0,
        "same_motion": 0,
        "fault_to_win": 0,
        "fault_to_miss": 0,
        "fault_to_fault": 0,
    }
    for key in METRICS:
        result.update({key: 0, key + "_gained": 0, key + "_lost": 0})
    for a, b in zip(before, after, strict=True):
        for key in METRICS:
            result[key] += int(b[key])
        if not (a["observed"] and b["observed"]):
            result["incomplete"] += 1
            continue
        result["same_outcome"] += int(a["outcome"] == b["outcome"])
        result["same_motion"] += int(a["motion"] == b["motion"])
        if a["fault"]:
            result["fault_to_" + ("win" if b[WIN] else "fault" if b["fault"] else "miss")] += 1
        for key in METRICS:
            result[key + "_gained"] += int(b[key] and not a[key])
            result[key + "_lost"] += int(a[key] and not b[key])
    return result


def total(rows):
    if not rows:
        return {"programs": 0, "positions": 0}
    out = {k: sum(r[k] for r in rows) for k in rows[0]}
    out.update(programs=len(rows), positions=64 * len(rows))
    for k in METRICS:
        diffs = [r[k + "_gained"] - r[k + "_lost"] for r in rows]
        out[k + "_increased"] = sum(x > 0 for x in diffs)
        out[k + "_unchanged"] = diffs.count(0)
        out[k + "_decreased"] = sum(x < 0 for x in diffs)
        out[k + "_positive"] = sum(r[k] > 0 for r in rows)
    return out


def describe(fresh_rows, slots):
    table, results = [], {}
    for label in LABELS:
        ref = label.split("_")[0] + "_full"
        groups = {}
        for control in dict.fromkeys(["parent", ref] if label != "parent" else ["parent"]):
            paired = [
                compare(a, b) for a, b in zip(fresh_rows[control], fresh_rows[label], strict=True)
            ]
            groups[control] = {
                "all": total(paired),
                "different_only": total([r for r in paired if r["different_source"]]),
            }
            for i, (slot, pair) in enumerate(zip(slots, paired, strict=True), 1):
                table.append(
                    {"pair": i, "slot": slot, "deployment": label, "reference": control, **pair}
                )
        results[label] = groups
    return table, results


def bootstrap(panels, lock, *, by_counts=True):
    """Calculate paired parent and crossed percentile intervals. No additional tests."""
    import numpy as np

    n, m = len(panels["parent"]), len(panels["parent"][0])
    rng = np.random.default_rng(lock["bootstrap_seed"])
    draws = lock["bootstrap_draws"]
    i = rng.integers(n, size=(draws, n))
    j = rng.integers(m, size=(draws, m))
    if by_counts:
        parents = np.asarray([np.bincount(r, minlength=n) for r in i])
        scenes = np.asarray([np.bincount(r, minlength=m) for r in j])

    def interval(x):
        limits = np.quantile(x, [0.025, 0.975], method="linear")
        return [float(v) for v in limits] if limits[0] < limits[1] else None

    results = {}
    for arm in ARMS:
        results[arm] = {}
        for key in METRICS:
            vectors = []
            for rule in ("subset", "full"):
                vectors.append(
                    np.asarray([[int(x[key]) for x in row] for row in panels[arm + "_" + rule]])
                )
            delta = vectors[0] - vectors[1]
            if by_counts:
                weighted = parents @ delta
                parent = weighted.sum(axis=1)
                crossed = (weighted * scenes).sum(axis=1)
            else:
                parent = delta.sum(axis=1)[i].sum(axis=1)
                crossed = np.concatenate(
                    [
                        delta[i[k : k + 100, :, None], j[k : k + 100, None, :]].sum(axis=(1, 2))
                        for k in range(0, draws, 100)
                    ]
                )
            denom = n * m
            results[arm][key] = {
                "subset_minus_full_pp": 100 * int(delta.sum()) / denom,
                "parent_95_pp": interval(100 * parent / denom),
                "crossed_95_pp": interval(100 * crossed / denom),
            }
    return results


def derive(directory, root=HERE):
    lock = read(root / "registration.json")
    require(
        lock["id"] == "peg-phase-subsets-v1"
        and lock["new_calls"] == 0
        and lock["order"] == 2026121809
        and lock["bootstrap_seed"] == 2026121810
        and lock["bootstrap_draws"] == 10000,
        "registered design",
    )
    stages = []
    for stage, file in zip(("screen", "test"), ("choices.json", "assessment.json"), strict=True):
        record = read(root / file)
        require(
            record["study"] == lock["id"]
            and record["stage"] == stage
            and digest(record["data"]) == record["seal"]["summary"]
            and record["seal"]["pending"] is None,
            "stage seal",
        )
        stages.append(record["data"])
    screen, test = stages
    original = {
        stage: read(root.parent / (key + ".json"))
        for stage, key in zip(
            ("survey", "parents", "repairs", "test"),
            ("panels", "pairs", "deployment", "assessment"),
            strict=True,
        )
    }
    require(
        {k: digest(v) for k, v in original.items()} == lock["original_receipts"], "original seals"
    )
    base = read(root.parent / "registration.json")
    require(digest(base) == lock["parent_experiment"], "original registration")
    occupied = {r["layout"] for r in original["survey"]["data"]["measurements"]}
    occupied.update(original["test"]["data"]["layouts"])
    require(
        occupied.isdisjoint(test["layouts"])
        and set(base["plan"]["survey"] + base["plan"]["test"]).isdisjoint(test["scenes"]),
        "independent layouts",
    )
    choices = check_screen(root, directory, screen)
    panels = fresh(records(directory / "episodes.csv.xz"), screen, test, lock)
    pairs, results = describe(panels, [r["slot"] for r in screen["decisions"]])
    summary = {
        "registration": digest(lock),
        "screen": {a: screening([r for r in choices if r["arm"] == a]) for a in ARMS},
        "fresh": results,
        "cost": {
            s: {k: data[k] for k in ("positions", "executions", "timing", "dispatch")}
            for s, data in zip(("screen", "test"), stages, strict=True)
        },
    }
    return choices, pairs, summary, panels, lock


def verify(directory=HERE / "results", *, intervals=False):
    choices, pairs, summary, panels, lock = derive(directory)
    for name, rows in (("choices", choices), ("pairs", pairs)):
        require(
            [{k: str(v) for k, v in row.items()} for row in rows]
            == records(directory / (name + ".csv")),
            "recomputed " + name,
        )
    require(summary == json.loads((directory / "summary.json").read_bytes()), "summary")
    if intervals:
        require(
            bootstrap(panels, lock) == json.loads((directory / "intervals.json").read_bytes()),
            "paired bootstrap intervals",
        )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intervals", action="store_true")
    args = parser.parse_args()
    summary = verify(intervals=args.intervals)
    print("Verified 1,430 phase combinations and 39,936 assigned positions.")
    for label, comparisons in summary["fresh"].items():
        values = comparisons["parent"]["all"]
        print(
            label,
            values["success"],
            "insertions,",
            values["fault"],
            "faults /",
            values["positions"],
        )
