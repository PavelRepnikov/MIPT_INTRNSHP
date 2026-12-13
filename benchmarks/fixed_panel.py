"""Evaluate prespecified, validated programs on one matched development panel."""

import copy
import time
from pathlib import Path
from types import SimpleNamespace

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from search.resets import MatchedStarts

from . import splits


def _missing(path, scenes, keep_missing):
    """Make an interrupted attempt durable before a later attempt can replace its marker."""
    record = path / "missing.json"
    missing = logs.read(record)["scenes"] if record.exists() else []
    attempt = path / "attempt.json"
    if attempt.exists():
        seed = logs.read(attempt)["seed"]
        if seed is not None and not (path / f"{seed}.json").exists() and seed not in missing:
            missing.append(seed)
    if missing and not keep_missing:
        raise ValueError(
            "Interrupted attempt. Resume with --keep-missing to charge it and skip its evaluation."
        )
    if len(set(missing)) != len(missing) or any(
        s not in scenes or (path / f"{s}.json").exists() for s in missing
    ):
        raise ValueError("Inconsistent missing trial record")
    accounted = [s for s in scenes if s in missing or (path / f"{s}.json").exists()]
    if accounted != list(scenes[: len(accounted)]):
        raise ValueError("A charged trial preceding a later result is missing from the journal")
    if missing:
        logs.write(record, {"scenes": missing})
    return missing


def _collect(root, task, scenes, programs, *, keep_missing=False, checkpoint=None):
    cells, resets, duplicates = {}, {}, {}
    env = MatchedStarts(sim.make_env(task, False), root)
    try:
        for key, source in programs.items():
            path = root / key
            path.mkdir(parents=True, exist_ok=True)
            missing = _missing(path, scenes, keep_missing)
            cfg = SimpleNamespace(scenes=[s for s in scenes if s not in missing], condition=None)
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
                identity = (row["policy"], trial["seed"])
                behavior = (
                    trial["actions"],
                    trial["feedback"]["outcome"],
                    trial["feedback"]["steps"],
                )
                if duplicates.setdefault(identity, behavior) != behavior:
                    raise ValueError(f"Repeated program diverged in {key}")
            solved = [t["seed"] for t in row["trials"] if t["feedback"]["outcome"] == "success"]
            cell = {
                "policy": row["policy"],
                "episodes": row["simulator_calls"] + len(missing),
                **({"missing": missing} if missing else {}),
                "solved": solved,
                "actions": sum(t["feedback"]["steps"] for t in row["trials"]),
                "behavior": row["behavior"],
            }
            cells[key] = cell
            if checkpoint:
                checkpoint()
            note = f" ({len(missing)} missing)" if missing else ""
            print(f"{key} solved {len(solved)}/{row['simulator_calls']}{note}", flush=True)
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
                p.name in ("design.json", "timing.json", "attempt.json", "missing.json")
                or (p.suffix in (".json", ".bin") and p.stem.isdigit())
            )
        }
    )


def _summarize(spec, cells, contrasts):
    missing = [
        {"program": key, "scene": scene}
        for key, cell in cells.items()
        for scene in cell.get("missing", [])
    ]
    result = {"design": logs.digest(spec), "cells": cells}
    if not missing:
        return {**result, "contrasts": contrasts(cells)}
    partial = {
        "charged": spec["episode_cap"],
        "completed": spec["episode_cap"] - len(missing),
        "missing": missing,
    }
    if len(missing) == 1:
        # With multiple missing trials neither extreme need bound a contrast.
        filled = copy.deepcopy(cells)
        filled[missing[0]["program"]]["solved"].append(missing[0]["scene"])
        partial["as_failure"] = contrasts(cells)
        partial["as_success"] = contrasts(filled)
    return {**result, "contrasts": None, "incomplete": partial}


def run(root, spec, programs, contrasts, *, implementation, resume=False, keep_missing=False):
    if keep_missing and not resume:
        raise ValueError("--keep-missing requires --resume")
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
        prior = logs.read(timing) if timing.exists() else {}
        active = prior.get("active_s", 0)
        partial_time = prior.get("partial", False) or prior.get("running", False)

        def checkpoint(running=True):
            elapsed = active + (time.perf_counter() - start)
            logs.write(timing, {"active_s": elapsed, "running": running, "partial": partial_time})
            return elapsed

        checkpoint()
        try:
            cells = _collect(
                root,
                spec["task"],
                scenes,
                programs,
                keep_missing=keep_missing,
                checkpoint=checkpoint,
            )
            if sum(c["episodes"] for c in cells.values()) != spec["episode_cap"]:
                raise ValueError("Incomplete panel")
            result = _summarize(spec, cells, contrasts)
        finally:
            elapsed = checkpoint(running=False)
        logs.write(
            path,
            {
                "results": result,
                "session_s": elapsed,
                "partial_time": partial_time,
                "evidence": _evidence(root),
            },
        )
        return result
