"""Evaluate prespecified, validated programs on one matched development panel."""

import time
from pathlib import Path
from types import SimpleNamespace

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from search.resets import MatchedStarts

from . import splits


def _collect(root, task, scenes, programs):
    cfg = SimpleNamespace(scenes=scenes, condition=None)
    cells, resets, duplicates = {}, {}, {}
    env = MatchedStarts(sim.make_env(task, False), root)
    try:
        for key, source in programs.items():
            path = root / key
            path.mkdir(parents=True, exist_ok=True)
            row = {
                "policy": sandbox.identifier(source),
                "trials": [],
                "simulator_calls": 0,
                "successes": 0,
            }
            evaluation.run_trials(path, env, cfg, source, [], row)
            if row["status"] == "interrupted":
                raise ValueError(
                    f"Interrupted attempt in {key}. An automatic retry would exceed the design."
                )
            for trial in row["trials"]:
                if resets.setdefault(trial["seed"], trial["reset"]) != trial["reset"]:
                    raise ValueError(f"Reset mismatch in {key}")
            solved = [t["seed"] for t in row["trials"] if t["feedback"]["outcome"] == "success"]
            cell = {
                "policy": row["policy"],
                "episodes": row["simulator_calls"],
                "solved": solved,
                "actions": sum(t["feedback"]["steps"] for t in row["trials"]),
                "behavior": row["behavior"],
            }
            if duplicates.setdefault(row["policy"], cell) != cell:
                raise ValueError(f"Repeated program diverged in {key}")
            cells[key] = cell
            print(f"{key} solved {len(solved)}/{row['simulator_calls']}", flush=True)
    finally:
        env.close()
    return cells


def _evidence(root):
    return logs.digest(
        {
            str(p.relative_to(root)): records.file_hash(p)
            for p in root.rglob("*")
            if p.is_file()
            and (
                p.name in ("design.json", "timing.json", "attempt.json")
                or (p.suffix in (".json", ".bin") and p.stem.isdigit())
            )
        }
    )


def run(root, spec, programs, contrasts, *, implementation, resume=False):
    scenes = spec["development_scenes"]
    if (
        not scenes
        or not programs
        or any(Path(k).is_absolute() or ".." in Path(k).parts for k in programs)
        or len(scenes) != len(set(scenes))
        or any(type(s) is not int or not 0 <= s < splits.DEVELOPMENT_END for s in scenes)
        or spec["episode_cap"] != len(scenes) * len(programs)
        or spec["model_calls"] != 0
    ):
        raise ValueError("Expected a complete, unbilled development panel")
    identity = {
        "design": spec,
        "programs": {k: sandbox.identifier(p) for k, p in programs.items()},
        "code": records.code(),
        "audit": records.file_hash(Path(implementation)),
        "panel": records.file_hash(Path(__file__)),
    }
    if not resume:
        root.mkdir(exist_ok=False, parents=True)
        logs.write(root / "design.json", identity)
    with logs.locked(root):
        if logs.read(root / "design.json") != identity:
            raise ValueError("The ablation design or code changed")
        path = root / "results.json"
        if path.exists():
            saved = logs.read(path)
            if saved["evidence"] != _evidence(root):
                raise ValueError("Saved trials changed")
            return saved["results"]
        start = time.perf_counter()
        timing = root / "timing.json"
        active = logs.read(timing)["active_s"] if timing.exists() else 0
        try:
            cells = _collect(root, spec["task"], scenes, programs)
            if sum(c["episodes"] for c in cells.values()) != spec["episode_cap"]:
                raise ValueError("Incomplete panel")
            result = {"design": logs.digest(spec), "cells": cells, "contrasts": contrasts(cells)}
        finally:
            active += time.perf_counter() - start
            logs.write(timing, {"active_s": active})
        logs.write(path, {"results": result, "session_s": active, "evidence": _evidence(root)})
        return result
