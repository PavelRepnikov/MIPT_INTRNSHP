"""Bridge between the search and the trusted evaluator."""

import hashlib

import numpy as np

from evaluator import recording, sandbox
from evaluator import simulator as sim

from . import logs
from .monitor import Monitor, progress
from .resets import MatchedStarts

TIMEOUT = 5.0
ERRORS = ("policy_timeout", "policy_error", "invalid_action")


def evaluate(env, source, seed):
    monitor = Monitor(env.spec.id)
    diagnostics = {}
    episode = sandbox.run_candidate(
        env,
        source,
        seed=seed,
        on_frame=monitor,
        policy_timeout_s=TIMEOUT,
        diagnostics=diagnostics,
    )
    record = recording.record(
        episode, sim.metadata(env, False), sandbox.identifier(source), TIMEOUT
    )
    record["monitor"] = monitor.report()
    record["fault"] = diagnostics
    record["capture"] = env.capture
    return record


def summarize(record):
    episode = record["episode"]
    outcome = episode["outcome"]
    actions = np.asarray(episode["actions"], dtype="<f4")
    feedback = {"outcome": outcome, "steps": len(actions), **record["monitor"]}
    if outcome in ERRORS:
        feedback["fault"] = record["fault"] or {"exception": episode["error_type"]}
    return {
        "seed": episode["seed"],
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


def run_trials(path, env, config, source, history, row):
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
                data = evaluate(env, source, seed)
            except sandbox.SandboxUnavailable:
                # No program was started and no simulator call was made.
                logs.write(started, {"seed": None})
                raise
            logs.write(saved, data)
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
                repeated = evaluate(env, source, seed)
                expected = logs.read(path / f"{seed}.json")
                for record in (repeated, expected):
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
