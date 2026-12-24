"""Audit the interrupted adaptive search against the same frozen design run in full."""

import argparse
import json
from pathlib import Path

from evaluator import sandbox
from experiments import records
from search import logs

from . import verify
from .build import DATA
from .replay import fingerprint


def _trials(root):
    return {path.relative_to(root) for path in root.glob("**/[0-9]*.json") if path.stem.isdigit()}


def _comparison(first, second, attempted, snapshot):
    """Match physical histories, excluding only wall times and RGB rounding instrumentation."""
    job = attempted["job"]
    interrupted = Path("searches") / job / "slots" / f"{attempted['slot']:04d}"
    gap = interrupted / f"{attempted['scene']}.json"
    if (
        logs.read(snapshot / interrupted / "attempt.json")["seed"] != attempted["scene"]
        or sandbox.identifier(sandbox.load_source(snapshot / interrupted / "program.py"))
        != attempted["policy"]
        or attempted["attempted"] != attempted["completed"] + 1
    ):
        raise ValueError("The interrupted attempt does not match the incident")
    prefix = _trials(snapshot)
    before, after = _trials(first), _trials(second)
    if (
        len(prefix) != attempted["completed"]
        or not prefix <= before
        or after - before != {gap}
        or before - after
    ):
        raise ValueError("Unexpected missing or extra episodes")
    if logs.read(second / gap)["policy"] != attempted["policy"]:
        raise ValueError("The verification did not reach the interrupted policy")
    same = actions = states = prefix_actions = capture_changes = 0
    divergent = []
    for path in sorted(before):
        if path in prefix and records.file_hash(snapshot / path) != records.file_hash(first / path):
            raise ValueError(f"Original trial changed on resume at {path}")
        original = logs.read(first / path)
        verification = logs.read(second / path)
        same_capture = original["capture"] == verification["capture"]
        if fingerprint(original) != fingerprint(verification):
            slots = interrupted.parent
            later = path.is_relative_to(slots) and int(path.parent.name) > attempted["slot"]
            scoring = path.is_relative_to(Path("panels") / job)
            if (
                path in prefix
                or not (later or scoring)
                or original["policy"] == verification["policy"]
            ):
                raise ValueError(f"Unexpected divergence at {path}")
            divergent.append(str(path))
            continue
        episode = original["episode"]
        same += 1
        capture_changes += not same_capture
        actions += len(episode["actions"])
        states += len(episode["state_hashes"])
        if path in prefix:
            prefix_actions += len(episode["actions"])
    if prefix_actions != attempted["commands"]:
        raise ValueError("Pre-interruption action count changed")
    return {
        "prefix_matched": len(prefix),
        "exact_matches": same,
        "matched_actions": actions,
        "matched_state_hashes": states,
        "matches_with_different_raw_capture": capture_changes,
        "changed_descendants": divergent,
    }


def compare(runs):
    attempted = logs.read(DATA / "peg-adaptive-interruption.json")
    first = runs / "interrupted" / attempted["experiment"]
    snapshot = runs / "interrupted" / "attempt-907"
    second = runs / "experiments" / attempted["experiment"]
    a, left = records.results(first)
    b, right = records.results(second)
    if records.evidence_hash(snapshot) != attempted["evidence"]:
        raise ValueError("Pre-interruption snapshot changed")
    for field in ("spec", "model", "git", "code", "plan"):
        if a[field] != b[field]:
            raise ValueError(f"Unmatched {field}")
    if (
        a["git"]["commit"] != attempted["revision"]
        or left["usage"]["interrupted"] != 1
        or right["usage"]["interrupted"]
    ):
        raise ValueError("Unexpected run or interruption count")
    changes = _comparison(first, second, attempted, snapshot)
    if (
        changes["exact_matches"] + len(changes["changed_descendants"]) + 1
        != a["plan"]["budget"]["episodes"]
    ):
        raise ValueError("The technical comparison did not cover all assignments")
    resets, seen = {}, {}
    for result, name in ((left, "interrupted"), (right, "verification")):
        changes[name] = [
            {
                **{
                    k: j[k]
                    for k in ("key", "validation_rate", "research_rate", "auc", "selected_at")
                },
                "program": j["research"]["policy"],
                "interrupted": j["usage"]["interrupted"],
            }
            for j in result["jobs"]
        ]
        public = verify.forward_scores(interrupted=name == "interrupted", resets=resets, seen=seen)
        if changes[name] != public:
            raise ValueError(f"{name} scores differ from the published tables")
    for old, new in zip(changes["interrupted"], changes["verification"], strict=True):
        if old["key"] != attempted["job"] and old != new:
            raise ValueError("Scoring changed outside the interrupted search")
    return changes


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs", type=Path, default=Path("runs"))
    cli.add_argument(
        "--output", type=Path, help="Record a new comparison. Default checks the published copy."
    )
    args = cli.parse_args()
    result = compare(args.runs)
    if args.output:
        if args.output.exists():
            raise FileExistsError(args.output)
        logs.write(args.output, result)
    elif result != logs.read(DATA / "peg-adaptive-recovery.json"):
        raise ValueError("The public comparison changed")
    print(json.dumps({k: v if isinstance(v, int) else len(v) for k, v in result.items()}))
