"""Reproduce the study tables and gap curves from all three authenticated journals."""

import argparse
import json
import lzma
import math
import tempfile
from collections import Counter
from pathlib import Path
from statistics import median

from report.approach import gap_mm
from report.diagnostics import _csv, _json
from report.release import same_directory
from search import logs
from wrist import advance_signal

from . import design as d
from . import motion, run, scoring

DEST = d.HERE / "results"
METHODS = ("original", "straight", "center", "selected")


def budget(receipt, rows):
    return {
        "executions": receipt["executions"],
        "commands": receipt["commands"],
        "physical_layouts": len(receipt["layouts"]),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "active_seconds": receipt["timing"]["active_s"],
        "partial_clock": receipt["timing"]["partial"],
        "worker_episode_seconds": receipt["worker_episode_seconds"],
        "interrupted": receipt["interrupted"],
        "rounded_resets": receipt["rounded_resets"],
        "digest": logs.digest(receipt),
    }


def controllers(pairs):
    """Report each program once, including sources with no warning or no improvement."""
    results = []
    for p in sorted({r["parent"] for r in pairs}):
        rows = [r for r in pairs if r["parent"] == p]
        results.append(
            {
                "parent": p,
                "group": rows[0]["group"],
                "starts": len(rows),
                "warnings": sum(r["trigger"] is not None for r in rows),
                **{name: sum(r[name] for r in rows) for name in METHODS},
                "gains": sum(r["selected"] > r["original"] for r in rows),
                "losses": sum(r["selected"] < r["original"] for r in rows),
            }
        )
    return results


def curve(cases, menu):
    """Uniform subsets of the numerical menu, for description after selection only."""
    n = len(scoring.DRAWS)
    wins = sorted(menu[m]["wins"] for m in scoring.DRAWS)
    # For any k-subset, its last member in sorted order scores the maximum.
    # There are C(i,k-1) subsets with last index i. Ties cause no double counting.
    return [
        {
            "draws": k,
            "executions": k * len(cases),
            "expected_best_single": (
                sum(w * math.comb(i, k - 1) for i, w in enumerate(wins)) / math.comb(n, k)
                if k
                else 0
            ),
            "expected_cases": sum(
                1 - math.comb(n - r["draw_wins"], k) / math.comb(n, k) for r in cases
            ),
        }
        for k in range(n + 1)
    ]


def withheld(rows):
    """Descriptive leave-one-program-out check restricted to the development histories."""
    data = [r for r in rows if r["move"] in scoring.DRAWS]
    result = []
    for pid in sorted({r["parent"] for r in data}):
        trial = [r for r in data if r["parent"] == pid]
        training = [r for r in data if r["parent"] != pid and r["win"]]

        def rank(m, records=training):
            wins = [r for r in records if r["move"] == m]
            return (
                -len(wins),
                -len({r["parent"] for r in wins}),
                sum(r["steps"] - r["trigger"] for r in wins),
                m,
            )

        m = min(scoring.DRAWS, key=rank)
        result.append(
            {
                "omitted_parent": pid,
                "chosen": m,
                "training_wins": -rank(m)[0],
                "training_cases": (len(data) - len(trial)) // len(scoring.DRAWS),
                "withheld_wins": sum(r["win"] for r in trial if r["move"] == m),
                "withheld_cases": len(trial) // len(scoring.DRAWS),
            }
        )
    return result


def windows(root, cases):
    """A public teaching example ends on the warning frame. No private coordinates or suffix."""
    examples = []
    for row in cases:
        p, s, end = row["parent"], row["scene"], row["trigger"]
        record = logs.read(run.raw(root, "screen", p, s, scoring.BASE))["result"]
        public = record["public"]
        observation = {**public, "frames": public["frames"][end - 5 : end + 1]}
        actions = record["episode"]["actions"][end - 5 : end]
        d.require(motion.warning(observation, actions) == 5, "warning window")
        x = [r[2][0] for r in observation["frames"]]
        examples.append(
            {
                "parent": p,
                "scene": s,
                "trigger": end,
                "forward_requests": sum(advance_signal.forward(actions, public["axis"])),
                "tip_advance_mm": max(x) - x[0],
                "observations": observation,
                "actions": actions,
            }
        )
    return examples


def gaps(root, rows):
    """Private, after scoring. Compare all branches six commands after the warning."""
    paths, diagnostic = {}, []
    for row in rows:
        pid, scene, m = row["parent"], row["scene"], row["move"]
        key = f"{pid}/{scene}"
        record = logs.read(run.raw(root, "search", pid, scene, m))["result"]
        exact = [gap_mm(p, record["radius"]) for p in record["tip"]]
        path = [round(v, 4) for v in exact]
        start = row["trigger"]
        if m == scoring.REPLAY:
            paths[key] = {"prefix": path[:start], "suffixes": {}}
        d.require(paths[key]["prefix"] == path[:start], "same displayed prefix")
        paths[key]["suffixes"][str(m)] = path[start:]
        after = exact[start - 1 :]
        d.require(len(after) >= 7, "observed through sixth command")
        diagnostic.append(
            {
                "parent": pid,
                "scene": scene,
                "move": m,
                "win": row["win"],
                "commands_after_warning": len(after) - 1,
                "warning_gap_mm": after[0],
                "sixth_gap_mm": after[6],
                "farther_at_six": int(after[6] > after[0]),
                "first_closer": next((i for i, g in enumerate(after) if g < after[0]), None),
            }
        )
    return paths, diagnostic


def patience(diagnostics):
    """Had a reduction in private gap been required by tick k, which successes survive?

    This is an offline sensitivity analysis. No trial was stopped using this metric.
    """
    draws = [r for r in diagnostics if r["move"] in scoring.DRAWS]
    original_hits = [r for r in draws if r["win"]]
    d.require(all(r["first_closer"] for r in original_hits), "all hits close the gap")
    rows = []
    for k in range(1, 21):
        kept = [r for r in draws if r["first_closer"] and r["first_closer"] <= k]
        wins = [r for r in kept if r["win"]]
        scores = Counter(r["move"] for r in wins)
        rows.append(
            {
                "commands": k,
                "trials_kept": len(kept),
                "wins_kept": len(wins),
                "wins_lost": len(original_hits) - len(wins),
                "cases_retaining_win": len({(r["parent"], r["scene"]) for r in wins}),
                "best_single_count": max(scores.values(), default=0),
            }
        )
    return rows


def development(root, out, search, branches, menu):
    _csv(out / "movements.csv", menu)
    cases = [{**r, "winners": " ".join(map(str, r["winners"]))} for r in search["cases"]]
    _csv(out / "cases.csv", cases)
    _csv(out / "opportunities.csv", curve(cases, menu))
    _csv(out / "leave_one_out.csv", withheld(branches))
    _json(out / "warnings.json", windows(root, cases))
    paths, diagnostic = gaps(root, branches)
    _csv(out / "distance_checks.csv", diagnostic)
    _csv(out / "patience.csv", patience(diagnostic))
    with lzma.open(out / "distances.json.xz", "xb", preset=3) as f:
        f.write(json.dumps(paths, allow_nan=False, separators=(",", ":")).encode())


def build(root, out, history=True):
    out.mkdir(parents=True, exist_ok=False)
    budget_rows = {}
    sources = {}
    for stage in d.STAGES:
        receipt, rows = run.verify_stage(root, stage, history)
        budget_rows[stage] = budget(receipt, rows)
        sources[stage] = (receipt["data"], rows)
        _csv(out / f"{stage}.csv", rows)
    screen, screen_rows = sources["screen"]
    search, branches = sources["search"]
    transfer, assessment = sources["assessment"]
    lock = logs.read(d.LOCK)
    menu = [
        {**score, **spec}
        for score, spec in zip(search["scores"], lock["plan"]["menu"], strict=True)
    ]
    development(root, out, search, branches, menu)
    cases = search["cases"]
    pairs = scoring.paired(assessment, screen["parents"], search["selected"])
    _csv(out / "paired.csv", pairs)
    _csv(out / "controllers.csv", controllers(pairs))
    _csv(
        out / "sources.csv",
        [
            {
                **r,
                "group": "seen"
                if r["id"] in screen["parents"]
                else "new"
                if r["id"] in screen["unseen"]
                else "reserve",
            }
            for r in lock["plan"]["parents"]
        ],
    )
    summary = {
        "study": d.ID,
        "registration": logs.digest(lock),
        "screen": {
            "scenes": len(screen_rows),
            "stalls": len(cases),
            "counts": dict(Counter(r["parent"] for r in screen_rows)),
            "median_commands_remaining": median(100 - r["trigger"] for r in cases),
        },
        "search": {
            **{k: v for k, v in search.items() if k not in ("scores", "cases")},
            "attempts": sum(r["move"] >= 0 for r in branches),
            "controls": sum(r["move"] == -1 for r in branches),
            "changed": sum(r["changed"] is not None for r in branches),
            "distinct": sum(r["distinct"] for r in cases),
            "fixed_wins": [r["wins"] for r in menu[:2]],
            "selected_move": menu[search["selected"]],
        },
        "transfer": transfer,
        "logical_assessments": len(pairs) * len(METHODS),
        "cost": budget_rows,
    }
    _json(out / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=DEST)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "results" if args.verify else args.out
        summary = build(args.root, dest, not args.no_history)
        if args.verify:
            same_directory(args.out, dest)
        print(d.ID, logs.digest(summary))


if __name__ == "__main__":
    main()
