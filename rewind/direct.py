"""Repeat the development grid in the sandbox without loading any saved actions into it.

This optional implementation audit is separate from movement selection and transfer.
"""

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

from . import deploy, forward, motion, run
from . import design as d

DEST = d.HERE / "direct.json"
_env = _programs = None


def init(root, programs):
    global _env, _programs
    _env = MatchedStarts(sim.make_env(sim.PEG, False), root / "screen", replay=True)
    _programs = programs


def execute(job):
    p, s, m = job
    ep = sandbox.run_candidate(_env, _programs[p, m], seed=s)
    return {
        "parent": p,
        "scene": s,
        "move": m,
        "digest": forward.identity(asdict(ep)),
        "steps": len(ep.actions),
        "outcome": ep.outcome,
        "policy_s": ep.policy_s,
        "rounded_channels": _env.capture["rounded_channels"],
    }


def setup(root, history):
    run.verify_stage(root, "screen", history=history)
    receipt, rows = run.verify_stage(root, "search", history=history)
    parents = logs.read(d.LOCK)["plan"]["parents"]
    programs = {}
    for p in sorted({r["parent"] for r in rows}):
        parent = parents[p - 1]
        programs[p, -1] = d.source(parent)
        for i, move in enumerate(motion.menu()):
            programs[p, i] = deploy.compile_candidate(parent, move)
    jobs = [(r["parent"], r["scene"], r["move"]) for r in rows]
    binding = {
        "selection": logs.digest(receipt),
        "programs": logs.digest(
            {f"{p}/{m}": sandbox.identifier(src) for (p, m), src in programs.items()}
        ),
        "code": {
            n: sha256((d.HERE / n).read_bytes()).hexdigest()
            for n in ("deploy.py", "direct.py", "forward.py")
        },
    }
    return binding, programs, jobs


def summary(root, jobs, rows):
    mismatches = []
    for job, row in zip(jobs, rows, strict=True):
        d.require(job == (row["parent"], row["scene"], row["move"]), "direct grid order")
        ref = logs.read(run.raw(root, "search", *job))["result"]["episode"]
        if (
            row["digest"] != forward.identity(ref)
            or row["steps"] != len(ref["actions"])
            or row["outcome"] != ref["outcome"]
        ):
            mismatches.append(list(job))
    return {
        "executions": len(rows),
        "commands": sum(r["steps"] for r in rows),
        "successes": sum(r["outcome"] == "success" for r in rows),
        "mismatches": mismatches,
        "max_policy_s": max(r["policy_s"] for r in rows),
        "rounded_resets": sum(r["rounded_channels"] > 0 for r in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "audit"))
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=3)
    parser.add_argument("--out", type=Path, default=DEST)
    parser.add_argument("--no-history", action="store_true", help="audit a source export")
    args = parser.parse_args()
    if args.action == "collect":
        d.require(not args.out.exists() and not args.out.is_symlink(), "new receipt path")
        d.verify(runtime=True)
    binding, programs, jobs = setup(args.root, args.action == "collect" or not args.no_history)
    if args.action == "collect":
        start = time.monotonic()
        rows = []
        with ProcessPoolExecutor(
            max_workers=args.workers,
            mp_context=mp.get_context("spawn"),
            initializer=init,
            initargs=(args.root, programs),
        ) as pool:
            for i, row in enumerate(pool.map(execute, jobs), 1):
                rows.append(row)
                if i % 33 == 0:
                    print(f"Direct · {i}/{len(jobs)}", flush=True)
        seconds = time.monotonic() - start
        result = summary(args.root, jobs, rows)
        d.require(not args.out.exists(), "direct receipt already published")
        logs.write(
            args.out,
            {
                "binding": binding,
                "seconds": seconds,
                "workers": args.workers,
                "summary": result,
                "rows": rows,
            },
        )
    else:
        saved = logs.read(args.out)
        d.require(saved["binding"] == binding, "direct audit binding")
        result = summary(args.root, jobs, saved["rows"])
        d.require(saved["summary"] == result, "direct audit summary")
    print(result)
    if result["mismatches"]:
        raise SystemExit("Some development histories differ. See the saved list.")


if __name__ == "__main__":
    main()
