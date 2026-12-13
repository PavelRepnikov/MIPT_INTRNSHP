"""Reconcile the three conditions from completed journals, without model calls."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from search import engine, evaluation, logs
from search.repair import rules


def _metrics(root, row):
    events = Counter()
    driver = Counter()
    for trial in row["trials"]:
        saved = logs.read(logs.folder(root, row["slot"]) / f"{trial['seed']}.json")
        if evaluation.summarize(saved) != trial:
            raise ValueError(f"Trial summary differs in {root}, slot {row['slot']}")
        events.update(saved["episode"]["milestones"].keys())
        driver.update(trial["feedback"]["diagnosis"].get("driver_steps", {}))
    return {
        "slot": row["slot"],
        "status": row["status"],
        "parent": row["parent"],
        "allowed": row.get("edit", {}).get("allowed"),
        "changed": row.get("changed", []),
        "successes": row["successes"],
        "episodes": len(row["trials"]),
        "driver_steps": dict(driver),
        "native_milestones": dict(sorted(events.items())),
        "evidence": rules.review(row["trials"]) if row["trials"] else None,
    }


def compare(roots):
    population = None
    arms = {}
    timings = {}
    settings = None
    for root in roots:
        with logs.locked(root):
            cfg, state, _ = logs.load(root)
            if cfg.condition not in rules.CONDITIONS or cfg.condition in arms:
                raise ValueError("Provide one run per repair condition")
            history = state["history"]
            if len(history) != cfg.slots or cfg.founders >= cfg.slots:
                raise ValueError("A complete search with at least one edit is required")
            shared = asdict(cfg)
            del shared["condition"]
            shared["scenes"] = list(cfg.scenes)
            founders = []
            for row in history[: cfg.founders]:
                response = logs.read(logs.folder(root, row["slot"]) / "response.json")
                founders.append(
                    (response, engine.decision(row), [t["reset"] for t in row["trials"]])
                )
            if population is None:
                settings, population = shared, founders
            elif shared != settings or founders != population:
                raise ValueError(
                    "Unmatched budget, founders, behavior, diagnostics or reset frames"
                )

            summary = state["summary"]
            arms[cfg.condition] = {
                k: summary[k]
                for k in (
                    "charged_scenes",
                    "simulator_calls",
                    "steps",
                    "input_tokens",
                    "output_tokens",
                    "elites",
                    "ik_calls",
                    "edits",
                    "restricted",
                    "redirected",
                    "rejected",
                    "recovered",
                    "lost",
                )
            }
            arms[cfg.condition]["slots"] = [_metrics(root, r) for r in history]
            timings[cfg.condition] = {
                "active_s": round(state["elapsed_s"], 3),
                "geometry_s": round(summary["geometry_s"], 3),
                "live_replies": summary["live_replies"],
                "live_request_s": round(
                    sum(r.get("generation_s", 0) for r in history if r["origin"] == "live"), 3
                ),
            }
    if set(arms) != set(rules.CONDITIONS):
        raise ValueError("All three conditions are required")
    return {"config": settings, "arms": arms, "timings": timings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs=3)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("Choose a fresh output file")
    result = compare(args.runs)
    if args.reference:
        expected = logs.read(args.reference)
        if any(result[key] != expected[key] for key in ("config", "arms")):
            raise ValueError("Paired results differ from the recorded comparison")
    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        logs.write(args.output, result)
    print(
        json.dumps(
            {
                arm: {k: v for k, v in row.items() if k != "slots"}
                for arm, row in result["arms"].items()
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
