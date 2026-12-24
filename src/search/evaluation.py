"""Bridge between the search and the trusted evaluator."""

import hashlib

import numpy as np

from evaluator import recording, sandbox
from evaluator import simulator as sim

from . import logs
from .monitor import Monitor, progress
from .repair.tracking import Diagnosis
from .resets import MatchedStarts

TIMEOUT = 5.0
ERRORS = ("policy_timeout", "policy_error", "invalid_action")


def evaluate(env, source, seed, *, diagnose=False, camera=False, entry=False):
    monitor = Monitor(env.spec.id)
    observer = Diagnosis(env.spec.id, camera=camera, entry=entry) if diagnose else None
    diagnostics = {}

    def observe(frame):
        monitor(frame)
        if observer:
            observer(frame)

    episode = sandbox.run_candidate(
        env,
        source,
        seed=seed,
        on_frame=observe,
        policy_timeout_s=TIMEOUT,
        diagnostics=diagnostics,
        phases=observer.phases if observer else None,
    )
    record = recording.record(
        episode, sim.metadata(env, False), sandbox.identifier(source), TIMEOUT
    )
    record["monitor"] = monitor.report()
    if observer:
        del observer.phases[len(episode.actions) :]  # exclude invalid or late actions
        record["driver"] = observer.phases
        record["diagnosis"], record["cost"] = observer.finish(episode.outcome, record["monitor"])
    record["fault"] = diagnostics
    record["capture"] = env.capture
    return record


def summarize(record):
    episode = record["episode"]
    outcome = episode["outcome"]
    actions = np.asarray(episode["actions"], dtype="<f4")
    feedback = {"outcome": outcome, "steps": len(actions), **record["monitor"]}
    if "diagnosis" in record:
        feedback["diagnosis"] = record["diagnosis"]
    if outcome in ERRORS:
        feedback["fault"] = record["fault"] or {"exception": episode["error_type"]}
    return {
        "seed": episode["seed"],
        **record.get("cost", {}),
        "rounded_channels": record["capture"]["rounded_channels"],
        "feedback": feedback,
        "progress": 0 if outcome in (*ERRORS, "success") else progress(record["monitor"]),
        "elapsed_s": episode["elapsed_s"],
        "policy_s": episode["policy_s"],
        "reset": logs.digest(
            [
                record["simulator"],
                episode["state_hashes"][0],
                episode["layout_hash"],
                episode["reset_sensor_hash"],
            ]
        ),
        "actions": hashlib.sha256(actions.tobytes()).hexdigest(),
    }


def run_trials(path, env, config, source, history, row, *, checkpoint=None):
    """Reuse completed trials after a restart. Never score a partial batch."""
    previous = {t["seed"]: t["reset"] for r in history for t in r["trials"]}
    started = path / "attempt.json"
    for seed in config.scenes:
        saved = path / f"{seed}.json"
        if saved.exists():
            data = logs.read(saved)
            if (
                data["policy"] != row["policy"]
                or data["episode"]["seed"] != seed
                or data["simulator"] != sim.metadata(env, False)
            ):
                raise ValueError(f"Inconsistent partial trial for scene {seed}")
        else:
            if started.exists() and logs.read(started)["seed"] == seed:
                # The process died inside an episode. Retrying for free would
                # change the simulator budget. Never rank the partial result.
                row.update(status="interrupted", diagnostic="Interrupted simulator attempt")
                row["simulator_calls"] += 1
                return
            logs.write(started, {"seed": seed})
            try:
                data = evaluate(
                    env,
                    source,
                    seed,
                    diagnose=bool(config.condition),
                    camera=getattr(config, "camera_clearance", False),
                    entry=getattr(config, "placement_entry", False),
                )
            except sandbox.SandboxUnavailable:
                # No program was started and no simulator call was made.
                logs.write(started, {"seed": None})
                raise
            logs.write(saved, data)
            # Callers checkpoint the complete batch after scoring it. Bound the
            # unrecorded active time inside long batches to the current trial.
            if checkpoint is not None and seed != config.scenes[-1]:
                checkpoint()
        trial = summarize(data)
        if seed in previous and previous[seed] != trial["reset"]:
            raise ValueError(f"Unmatched simulator or sensor reset for scene {seed}")
        row["trials"].append(trial)
        row["simulator_calls"] += 1
    trials = row["trials"]
    outcomes = [trial["feedback"]["outcome"] for trial in trials]
    row["successes"] = outcomes.count("success")
    row["progress"] = sum(t["progress"] for t in trials)
    row["behavior"] = logs.digest([(t["actions"], t["feedback"]["outcome"]) for t in trials])
    if "edit" in row:
        anchor = history[row["edit"]["anchor"] - 1]
        before = {t["seed"] for t in anchor["trials"] if t["feedback"]["outcome"] == "success"}
        after = {t["seed"] for t in trials if t["feedback"]["outcome"] == "success"}
        row["recovered"], row["lost"] = len(after - before), len(before - after)
    if all(outcome in ERRORS for outcome in outcomes):
        row.update(status="failed", diagnostic="All trials failed inside the policy")
    else:
        row["status"] = "evaluated"


def verify_elite(root, *, scene=None, video=None):
    """Check both the saved actions and a new isolated execution of the winner."""
    with logs.locked(root):
        config, state, _ = logs.load(root)
        elites = state["summary"]["elites"]
        if not elites:
            raise ValueError("No replayable elite in this run")
        if scene is not None and scene not in config.scenes:
            raise ValueError("Choose a recorded scene")
        if video and scene is None:
            raise ValueError("Choose one recorded scene for video")
        row = state["history"][elites[0] - 1]
        path = logs.folder(root, row["slot"])
        source = sandbox.load_source(path / "program.py")
        if sandbox.identifier(source) != row["policy"]:
            raise ValueError("The elite source changed")
        env = MatchedStarts(sim.make_env(config.task, False), root, replay=True)
        try:
            for trial in row["trials"]:
                seed = trial["seed"]
                if scene is not None and seed != scene:
                    continue
                saved, metadata = recording.read(
                    path / f"{seed}.json", expected_policy=row["policy"]
                )
                recording.replay(env, saved, metadata, video)
                repeated = evaluate(
                    env,
                    source,
                    seed,
                    diagnose=bool(config.condition),
                    camera=config.camera_clearance,
                    entry=config.placement_entry,
                )
                expected = logs.read(path / f"{seed}.json")
                for record in (repeated, expected):
                    if "cost" in record:
                        del record["cost"]["geometry_s"]
                    del (
                        record["episode"]["elapsed_s"],
                        record["episode"]["policy_s"],
                        record["capture"],
                    )
                if expected != repeated:
                    raise ValueError(f"Elite program diverged on scene {seed}")
                print(f"Verified elite {row['slot']} scene {seed}, {len(saved.actions)} actions")
        finally:
            env.close()
