"""Independent, standard-library review of the exported experiment. Never run model code."""

import argparse
import csv
import hashlib
import json
import lzma
import math
import random
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("masked", "usual", "context")
OPTIONS = ("parent", *ARMS)
ERRORS = {"policy_error", "invalid_action", "policy_timeout"}
MISSING = {"interrupted", "unavailable"}
OUTCOMES = ERRORS | MISSING | {"success", "truncated", "step_limit", "terminated"}
EXCEPTIONS = {
    "Exception",
    "NameError",
    "UnboundLocalError",
    "AttributeError",
    "KeyError",
    "IndexError",
    "TypeError",
    "ValueError",
    "ZeroDivisionError",
    "OverflowError",
    "RuntimeError",
    "AssertionError",
    "LinAlgError",
}
HEADER = "6c0ce8dab3c764441f52c7005f88950e33f732b2988fa08da4be191e068ce7c5"


def require(condition, label):
    if not condition:
        raise ValueError(f"Check failed for {label}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(values):
    return sha(json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def read(path):
    item = json.loads(path.read_bytes())
    require(item.pop("checksum", None) == digest(item), path.name)
    return item


def same(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return a == b
    if a is None or b is None:
        return a is b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b, strict=True))
    return math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-12)


def swaps(net):
    """Count subsets of absolute nonzero effects that lead to either extreme."""
    sizes = [abs(x) for x in net if x]
    counts = [1]
    for k in sizes:
        counts.extend([0] * k)
        for i in range(len(counts) - 1, k - 1, -1):
            counts[i] += counts[i - k]
    total = 2 ** len(sizes)
    require(sum(counts) == total, "subset count")
    observed = abs(sum(net))
    extreme = sum(c for i, c in enumerate(counts) if abs(sum(sizes) - 2 * i) >= observed)
    return {"two_sided_p": extreme / total, "extreme": extreme, "assignments_excluding_ties": total}


def intervals(difference, seed, draws):
    """Optional independent frequency-weighted implementation of the paired resamples."""
    import numpy as np
    from scipy.stats import t

    array = np.asarray(difference, dtype=np.int64)
    n, m = array.shape
    rng = np.random.default_rng(seed)

    def weights(size):
        ids = rng.integers(size, size=(draws, size))
        offsets = size * np.arange(draws)[:, None]
        return np.bincount((ids + offsets).ravel(), minlength=draws * size).reshape(draws, size)

    rows, cols = weights(n), weights(m)
    student = parents = crossed = None

    def bounds(values):
        return np.percentile(values, [2.5, 97.5], method="linear").tolist()

    means = 100 * array.mean(axis=1)
    if n > 1 and np.ptp(means):
        student = list(
            t.interval(0.95, n - 1, loc=means.mean(), scale=means.std(ddof=1) / math.sqrt(n))
        )
        parents = bounds(rows @ means / n)
    if n > 1 and m > 1:
        rates = 100 * ((rows @ array) * cols).sum(axis=1) / (n * m)
        if np.ptp(rates):
            crossed = bounds(rates)
    return {
        "student_95_pp": student,
        "parent_bootstrap_pp": parents,
        "crossed_bootstrap_pp": crossed,
    }


def contrast(left, right, fault, *, resample=None):
    n, m = len(left), len(left[0])

    def flag(o):
        return o in ERRORS if fault else o == "success"

    diff = [
        [flag(x) - flag(y) for x, y in zip(a, b, strict=True)]
        for a, b in zip(left, right, strict=True)
    ]
    net = list(map(sum, diff))
    total = sum(net)

    def omitted(groups, other):
        if len(groups) < 2:
            return None
        values = [100 * (total - x) / ((len(groups) - 1) * other) for x in groups]
        return [min(values), max(values)]

    def gaps(values):
        return sum(row.count("interrupted") for row in values)

    result = {
        "net_by_parent": net,
        "better": sum(x > 0 for x in net),
        "tied": net.count(0),
        "worse": sum(x < 0 for x in net),
        "effect_pp": 100 * total / (n * m),
        "interruption_bounds_pp": [
            100 * (total - gaps(right)) / (n * m),
            100 * (total + gaps(left)) / (n * m),
        ],
        "omit_parent_pp": omitted(net, m),
        "omit_layout_pp": omitted(list(map(sum, zip(*diff, strict=True))), n),
        **swaps(net),
    }
    if resample:
        result.update(intervals(diff, *resample))
    return result


def decide(before, after):
    if any(v in MISSING for v in after):
        return "unavailable"
    if any(a == "success" and b != "success" for a, b in zip(before, after, strict=True)):
        return "lost_success"

    def faults(row):
        return sum(x in ERRORS for x in row)

    return "adopt" if faults(after) < faults(before) else "no_reduction"


def compare(rows, parent):
    tally = Counter()
    for before, after in zip(parent, rows, strict=True):
        tally["parents_with_win"] += "success" in after
        tally["parents_with_fault"] += bool(set(after) & ERRORS)
        tally["parents_observed_fault_free"] += not set(after) & (ERRORS | MISSING)
        delta = after.count("success") - before.count("success")
        tally["parents_with_net_win_gain"] += delta > 0
        tally["parents_with_net_win_loss"] += delta < 0
        for a, b in zip(before, after, strict=True):
            tally["attempts"] += 1
            tally["wins"] += b == "success"
            tally["faults"] += b in ERRORS
            tally["exceptions"] += b == "policy_error"
            tally["no_observation"] += b in MISSING
            tally["wins_kept"] += a == b == "success"
            tally["wins_lost"] += a == "success" and b != "success"
            tally["wins_gained"] += a != "success" and b == "success"
            tally["new_fault"] += a not in ERRORS | MISSING and b in ERRORS
            tally["parent_fault_to_success"] += a in ERRORS and b == "success"
            tally["parent_fault_to_clean_failure"] += a in ERRORS and b not in ERRORS | MISSING | {
                "success"
            }
            tally["fault_persisted"] += a in ERRORS and b in ERRORS
            tally["parent_fault_unobserved"] += a in ERRORS and b in MISSING
    for field in ("wins", "faults"):
        tally[field + "_percent"] = 100 * tally[field] / tally["attempts"]
    return dict(tally)


def excerpt(lines, trial):
    name = trial["exception"]
    line = int(trial["line"] or "0")
    if trial["outcome"] == "policy_error" and name in EXCEPTIONS and 1 <= line <= len(lines):
        return {"exception": name, "line": line, "expression": lines[line - 1].strip()[:180]}
    return None


def prompts(bodies, parent, challenges, sensors):
    """Check that the only arm differences are the intended fault removal and appendix."""
    text = {}
    settings = set()
    for arm, body in bodies.items():
        first, user = body["messages"]
        require(first["role"] == "system" and user["role"] == "user", "roles")
        settings.add(digest({**body, "messages": [first]}))
        text[arm] = user["content"]
    require(len(settings) == 1, "fixed prompt settings")
    source = parent["definitions"]
    require(source.strip() in text["usual"], "original program")
    trials = parent["feedback"]
    require(len(trials) == 8, "challenge length")
    failed = all(t["outcome"] in ERRORS for t in trials)

    def block(mask):
        obj = {
            "status": "failed" if failed else "evaluated",
            "diagnostic": "All trials failed inside the policy" if failed else "",
            "successes": sum(t["outcome"] == "success" for t in trials),
            "trials": [{k: v for k, v in t.items() if not (mask and k == "fault")} for t in trials],
        }
        return json.dumps(obj, separators=(",", ":"))

    normal = block(False)
    require(
        text["usual"].count(normal) == 1
        and text["masked"] == text["usual"].replace(normal, block(True)),
        "masked fault removal",
    )
    require(text["context"].startswith(text["usual"] + "\n\n"), "identical ordinary context")
    header, body = text["context"][len(text["usual"]) + 2 :].split("\n")
    lines = source.splitlines()
    expected = [
        {"initial": sensors[int(t["scene"])], "fault": excerpt(lines, t)} for t in challenges
    ]
    require(sha(header.encode()) == HEADER and json.loads(body) == expected, "context supplement")


def check_series(table, expected, policies, sources, *, test=False):
    index = {}
    for row in table:
        key = (int(row["slot"]), row["arm"])
        group = index.setdefault(key, [])
        o = row["outcome"]
        require(
            o in OUTCOMES
            and row["policy"] == policies[key]["policy"]
            and int(row["index"]) == 1 + len(group)
            and int(row["fault"]) == (o in ERRORS)
            and (row["steps"] == "") == (o in MISSING),
            "episode identity",
        )
        group.append(row)
    require(index.keys() == expected.keys(), "all programs")
    for key, group in index.items():
        require([int(r["scene"]) for r in group] == expected[key], "common layout order")
        values = [r["outcome"] for r in group]
        if not policies[key]["policy"]:
            require(set(values) == {"unavailable"}, "absent source")
        elif test:
            require("unavailable" not in values, "assessment coverage")
        else:
            feedback = sources[key]["feedback"]
            require(
                [v["outcome"] for v in feedback] == [v for v in values if v not in MISSING],
                "public outcomes",
            )
            for r, t in zip(group, feedback, strict=False):
                fault = t.get("fault", {})
                # Invalid actions can have no worker exception. The public summary
                # explicitly sends null and the CSV represents that as an empty cell.
                if t["outcome"] == "invalid_action" and fault == {"exception": None}:
                    fault = {}
                require(
                    (r["exception"], r["line"])
                    == (fault.get("exception", ""), str(fault.get("line", ""))),
                    "published exception",
                )
    return index


def allocation(plan, survey, pairs, selected):
    seeds = plan["seeds"]
    n, limit = plan["drafts"], plan["max_parents"]
    order = list(range(1, n + 1))
    random.Random(seeds["priority"]).shuffle(order)
    require(order == plan["priority"], "priority order")
    rng = random.Random(seeds["ideas"])
    ideas = [
        v for _ in range(n // 3) for v in rng.sample(("balanced", "white_end", "independent"), 3)
    ]
    require(ideas == plan["instructions"], "parent instructions")
    prompt_rng = random.Random(seeds["prompts"])
    test_rng = random.Random(seeds["test"])
    by_order = [slot for slot in order if slot in selected]
    require(
        pairs["eligible"] == by_order and [b["slot"] for b in pairs["pairs"]] == by_order[:limit],
        "random sample",
    )
    for b in pairs["pairs"]:
        require(
            b["order"] == prompt_rng.sample(ARMS, 3)
            and b["test_order"] == test_rng.sample(OPTIONS, 4),
            "random arm order",
        )
        require(
            b["idea"] == ideas[b["slot"] - 1]
            and b["panel"] == survey["assignments"][b["slot"] - 1],
            "block identity",
        )
    k = len(pairs["pairs"])
    if not plan["demo"]:
        require(
            n == 600
            and limit == 72
            and plan["position_cap"] == 19776
            and plan["call_cap"] == 816
            and len(plan["survey"]) == len(plan["test"]) == 128,
            "fixed limits",
        )
    require(
        len(set(plan["survey"] + plan["test"])) == len(plan["survey"]) + len(plan["test"]),
        "separate seeds",
    )
    resets, diagnostic = len(plan["survey"]), 8 * (n + 3 * k)
    m = min(len(plan["test"]), (plan["position_cap"] - resets - diagnostic) // (4 * k)) if k else 0
    require(
        pairs["budget"]
        == {
            "selected": k,
            "held_out": m,
            "calls": 0 if plan["demo"] else n + 3 * k,
            "reset_only": resets,
            "diagnostic": diagnostic,
            "assessment": 4 * k * m,
            "positions": resets + diagnostic + 4 * k * m,
        },
        "fixed budget",
    )
    return plan["test"][:m]


def files(out):
    manifest = json.loads((out / "manifest.json").read_bytes())
    for name, value in manifest["files"].items():
        require(name == Path(name).name and sha((out / name).read_bytes()) == value, "file " + name)
    tables = {}
    for name, count in manifest["rows"].items():
        rows = []
        if count:
            path = name + ".csv"
            require(path in manifest["files"], path)
            with (out / path).open(newline="") as f:
                rows = list(csv.DictReader(f))
        require(len(rows) == count, name + " count")
        tables[name] = rows
    return (
        tables,
        json.loads((out / "summary.json").read_bytes()),
        json.loads(lzma.decompress((out / "sources.json.xz").read_bytes())),
        (out / "driver.py.txt").read_text(),
    )


def check_repairs(counts, direct, decisions):
    """Distinguish retained insertions from parents without an insertion to lose."""
    parents = [set(x) for x in direct["parent"] if not MISSING.intersection(x)]
    observed = [x for x in parents if x & ERRORS]
    require(
        (counts["complete_parents"], counts["parent_fault"], counts["parent_fault_and_win"])
        == (len(parents), len(observed), sum("success" in x for x in observed)),
        "parent capabilities",
    )
    for a in ARMS:
        for mode in ("direct", "adopted"):
            totals = Counter()
            for before, after, item in zip(direct["parent"], direct[a], decisions, strict=True):
                if mode == "adopted" and item["arms"][a]["gate"] != "adopt":
                    continue
                totals["programs"] += 1
                if MISSING.intersection(before + after):
                    continue
                totals["complete"] += 1
                errors = {i for i, o in enumerate(before) if o in ERRORS}
                wins = {i for i, o in enumerate(before) if o == "success"}
                success = {i for i, o in enumerate(after) if o == "success"}
                if not errors:
                    continue
                totals["parent_fault"] += 1
                totals["parent_fault_and_win"] += bool(wins)
                totals["any_fault_to_win"] += bool(errors & success)
                if wins <= success and not ERRORS.intersection(after):
                    totals["resolved_kept_positive" if wins else "resolved_no_prior_win"] += 1
                    totals["resolved_with_conversion"] += bool(errors & success)
            for k, v in counts["arms"][a][mode].items():
                if k != "changed_all_phases":
                    require(v == totals[k], "retained ability " + k)


def verify(directory=HERE, *, results=None, demo=False, bootstrap=False):
    out = results or directory / "results"
    tables, summary, raw, driver = files(out)
    if demo:
        plan = read(directory / "manifest.json")["identity"]["plan"]
        require(plan["demo"] and summary["study"] == "recovery-rehearsal", "rehearsal only")
    else:
        registration = read(directory / "registration.json")
        plan = registration["plan"]
        require(
            not plan["demo"]
            and registration["id"] == summary["study"] == "peg-recovery-v1"
            and digest(registration) == summary["registration"],
            "registration",
        )
    data = {}
    for stage, file in zip(
        ("survey", "parents", "repairs", "test"),
        ("panels", "pairs", "deployment", "assessment"),
        strict=True,
    ):
        record = read(directory / (file + ".json"))
        require(
            summary["receipts"][stage] == digest(record)
            and record["study"] == summary["study"]
            and digest(record["data"]) == record["seal"]["summary"],
            "receipt " + stage,
        )
        data[stage] = record["data"]
    survey, selection = data["survey"], data["parents"]
    pairs = selection["pairs"]
    require(summary["budget"] == selection["budget"], "reported budget")
    sensors = {r["seed"]: r["available"] for r in survey["measurements"]}
    keys = [(i, "parent") for i in range(1, plan["drafts"] + 1)] + [
        (b["slot"], arm) for b in pairs for arm in b["order"]
    ]
    require(len(keys) == len(raw) == len(tables["proposals"]), "proposal count")
    policies, sources, expected = {}, {}, {}
    trees = set()
    for i, (key, row) in enumerate(zip(keys, tables["proposals"], strict=True), 1):
        slot, arm = key
        parent = arm == "parent"
        name = f"{slot:04}/{arm}"
        obj = raw[name]
        req = obj["request"]
        body = req["body"]
        gen = obj["generation"] or {}
        policy = row["policy"]
        require(
            i == int(row["order"])
            and key == (int(row["slot"]), row["arm"]) == (req["slot"], req["arm"])
            and name == row["source"]
            and digest(req) == row["request"]
            and digest(body) == row["body"]
            and req["parent"] == (None if parent else policies[slot, "parent"]["policy"]),
            "prompt binding",
        )
        require(
            body["model"] == "deepseek-flash"
            and body["thinking"] == {"type": "disabled"}
            and body["max_tokens"] == 4096
            and body["temperature"] == 0.5
            and int(row["bytes"]) == len(json.dumps(body).encode()),
            "request settings",
        )
        if not demo and parent:
            require(
                registration["initial_request_sha256"][plan["instructions"][slot - 1]]
                == row["body"],
                "founder prompt",
            )
        if not demo and gen and row["origin"] == "live":
            require(
                gen["model"] == body["model"] and 0 <= gen["output_tokens"] <= 4096, "live reply"
            )
        for field in ("input_tokens", "output_tokens"):
            require(row[field] == str(gen.get(field, "")), field)
        require(bool(policy) == (row["status"] in {"accepted", "incomplete"}), "accepted status")
        if policy:
            raw_program = obj["definitions"]
            require(
                gen["finish_reason"] == "stop"
                and raw_program.strip() in "\n".join(gen["source"].splitlines())
                and "candidate:" + sha((raw_program + driver).encode()) == policy,
                "source binding",
            )
            if parent:
                require(row["syntax"] and row["syntax"] not in trees, "distinct parent syntax")
                trees.add(row["syntax"])
        panel = survey["assignments"][slot - 1]
        require(
            int(row["panel"]) == panel + 1 and row["idea"] == plan["instructions"][slot - 1],
            "challenge assignment",
        )
        policies[key], sources[key], expected[key] = row, obj, survey["panels"][panel]
    diag = check_series(tables["diagnostics"], expected, policies, sources)
    eligible = set()
    for key, group in diag.items():
        if key[1] == "parent" and policies[key]["status"] == "accepted":
            lines = sources[key]["definitions"].splitlines()
            if any(excerpt(lines, r) for r in group):
                eligible.add(key[0])
    scenes = allocation(plan, survey, selection, eligible)
    require(data["test"]["scenes"] == scenes, "unfiltered assessment order")
    assess = check_series(
        tables["assessment"],
        {(b["slot"], arm): scenes for b in pairs for arm in OPTIONS},
        policies,
        sources,
        test=True,
    )
    require(
        len(tables["diagnostics"]) == selection["budget"]["diagnostic"]
        and len(tables["assessment"]) == selection["budget"]["assessment"],
        "assigned positions",
    )
    values = {name: {arm: [] for arm in OPTIONS} for name in ("diagnostic", "direct", "deployed")}
    gates = {a: Counter() for a in ARMS}
    for b, decision in zip(pairs, data["repairs"]["decisions"], strict=True):
        slot = b["slot"]
        parent = slot, "parent"
        require(
            slot == decision["slot"]
            and decision["parent"] == b["policy"] == policies[parent]["policy"],
            "matched parent",
        )
        bodies = {a: sources[slot, a]["request"]["body"] for a in ARMS}
        require(b["prompts"] == {a: digest(body) for a, body in bodies.items()}, "frozen prompts")
        prompts(bodies, sources[parent], diag[parent], sensors)
        for arm in OPTIONS:
            key = slot, arm
            known = [r["outcome"] for r in diag[key]]
            observed = [r["outcome"] for r in assess[key]]
            values["diagnostic"][arm].append(known)
            values["direct"][arm].append(observed)
            use = "parent"
            if arm != "parent":
                reason = decide(values["diagnostic"]["parent"][-1], known)
                use = arm if reason == "adopt" else "parent"
                record = decision["arms"][arm]
                require(
                    record["gate"] == policies[key]["gate"] == reason
                    and use == record["deploy"]
                    and record["policy"] == (policies[key]["policy"] or None),
                    "deployment",
                )
                gates[arm][reason] += 1
            values["deployed"][arm].append(values["direct"][use][-1])
    reported = summary["registered"]
    require(len(pairs) == reported["parents"], "sample size")
    if not pairs:
        return {"eligible": 0}
    for arm in ARMS:
        require(dict(gates[arm]) == reported["policies"][arm]["gates"], "adoption counts")
    for name, group in values.items():
        for arm in OPTIONS:
            require(
                compare(group[arm], group["parent"]) == reported[name][arm],
                "counts " + name + " " + arm,
            )
    check_repairs(summary["programs"], values["direct"], data["repairs"]["decisions"])
    deployed = values["deployed"]
    resample = (plan["seeds"]["bootstrap"], 10000) if bootstrap else None
    comparisons = [
        ("primary", "context", "usual", False),
        ("secondary", "usual", "context", True),
        ("ablation", "usual", "masked", False),
        ("ablation_fault_reduction", "masked", "usual", True),
        ("direct_success", "context", "usual", False),
        *((a, a, "parent", False) for a in ARMS),
    ]
    for name, a, b, fault in comparisons:
        group = values["direct"] if name == "direct_success" else deployed
        info = reported["vs_parent"][name] if name in ARMS else reported[name]
        effect = contrast(group[a], group[b], fault, resample=resample)
        require((info["left"], info["right"]) == (a, b), name + " direction")
        for k, v in effect.items():
            require(same(v, info[k]), name + " " + k)
    return {
        "study": summary["study"],
        "eligible": len(eligible),
        "pairs": len(pairs),
        "layouts": len(scenes),
        "positions_per_arm": len(pairs) * len(scenes),
        "adopted": {a: gates[a]["adopt"] for a in ARMS},
        "successes": {a: sum(r.count("success") for r in deployed[a]) for a in OPTIONS},
        "faults": {a: sum(x in ERRORS for r in deployed[a] for x in r) for a in OPTIONS},
        "context_minus_usual_success_pp": reported["primary"]["effect_pp"],
        "two_sided_exact_p": reported["primary"]["two_sided_p"],
        "usual_minus_context_fault_pp": reported["secondary"]["effect_pp"],
        "checked_intervals": bootstrap,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--intervals", action="store_true", help="Also use NumPy and SciPy to check intervals"
    )
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--results", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(
                args.rehearsal or HERE,
                results=args.results,
                demo=bool(args.rehearsal),
                bootstrap=args.intervals,
            ),
            indent=2,
        )
    )
