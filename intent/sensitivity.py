"""Recheck the CPU probe pairs and the fixed-pool selection from published tables only."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

if __package__:
    from . import check
else:
    # Also works with python3 -I -S, including in an unpacked review.
    from runpy import run_path
    from types import SimpleNamespace

    check = SimpleNamespace(**run_path(str(Path(__file__).with_name("check.py"))))


HERE = check.HERE
ORDER = (("a1", 14), ("b1", 16), ("b2", 16), ("a2", 14))
require = check.require


def ranks(rows, outcome):
    """Reuse the published objective, holding every proposed program fixed."""
    panels = defaultdict(list)
    for row in rows:
        stage = row["stage"]
        if stage == "test":
            continue
        require(stage in (*check.TRAIN, "validation"), "development panel")
        panel = "train" if stage in check.TRAIN else stage
        key = (int(row["repeat"]), row["task"], row["version"])
        panels[key, panel].append({"result": row[outcome]})
    answer = defaultdict(dict)
    for i, task, name in sorted({key for key, _ in panels}):
        key = (i, task, name)
        proposal, version = name.split(".")
        answer[i, task][name] = (
            *check.score(panels[key, "validation"], 16),
            *check.score(panels[key, "train"], 6),
            int(proposal.split("-")[-1]),
            -int(version),
        )
    return answer


def choices(rows, decisions):
    old, new = (ranks(rows, field) for field in ("outcome", "repeat_outcome"))
    for d in decisions:
        key, arm = (d["repeat"], d["task"]), d["arm"]
        history = check.history(d["task"], arm)
        pool = [v for v in old[key] if v.partition(".")[0] in history]
        require(len(pool) == d["eligible"], "fixed pool")
        orig = max(pool, key=old[key].get)
        other = max(pool, key=new[key].get)
        require(orig == d["version"], "original choice")
        entry = {
            "repeat": d["repeat"],
            "task": d["task"],
            "arm": arm,
            "eligible": len(pool),
            "original": orig,
            "repeat_choice": other,
            "changed": orig != other,
        }
        for title, version in (("chosen", orig), ("alternative", other)):
            for label, scores in (("first", old), ("again", new)):
                wins, faults, train_wins, train_faults, *_ = scores[key][version]
                prefix = f"{title}_{label}_"
                entry[prefix + "validation_success"] = wins
                entry[prefix + "validation_faults"] = -faults
                entry[prefix + "training_success"] = train_wins
                entry[prefix + "training_faults"] = -train_faults
        yield entry


def matched_prefixes(rows):
    changed = [r for r in rows if r["match"] == "False"]
    total, earlier = 0, 0
    for r in rows:
        a, b = int(r["steps"]), int(r["repeat_steps"])
        common = min(a, b)
        total += common
        earlier += b < a
        if r["match"] == "False":
            require(
                a != b
                and int(r["first_action_difference"]) == common
                and int(r["first_state_difference"]) == common + 1,
                "same actions and states throughout the shorter recording",
            )
    return {
        "common_actions": total,
        "earlier": earlier,
        "later": len(changed) - earlier,
        "changed_lengths": dict(Counter(r["task"] for r in changed)),
        "changed_outcomes": sum(r["outcome"] != r["repeat_outcome"] for r in changed),
        "changed_milestones": sum("milestones" in r["differences"].split() for r in changed),
    }


def passes(home, allocation):
    sample = check.read(home / "receipts/runtime.json")
    test = check.digest(check.read(home / "receipts/test.json"))
    require(
        allocation["sample"] == check.digest(sample)
        and allocation["policy"] == check.digest(check.read(home / "replay/policy.json"))
        and allocation["code"] == hashlib.sha256((home / "affinity.py").read_bytes()).hexdigest()
        and allocation["plan"] == hashlib.sha256((home / "AFFINITY_RU.md").read_bytes()).hexdigest()
        and [(item["pass"], item["logical_cpu"]) for item in allocation["order"]] == list(ORDER)
        and set(allocation["passes"]) == set(dict(ORDER)),
        "CPU order, protocol and inputs",
    )
    for name, cpu in ORDER:
        report = check.read(home / "affinity" / (name + ".json"))
        timing = report["timing"]
        require(
            check.digest(report) == allocation["passes"][name]
            and report["training"] == allocation["sample"]
            and report["test"] == test
            and not timing["running"]
            and timing["active_s"] > 0
            and type(timing["partial"]) is bool,
            "complete CPU pass",
        )
        stats = check.cpu_stats(sample["jobs"], report["cases"], sample["cpu_limit"])
        require(stats == report["summary"], "repeat CPU counters")
        yield name, {"cpu": cpu, **timing, **stats}, report["cases"]


def paired(a, b, pair):
    for x, y in zip(a, b, strict=True):
        require(x["record"] == y["record"], "identical CPU input")
        n = min(x["matched"], y["matched"])
        row = {
            "pair": pair,
            **{k: x[k] for k in ("repeat", "version", "index", "group", "record", "steps")},
            "common_actions": n,
            "full_prefix": n == x["steps"],
        }
        for tag, r in (("a", x), ("b", y)):
            row[tag + "_status"] = r["status"]
            row[tag + "_matched"] = r["matched"]
            # Reading 0 is startup. Exclude an extra reply from time comparisons.
            row[tag + "_cpu_s"] = r["ticks"][n] / r["ticks_per_s"]
            row[tag + "_last_s"] = r["ticks"][-1] / r["ticks_per_s"]
        row["b_minus_a_s"] = round(row["b_cpu_s"] - row["a_cpu_s"], 6)
        yield row


def contrast(rows):
    transitions = Counter(f"{r['a_status']} / {r['b_status']}" for r in rows)
    stats = {"statuses": dict(transitions)}
    for full, label in ((True, "full"), (False, "partial")):
        deltas = [r["b_minus_a_s"] for r in rows if r["full_prefix"] == full]
        stats[label] = {
            "n": len(deltas),
            "b_slower": sum(t > 0 for t in deltas),
            "a_slower": sum(t < 0 for t in deltas),
            "median_delta_s": round(median(deltas), 6) if deltas else None,
        }
    return stats


def encoded(rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def verify(home=HERE, *, write=False):
    check.verify(home)
    check.replays(home)
    check.timing(home)
    folder = home / "affinity"
    allocation = check.read(folder / "allocation.json")
    memo, trials = {}, {}
    for name, stats, rows in passes(home, allocation):
        memo[name], trials[name] = stats, rows
    cases = [row for i in (1, 2) for row in paired(trials[f"a{i}"], trials[f"b{i}"], i)]
    policy = check.table(home / "replay/policy.csv")
    decisions = check.read(home / "receipts/choices.json")["choices"]
    selected = list(choices(policy, decisions))
    files = {"cases.csv": encoded(cases), "choices.csv": encoded(selected)}
    result = {
        "allocation": check.digest(allocation),
        "passes": memo,
        "pairs": {
            f"{i}/{kind}": contrast([r for r in cases if r["pair"] == i and r["group"] == kind])
            for i in (1, 2)
            for kind in ("lost", "completed")
        },
        "replay": matched_prefixes(policy),
        "choices": len(selected),
        "changed": sum(row["changed"] for row in selected),
        "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
    }
    data = {**result, "checksum": check.digest(result)}
    files["summary.json"] = (json.dumps(data, indent=2, allow_nan=False) + "\n").encode()
    for name, body in files.items():
        path = folder / name
        if write and not path.exists():
            with path.open("xb") as stream:
                stream.write(body)
        require(body == path.read_bytes(), name)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create missing diagnostic tables")
    print(json.dumps(verify(write=parser.parse_args().write), indent=2))
