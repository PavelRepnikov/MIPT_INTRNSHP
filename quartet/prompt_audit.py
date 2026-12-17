"""Count each archived initial peg reply once and check an unsent drafting reminder."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from report.diagnostics import _csv, _json
from search import population

from . import drafting, protocol
from .recount import TASK, digest, locked, require

COHORTS = {
    "original": ("report/results/registered/proposals.csv", 30),
    "pilot": ("wrist/results/slots.csv", 40),
    "replication": ("quartet/results/slots.csv", 48),
}
ORIGINAL_NAMES = {
    "arm": "method",
    "rep": "repetition",
    "request": "request_sha256",
    "input": "input_tokens",
    "output": "output_tokens",
    "wins": "successes",
    "attempts": "simulator_calls",
}
PROFILES = ("balanced", "white_end", "independent")
BINS = ("up_to_3000", "3001_to_4095", "4096", "missing")
REMINDER = (
    "The reply limit is 4,096 tokens. Leave space to finish all four functions, including "
    "place. Keep comments brief and retain the control logic you need."
)


def preview(idea):
    body = drafting.request(idea, compact=False)
    body["messages"][-1]["content"] += "\n\n" + REMINDER
    return body


def prompts(limit):
    profiles, expected = {}, {}
    for name, idea in zip(PROFILES, population.PEG_IDEAS, strict=True):
        body = drafting.request(idea, compact=False)
        revised = preview(idea)
        before, after = (len(json.dumps(b).encode()) for b in (body, revised))
        require(before < after <= limit, "serialized prompt size")
        require(body["max_tokens"] == revised["max_tokens"] == 4096, "output cap")
        profiles[name] = {
            "suggestion": idea,
            "original_hash": digest(body),
            "reminder_hash": digest(revised),
            "original_bytes": before,
            "reminder_bytes": after,
        }
        for slot in range(1, 11):
            request = digest(
                {"slot": slot, "operation": "initialize", "parent": None, "body": body}
            )
            require(request not in expected, "distinct prompt hashes")
            expected[request] = (name, slot, before)
    return profiles, expected


def length_bin(value):
    if value == "":
        return "missing"
    tokens = int(value)
    require(0 <= tokens <= 4096, "reply length")
    if tokens == 4096:
        return "4096"
    return "up_to_3000" if tokens <= 3000 else "3001_to_4095"


def replies(study, rows, sets, expected):
    """Match the fresh execution to exactly one provider call, including shared founders."""
    fresh, live, seeds = {}, {}, {}
    for row in rows:
        if row.get("task", TASK) != TASK or row["operation"] != "initialize":
            continue
        if study == "original":
            row = {**row, **{name: row[field] for name, field in ORIGINAL_NAMES.items()}}
        rep, slot = int(row["rep"]), int(row["slot"])
        task, seed, arm = row["job"].split("/")
        seed = int(seed)
        require(task == TASK and arm == row["arm"] and int(row.get("seed", seed)) == seed, "job")
        require(seeds.setdefault(rep, seed) == seed, "search seed")
        name, position, size = expected.get(row["request"], (None, None, None))
        require(position == slot and name == PROFILES[(seed + slot - 1) % 3], "scheduled prompt")
        require(int(row.get("request_bytes", size)) == size, "body length")
        require(row["origin"] in {"live", "shared"}, "reply origin")
        require(0 <= int(row["wins"]) <= int(row["attempts"]) <= 8, "trial counts")
        status = row["status"]
        require(status in {"evaluated", "failed", "duplicate", "invalid", "interrupted"}, "status")
        if status in {"evaluated", "failed"}:
            require(int(row["attempts"]) == 8 and row["policy"], "completed trials")
        if status != "evaluated":
            require(int(row["wins"]) == 0, "ineligible wins")
        key = rep, slot
        if row["origin"] == "live":
            require(key not in live, "duplicate provider call")
            live[key] = row
        if arm == "fresh":
            require(key not in fresh, "duplicate fresh slot")
            fresh[key] = row
    keys = {(rep, slot) for rep in range(1, sets + 1) for slot in range(1, 11)}
    require(fresh.keys() == live.keys() == keys and len(set(seeds.values())) == sets, "coverage")
    for rep, slot in sorted(keys):
        r, provider = fresh[rep, slot], live[rep, slot]
        require(
            all(r[k] == provider[k] for k in ("policy", "request", "input", "output"))
            and (
                r["origin"] == "live"
                or (slot <= 3 and r.get("shared_from", provider["job"]) == provider["job"])
            ),
            "shared reply",
        )
        eligible = r["status"] == "evaluated"
        wins = int(r["wins"])
        yield {
            "study": study,
            "rep": rep,
            "seed": seeds[rep],
            "slot": slot,
            "profile": expected[r["request"]][0],
            "job": r["job"],
            "provider_arm": provider["arm"],
            "request": r["request"],
            "policy": r["policy"],
            "input": r["input"],
            "output": r["output"],
            "length": length_bin(r["output"]),
            "status": r["status"],
            "attempts": int(r["attempts"]),
            "wins": wins,
            "eligible": int(eligible),
            "discovery": int(eligible and wins > 0),
            "execution_differs": int(
                any(r[k] != provider[k] for k in ("status", "attempts", "wins"))
            ),
        }


def found(rows):
    return {(r["study"], r["rep"]) for r in rows if r["discovery"]}


def counts(rows):
    return {
        "requests": len(rows),
        "eligible": sum(r["eligible"] for r in rows),
        "discoveries": sum(r["discovery"] for r in rows),
        "winning_trials": sum(r["wins"] for r in rows if r["eligible"]),
        "sets_with_discovery": len(found(rows)),
    }


def lengths(rows):
    return {key: counts([r for r in rows if r["length"] == key]) for key in BINS}


def summarize(rows):
    sets = {(r["study"], r["rep"]) for r in rows}
    full, balanced, discoveries = {}, {}, {}
    for name in PROFILES:
        group = [r for r in rows if r["profile"] == name]
        first = [r for r in group if r["slot"] <= 9]
        exposure = Counter((r["study"], r["rep"]) for r in first)
        require(exposure == dict.fromkeys(sets, 3), "balanced exposure")
        full[name] = {**counts(group), "by_length": lengths(group)}
        balanced[name] = counts(first)
        discoveries[name] = found(first)
    white = discoveries["white_end"]
    pairs = {}
    for name in ("balanced", "independent"):
        other = discoveries[name]
        pairs[name] = {
            "white_only": len(white - other),
            "other_only": len(other - white),
            "both": len(white & other),
            "neither": len(sets - white - other),
            "ties": len(sets) - len(white ^ other),
        }
    return {
        "sets": len(sets),
        "shared_from_another_arm": sum(r["provider_arm"] != "fresh" for r in rows),
        "execution_differences": sum(r["execution_differs"] for r in rows),
        "statuses": dict(Counter(r["status"] for r in rows)),
        "all_ten": {**counts(rows), "by_length": lengths(rows), "by_profile": full},
        "first_nine": {"by_profile": balanced, "paired_with_white_end": pairs},
    }


def calculate(root):
    profiles, expected = prompts(locked(root / "registration.json")["max_body_bytes"])
    calls = []
    summary = {"reminder": REMINDER, "profiles": profiles, "sources": {}}
    for study, (path, sets) in COHORTS.items():
        source = root.parent / path
        with source.open(newline="") as stream:
            cohort = list(replies(study, csv.DictReader(stream), sets, expected))
        calls.extend(cohort)
        summary["sources"][path] = hashlib.sha256(source.read_bytes()).hexdigest()
        summary[study] = summarize(cohort)
    summary["inventory"] = summarize(calls)
    return calls, summary


def write(folder, calls, summary):
    _csv(folder / "calls.csv", calls)
    _json(folder / "summary.json", summary)


def verify(root):
    calls, summary = calculate(root)
    with TemporaryDirectory() as work:
        write(Path(work), calls, summary)
        for file in Path(work).iterdir():
            require(file.read_bytes() == (root / "drafts" / file.name).read_bytes(), file.name)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="create the two tables once")
    args = parser.parse_args()
    if args.write:
        calls, summary = calculate(protocol.HERE)
        write(protocol.HERE / "drafts", calls, summary)
    else:
        summary = verify(protocol.HERE)
    print(
        json.dumps({key: summary[key]["all_ten"]["discoveries"] for key in (*COHORTS, "inventory")})
    )


if __name__ == "__main__":
    main()
