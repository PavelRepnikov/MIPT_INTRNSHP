"""Reconstruct every transfer and selection from the portable tables, without running code."""

import csv
import hashlib
import json
import lzma
import random
from collections import Counter
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("draft", "masked", "usual", "context")
FUNCTIONS = ("perceive", "grasp", "transport", "place")
ERRORS = {"policy_timeout", "policy_error", "invalid_action"}
GAPS = {"interrupted", "unavailable"}
WIN = "success"
KNOWN = ERRORS | {WIN, "truncated", "step_limit", "terminated"}


def require(condition, label):
    if not condition:
        raise ValueError(f"Transfer check failed for {label}")


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def read(path):
    obj = json.loads(path.read_bytes())
    require(obj.pop("checksum") == digest(obj), path.name)
    return obj


def policy(raw):
    return "candidate:" + hashlib.sha256(raw).hexdigest()


def stats(values):
    return values.count(WIN), sum(v in ERRORS for v in values)


def accept(before, after):
    """Distinguish a reduction that sacrifices a specific win from no reduction."""
    if len(after) != 20 or set(after) - KNOWN:
        return "incomplete"
    if stats(after)[1] >= stats(before)[1]:
        return "no_reduction"
    wins = {i for i, v in enumerate(before) if v == WIN}
    if not wins.issubset({i for i, v in enumerate(after) if v == WIN}):
        return "lost_success"
    return "adopt"


def compare(before, after, changed):
    pairs = [(x, y) for x, y in zip(before, after, strict=True) if x in KNOWN and y in KNOWN]
    wins, faults = stats(before)
    current, errors = stats(after)
    kept = pairs.count((WIN, WIN))
    cleared = sum(x in ERRORS and y not in ERRORS for x, y in pairs)
    converted = sum(x in ERRORS and y == WIN for x, y in pairs)
    gap = len(before) - len(pairs)
    evidence = changed and not gap and wins > 0 and faults > 0 and kept == wins and errors < faults
    return {
        "changed": int(changed),
        "positions": len(before),
        "incomplete_pairs": gap,
        "original_wins": wins,
        "original_faults": faults,
        "wins": current,
        "faults": errors,
        "kept": kept,
        "lost": sum(x == WIN and y != WIN for x, y in pairs),
        "gained": sum(x != WIN and y == WIN for x, y in pairs),
        "cleared": cleared,
        "new_faults": sum(x not in ERRORS and y in ERRORS for x, y in pairs),
        "fault_to_win": converted,
        "fault_to_miss": cleared - converted,
        "preserved_reduction": int(evidence),
        "preserved_resolution": int(evidence and errors == 0),
    }


def episodes(directory, stage, receipt):
    """Check execution order, exact scene matches and the cost of distinct sources."""
    lookup, layouts, resets = {}, {}, {}
    totals = Counter()

    def positions():
        for job in receipt["jobs"]:
            slot, name = job["slot"], job["name"]
            seeds = receipt["panels"][slot - 1] if stage == "screen" else receipt["scenes"]
            require(
                (slot, name) not in lookup and job["policy"] and not job["reason"], "source job"
            )
            values = lookup[slot, name] = []
            for i, seed in enumerate(seeds, 1):
                yield (slot, name, job["policy"], i, seed), values

    with lzma.open(directory / (stage + ".csv.xz"), "rt", newline="") as stream:
        for (expected, values), record in zip(positions(), csv.DictReader(stream), strict=True):
            actual = (
                int(record["slot"]),
                record["name"],
                record["policy"],
                int(record["index"]),
                int(record["scene"]),
            )
            value = record["outcome"]
            require(actual == expected and value in KNOWN | GAPS, "episode address")
            if stage == "screen" and set(values).intersection(GAPS):
                require(value == "unavailable", "unattempted screen tail")
            elif value == "unavailable":
                raise ValueError("Missing first gap marker")
            values.append(value)
            if value in GAPS:
                require(not any(record[k] for k in ("layout", "reset", "steps", "record")), "gap")
                totals["lost_attempts"] += value == "interrupted"
                continue
            seed = actual[-1]
            for cache, field in ((layouts, "layout"), (resets, "reset")):
                token = record[field]
                require(
                    len(token) == 64 and cache.setdefault(seed, token) == token, "matched trial"
                )
            steps = int(record["steps"])
            require(0 <= steps <= 100 and len(record["record"]) == 64, "physical episode")
            totals.update(
                episodes=1, native=int(value == WIN), actions=steps, state_hashes=steps + 1
            )
    require(totals == Counter(receipt["executions"]), "actual work")
    if stage == "test":
        require(
            [layouts[s] for s in receipt["scenes"]] == receipt["layouts"]
            and len(set(layouts.values())) == 512,
            "fresh layouts",
        )
    return lookup


def sources(root, directory, lock):
    """Bind every donor to the main study and each recipient to its historical hash."""
    main = root.parent
    spans = json.loads((directory / "sources.json").read_bytes())
    driver = (main / "results" / "driver.py.txt").read_bytes()
    with lzma.open(main / "results" / "sources.json.xz") as stream:
        proposals = json.load(stream)
    original = read(main / "deployment.json")
    require(digest(original) == lock["original_receipts"]["repairs"], "original repair receipt")

    def load(definitions, identity, locations):
        data = definitions.encode()
        require(
            policy(data + driver) == identity and set(locations) == set(FUNCTIONS), "exact source"
        )
        lines = data.splitlines(keepends=True)
        for name, span in locations.items():
            first, last = span["start"], span["end"]
            require(
                1 <= first <= last <= len(lines)
                and lines[first - 1].split(b"(", 1)[0].split() == [b"def", name.encode()],
                "definition boundaries",
            )
        return lines, locations

    parents = []
    for info, r in zip(lock["recipients"], spans["recipients"], strict=True):
        parents.append(load(r["definitions"], info["policy"], r["phases"]))
    donors = {}
    for pair, row in enumerate(original["data"]["decisions"], 1):
        for arm in ARMS:
            slot = row["slot"]
            label = "parent" if arm == "draft" else arm
            proposal = proposals[f"{slot:04d}/{label}"]
            source = row["parent"] if arm == "draft" else row["arms"][arm]["policy"]
            defs = proposal["definitions"]
            require(bool(source) == bool(defs), "available donor")
            donors[pair, arm] = (
                slot,
                source,
                load(defs, source, spans["donors"][source]) if defs else None,
            )
    require(
        len(donors) == 192 and set(spans["donors"]) == {s for _, s, _ in donors.values() if s},
        "complete library",
    )
    return parents, donors, driver


def assemble(parent, donor, name, driver):
    before, positions = parent
    child, other = donor
    start, end = positions[name], other[name]
    if start["hash"] == end["hash"]:
        return None
    part = child[end["start"] - 1 : end["end"]]
    result = before[: start["start"] - 1] + part + before[start["end"] :]
    return policy(b"".join(result) + driver)


def screening(decision, info, outcomes, priority, parent, donors, driver):
    """Verify all 768 addresses and every exact donor splice in one recipient."""
    slot = decision["slot"]
    before = outcomes[slot, "policy000"]
    require(
        before == info["outcomes"]
        and len(before) == 20
        and set(before) <= KNOWN
        and WIN in before
        and "policy_error" in before
        and decision["policy"] == info["policy"],
        "historical validation reproduction",
    )
    sources = {info["policy"]: "policy000"}
    addresses = [(i, pair, name, a) for i, (pair, name) in enumerate(priority, 1) for a in ARMS]
    table = []
    for (rank, pair, name, arm), r in zip(addresses, decision["rows"], strict=True):
        draft, donor, code = donors[pair, arm]
        require(
            (rank, pair, name, arm, draft, donor)
            == tuple(r[k] for k in ("priority", "pair", "function", "arm", "draft", "donor")),
            "donor priority",
        )
        expected = assemble(parent, code, name, driver) if code else None
        status = "unavailable" if not code else ("unchanged" if not expected else "accepted")
        if expected and r["status"] == "invalid":
            require(bool(r["reason"]), "parser rejection")
            expected, status = None, "invalid"
        address = sources.setdefault(expected, f"policy{len(sources):03d}") if expected else None
        require(
            r["status"] == status and (r["policy"], r["name"]) == (expected, address), "assembly"
        )
        values = outcomes[slot, address] if address else []
        wins, faults = stats(values)
        gate = accept(before, values) if address else status
        table.append(
            {
                "recipient": slot,
                "study": info["study"],
                **r,
                "wins": wins if values else None,
                "faults": faults if values else None,
                "gate": gate,
                "selected": 0,
            }
        )
    choices, entries = [], {"recipient": info["policy"]}
    for arm in ARMS:
        rows = [r for r in table if r["arm"] == arm]
        passed = [r for r in rows if r["gate"] == "adopt"]
        best = min(passed, key=lambda r: (-r["wins"], r["faults"], r["priority"]), default={})
        require(decision["selected"][arm] == best.get("priority"), "locked deployment")
        if best:
            best["selected"] = 1
        counts = Counter(r["gate"] for r in rows)
        entries[arm] = best.get("policy", info["policy"])
        choices.append(
            {
                "recipient": slot,
                "study": info["study"],
                "arm": arm,
                "opportunities": len(rows),
                "valid": sum(r["status"] == "accepted" for r in rows),
                "distinct": len({r["policy"] for r in rows if r["policy"]}),
                **{
                    k: counts[k]
                    for k in (
                        "unavailable",
                        "unchanged",
                        "invalid",
                        "incomplete",
                        "no_reduction",
                        "lost_success",
                        "adopt",
                    )
                },
                "reduced": counts["lost_success"] + counts["adopt"],
                "priority": best.get("priority"),
                "pair": best.get("pair"),
                "draft": best.get("draft"),
                "donor": best.get("donor"),
                "function": best.get("function"),
                "deployed": entries[arm],
                "wins": best.get("wins", stats(before)[0]),
                "faults": best.get("faults", stats(before)[1]),
            }
        )
    return table, choices, entries, sources


def derive(directory, root=HERE):
    lock = read(root / "registration.json")
    require(
        lock["id"] == "peg-repair-transfer-v1"
        and lock["new_calls"] == 0
        and lock["arms"] == list(ARMS)
        and lock["functions"] == list(FUNCTIONS)
        and lock["positions"] == {"screen": 30760, "test": 5120}
        and lock["seeds"] == {"priority": 2026121811, "layouts": 2026121812, "order": 2026121813},
        "prespecified inputs",
    )
    previous = read(root.parent / "registration.json")["plan"]
    used = set(
        previous["survey"]
        + previous["test"]
        + read(root.parent / "subsets" / "registration.json")["new_layouts"]
    )
    receipts = {}
    for stage, file in (("screen", "choices.json"), ("test", "assessment.json")):
        row = read(root / file)
        require(
            row["study"] == lock["id"]
            and row["stage"] == stage
            and row["seal"]["summary"] == digest(row["data"])
            and row["data"]["positions"] == lock["positions"][stage]
            and not row["seal"]["pending"],
            "receipt",
        )
        receipts[stage] = row["data"]
    screen, test = receipts.values()
    require(
        len(lock["recipients"]) == 2
        and [r["study"] for r in lock["recipients"]] == ["main", "allocation"]
        and screen["panels"] == [r["scenes"] for r in lock["recipients"]]
        and test["scenes"] == lock["new_layouts"]
        and len(set(test["scenes"])) == 512
        and set(test["scenes"]).isdisjoint(used.union(*screen["panels"])),
        "scene panels",
    )
    parents, donors, driver = sources(root, directory, lock)
    prior = episodes(directory, "screen", screen)
    fresh = episodes(directory, "test", test)
    shuffle = random.Random(2026121811)
    rng = random.Random(2026121813)
    opportunities, choices, comparisons = [], [], []
    jobs = {"screen": [], "test": []}
    distinct = {}
    recipients = zip(
        lock["recipients"], screen["decisions"], test["assignments"], parents, strict=True
    )
    for slot, (info, row, assignment, parent) in enumerate(recipients, 1):
        require(
            row["slot"] == slot == assignment["slot"] and row["study"] == info["study"], "recipient"
        )
        priority = list(product(range(1, 49), FUNCTIONS))
        shuffle.shuffle(priority)
        expanded, results, entries, names = screening(
            row, info, prior, priority, parent, donors, driver
        )
        opportunities.extend(expanded)
        choices.extend(results)
        order = list(dict.fromkeys(entries.values()))
        rng.shuffle(order)
        require(
            assignment["entries"] == entries and assignment["order"] == order, "fresh assignments"
        )
        jobs["screen"].extend((slot, name, code) for code, name in names.items())
        jobs["test"].extend((slot, f"policy{i:02d}", code) for i, code in enumerate(order))
        distinct[info["study"]] = {
            "screen_changes": len(names) - 1,
            "test_including_original": len(order),
        }

        def values(code, slot=slot, order=order):
            return fresh[slot, f"policy{order.index(code):02d}"]

        original = entries["recipient"]
        before = values(original)
        for label, code in entries.items():
            comparisons.append(
                {
                    "recipient": slot,
                    "study": info["study"],
                    "arm": label,
                    "policy": code,
                    **compare(before, values(code), code != original),
                }
            )
    for stage, r in receipts.items():
        require(
            jobs[stage] == [(j["slot"], j["name"], j["policy"]) for j in r["jobs"]],
            "all distinct sources",
        )
    costs = {
        stage: {k: r[k] for k in ("positions", "executions", "timing", "dispatch")}
        for stage, r in receipts.items()
    }
    summary = {
        "registration": digest(lock),
        "scan": lock["scan"],
        "distinct": distinct,
        "cost": costs,
        "screen": choices,
        "fresh": comparisons,
        "sha256": {
            name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
            for name in ("sources.json", "screen.csv.xz", "test.csv.xz")
        },
    }
    return opportunities, choices, comparisons, summary


def verify(directory=HERE / "results", root=HERE):
    table, choices, comparisons, summary = derive(directory, root)
    for name, expected in (("opportunities", table), ("choices", choices), ("paired", comparisons)):
        with (directory / (name + ".csv")).open(newline="") as stream:
            actual = list(csv.DictReader(stream))
        require(
            actual
            == [{k: "" if v is None else str(v) for k, v in row.items()} for row in expected],
            name,
        )
    require(summary == json.loads((directory / "summary.json").read_bytes()), "summary")
    return summary


if __name__ == "__main__":
    result = verify()
    print(
        "Verified", len(result["screen"]), "choices and", len(result["fresh"]), "paired deployments"
    )
    for item in result["fresh"]:
        print(item["study"], item["arm"], item["wins"], "insertions,", item["faults"], "faults")
