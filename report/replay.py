"""Check the numerical studies by rerunning each distinct program and layout once."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from evaluator import simulator as sim
from experiments import records, selection
from search import evaluation, logs
from search.resets import MatchedStarts

from . import verify
from .build import DATA, STARTS

REFERENCE = DATA / "peg-trajectories.json"


def _rows(table):
    with table.open(newline="") as stream:
        yield from csv.DictReader(stream)


def catalogue(data=DATA):
    """Only locally reconstructed, hash-checked programs from the published designs."""
    programs, cases = {}, {}
    paths = defaultdict(list)
    for prefix, focal in verify.COMPARISONS.items():
        verify.verify(prefix, focal, data)
        for start in STARTS:
            name = f"{prefix}-{start}"
            for slot in _rows(data / f"{name}-lineage.csv"):
                if slot["policy"] not in programs:
                    programs[slot["policy"]] = selection.reconstruct(slot)
            for table in ("search", "panels"):
                for r in _rows(data / f"{name}-{table}.csv"):
                    key = (r["policy"], int(r["scene"]))
                    job = Path(r["task"], r["seed"], r["method"])
                    search = table == "search"
                    if search:
                        folder = Path("searches") / job / "slots" / f"{int(r['slot']):04d}"
                    else:
                        label = "research" if r["panel"] == "research" else r["checkpoint"]
                        folder = Path("panels") / job / label
                    entry = {
                        "search": search,
                        "outcome": r["outcome"],
                        "steps": int(r["steps"]),
                        "actions_hash": r["actions_hash"],
                        "reset_hash": r["reset_hash"],
                    }
                    if search:
                        entry.update(
                            progress=int(r["progress"]),
                            first_failure=r["first_failure"],
                            stable=int(r["stable"]),
                            clearance=r["clearance"],
                            ik_calls=int(r["ik_calls"]),
                        )
                    if cases.setdefault(key, entry) != entry:
                        raise ValueError(f"Inconsistent published trial {key}")
                    paths[key].append(Path(name) / folder / f"{key[1]}.json")
    return programs, cases, paths


def fingerprint(record):
    """Include all commands, physical states, sensor inputs at reset and diagnostics."""
    fields = dict(record)
    # Raw frame rounding can differ within MatchedStarts' allowance. The hash of
    # what the program actually received is part of the episode.
    fields.pop("capture")
    episode = fields["episode"] = dict(record["episode"])
    del episode["elapsed_s"], episode["policy_s"]
    if "cost" in fields:
        fields["cost"] = dict(record["cost"])
        del fields["cost"]["geometry_s"]
    return logs.digest(fields)


def _check(record, key, expected):
    policy, scene = key
    ep = record["episode"]
    if (
        ep["task"] != sim.PEG
        or ep["seed"] != scene
        or record["policy"] != policy
        or len(ep["state_hashes"]) != len(ep["actions"]) + 1
        or record["success"] != (ep["outcome"] == "success")
    ):
        raise ValueError(f"Unexpected episode identity or state count for {key}")
    trial = evaluation.summarize(record)
    actual = {
        "search": "diagnosis" in record,
        "outcome": ep["outcome"],
        "steps": len(ep["actions"]),
        "actions_hash": trial["actions"],
        "reset_hash": trial["reset"],
    }
    if actual["search"]:
        d = record["diagnosis"]
        actual.update(
            progress=trial["progress"],
            first_failure=d["first"] or "",
            stable=int(bool(d.get("stable"))),
            clearance=d.get("clearance", {}).get("result", ""),
            ik_calls=trial["ik_calls"],
        )
    if actual != expected:
        delta = [k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k)]
        raise ValueError(f"Published values differ for {key} in {sorted(delta)}")
    return fingerprint(record)


def original(runs, cases, paths):
    """Refuse to collapse repetitions unless their entire physical histories agree."""
    for name in sorted({p.parts[0] for group in paths.values() for p in group}):
        records.results(runs / name)
    traces = {}
    for key, group in paths.items():
        policy, scene = key
        expected = traces.setdefault(policy, {})
        for relative in group:
            trace = _check(logs.read(runs / relative), key, cases[key])
            if expected.setdefault(str(scene), trace) != trace:
                raise ValueError(f"Physical history differs at {relative}")
    return traces


def _plan(cases, paths, reference):
    entries = {(policy, int(s)) for policy, trials in reference.items() for s in trials}
    if entries != cases.keys():
        raise ValueError("Incomplete trajectory reference")
    return {
        "assignments": sum(map(len, paths.values())),
        "programs": len(reference),
        "episodes": len(cases),
        "actions": sum(c["steps"] for c in cases.values()),
        "reference": logs.digest(reference),
    }


def run(root, programs, cases, reference, *, resume=False, stop_after=None):
    """A technical replay never supplies observations or rewards to a search."""
    limit = len(cases) if stop_after is None else stop_after
    if not 1 <= limit <= len(cases):
        raise ValueError("Choose a stop boundary within the distinct episode count")
    manifest = {
        "code": records.code(),
        "implementation": records.file_hash(Path(__file__)),
        "reference": logs.digest(reference),
    }
    if not resume:
        root.mkdir(parents=True, exist_ok=False)
        logs.write(root / "manifest.json", manifest)
    with logs.locked(root):
        if logs.read(root / "manifest.json") != manifest:
            raise ValueError("Replay code or reference changed")
        saved = sorted(p.name for p in root.glob("[0-9]*.json"))
        if saved != [f"{i:05d}.json" for i in range(1, len(saved) + 1)] or len(saved) > limit:
            raise ValueError("Missing or unexpected saved episode")
        # Check the completed prefix before spending time in the simulator.
        keys = sorted(cases)[:limit]
        actions = 0
        for key, name in zip(keys[: len(saved)], saved, strict=True):
            policy, scene = key
            record = logs.read(root / name)
            if _check(record, key, cases[key]) != reference[policy][str(scene)]:
                raise ValueError(f"Physical trajectory or diagnosis differs at {name}")
            actions += cases[key]["steps"]
        if len(saved) < limit:
            with records.ActiveTimer(root) as timer:
                env = MatchedStarts(sim.make_env(sim.PEG, False), root)
                try:
                    for i, key in enumerate(keys[len(saved) :], len(saved) + 1):
                        policy, scene = key
                        case = cases[key]
                        record = evaluation.evaluate(
                            env,
                            programs[policy],
                            scene,
                            diagnose=case["search"],
                            camera=True,
                            entry=True,
                        )
                        name = f"{i:05d}.json"
                        logs.write(root / name, record)
                        timer.checkpoint()
                        if _check(record, key, case) != reference[policy][str(scene)]:
                            raise ValueError(f"Physical trajectory or diagnosis differs at {name}")
                        actions += case["steps"]
                        if i % 25 == 0 or i == limit:
                            print(f"Matched {i}/{limit} distinct episodes", flush=True)
                finally:
                    env.close()
        timing = logs.read(root / "timing.json")
    return {
        "matched": limit,
        "actions": actions,
        "state_hashes": actions + limit,
        "complete": limit == len(cases),
        "active_s": timing["active_s"],
        "partial_time": timing["partial"] or timing["running"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--journals", type=Path, help="Recompute digests from original experiment roots."
    )
    source.add_argument(
        "--output", type=Path, help="Run the isolated simulator in a new directory."
    )
    parser.add_argument(
        "--write-reference", type=Path, help="Save a new reference from --journals."
    )
    parser.add_argument(
        "--resume", action="store_true", help="Verify and continue an existing replay."
    )
    parser.add_argument("--stop-after", type=int, help="Absolute number of distinct episodes.")
    args = parser.parse_args()
    if args.write_reference and not args.journals:
        parser.error("--write-reference requires --journals")
    if (args.resume or args.stop_after is not None) and not args.output:
        parser.error("--resume and --stop-after require --output")
    programs, cases, paths = catalogue()
    if args.journals:
        traces = original(args.journals, cases, paths)
        if args.write_reference:
            if args.write_reference.exists():
                raise FileExistsError(args.write_reference)
            logs.write(args.write_reference, traces)
        elif traces != logs.read(REFERENCE):
            raise ValueError("Original journals differ from published trajectories")
    reference = logs.read(args.write_reference or REFERENCE)
    print(json.dumps(_plan(cases, paths, reference), indent=2), flush=True)
    if args.output:
        outcome = run(
            args.output,
            programs,
            cases,
            reference,
            resume=args.resume,
            stop_after=args.stop_after,
        )
        print(json.dumps(outcome, indent=2))


if __name__ == "__main__":
    main()
