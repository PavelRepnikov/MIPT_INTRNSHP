"""Verify the frozen choice as one uninterrupted sandbox session per assessment start."""

import argparse
import multiprocessing as mp
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts

from . import deploy, run
from . import design as d

OUT = d.HERE / "forward.json"
_env = _sources = None


def identity(episode):
    """Include every command, physical state and native outcome, ignoring timing only."""
    return logs.digest({k: v for k, v in episode.items() if k not in ("elapsed_s", "policy_s")})


def init(root, sources):
    global _env, _sources
    _env = MatchedStarts(sim.make_env(sim.PEG, False), root / "assessment", replay=True)
    _sources = sources


def execute(key):
    p, s = key
    result = sandbox.run_candidate(_env, _sources[p], seed=s)
    return {
        "parent": p,
        "scene": s,
        "outcome": result.outcome,
        "steps": len(result.actions),
        "episode": identity(asdict(result)),
        "policy_s": result.policy_s,
        "elapsed_s": result.elapsed_s,
        "rounded_channels": _env.capture["rounded_channels"],
    }


def setup(root, *, history=True):
    receipt, _ = run.verify_stage(root, "assessment", history=history)
    chosen, sources = deploy.deployment()
    scenes = logs.read(d.LOCK)["plan"]["assessment"]
    jobs = [(p, s) for s in scenes for p in sources]
    binding = {
        "assessment": logs.digest(receipt),
        "selected": chosen,
        "programs": {str(p): sandbox.identifier(b) for p, b in sources.items()},
        "files": {
            name: sha256((d.HERE / name).read_bytes()).hexdigest()
            for name in ("deploy.py", "forward.py", "FORWARD.md")
        },
    }
    return binding, sources, jobs


def compare(root, chosen, jobs, rows):
    """Open the comparator trajectories only on the evaluator side, after execution."""
    mismatches = []
    triggered = 0
    for (p, s), r in zip(jobs, rows, strict=True):
        d.require((r["parent"], r["scene"]) == (p, s), "forward assignments")
        base = logs.read(run.raw(root, "assessment", p, s, -2))["result"]
        expected = base["episode"]
        if base["end"] is not None:
            triggered += 1
            expected = logs.read(run.raw(root, "assessment", p, s, chosen))["result"]["episode"]
        if (
            r["episode"] != identity(expected)
            or r["outcome"] != expected["outcome"]
            or r["steps"] != len(expected["actions"])
        ):
            mismatches.append([p, s])
    return {
        "executions": len(rows),
        "commands": sum(r["steps"] for r in rows),
        "triggers_expected": triggered,
        "successes": sum(r["outcome"] == "success" for r in rows),
        "mismatches": mismatches,
        "max_policy_s": max(r["policy_s"] for r in rows),
        "rounded_resets": sum(r["rounded_channels"] > 0 for r in rows),
    }


def collect(root, workers, out):
    d.require(not out.exists() and not out.is_symlink(), "new forward receipt")
    d.verify(runtime=True)
    binding, sources, jobs = setup(root)
    rows = []
    started = time.monotonic()
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=mp.get_context("spawn"),
        initializer=init,
        initargs=(root, sources),
    ) as pool:
        for i, row in enumerate(pool.map(execute, jobs), 1):
            rows.append(row)
            if i % 40 == 0:
                print(f"Forward verification · {i}/{len(jobs)}", flush=True)
    seconds = time.monotonic() - started
    result = compare(root, binding["selected"], jobs, rows)
    d.require(not out.exists(), "receipt already published")
    logs.write(
        out,
        {
            "binding": binding,
            "seconds": seconds,
            "workers": workers,
            "summary": result,
            "rows": rows,
        },
    )
    return result


def audit(root, out, *, history=True):
    binding, _, jobs = setup(root, history=history)
    saved = logs.read(out)
    d.require(binding == saved["binding"], "forward sources and assessment")
    result = compare(root, binding["selected"], jobs, saved["rows"])
    d.require(saved["summary"] == result, "forward summary")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "audit"))
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=3)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--no-history", action="store_true", help="audit a source export without Git"
    )
    args = parser.parse_args()
    if args.action == "collect":
        result = collect(args.root, args.workers, args.out)
    else:
        result = audit(args.root, args.out, history=not args.no_history)
    print(result)
    if result["mismatches"]:
        raise SystemExit("Some forward histories differ. See the saved list.")


if __name__ == "__main__":
    main()
