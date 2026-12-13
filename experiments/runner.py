"""Run a serial, budgeted development matrix, then score isolated checkpoints."""

import json
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from evaluator import recording, sandbox
from evaluator import simulator as sim
from search import engine, evaluation, logs, population
from search.repair import rules
from search.resets import MatchedStarts

from . import config, records


def _prefix(cfg, peers):
    """Reuse the longest identical lineage within this task and repetition only."""
    best = []
    for turns in peers:
        prefix = []
        for turn in turns:
            decision = turn["decision"]
            edit = decision.get("edit")
            retry = (
                decision["operation"] == "repair" and prefix and "edit" in prefix[-1]["decision"]
            )
            if edit and not retry:
                allowed = rules.allowed(cfg, edit["evidence"], decision["slot"])
                if allowed != edit["allowed"]:
                    break
            if decision["slot"] > cfg.founders and (
                decision["status"] == "interrupted"
                or any(r["decision"]["status"] == "interrupted" for r in prefix)
            ):
                break
            prefix.append(turn)
        if len(prefix) > len(best):
            best = prefix
    # The engine checks each request digest before use and the resulting decision
    # after re-execution. A request can never fall back to a live sample on mismatch.
    return best or None


def _copy_starts(reference, destination, scenes):
    """Keep the original byte-level RGB rounding allowance across methods."""
    if reference.is_dir():
        destination.mkdir(exist_ok=True, parents=True)
        for seed in scenes:
            previous = reference / f"{seed}.bin"
            if not previous.exists():
                continue
            target = destination / previous.name
            if not target.exists():
                tmp = target.with_suffix(".tmp")
                shutil.copyfile(previous, tmp)
                tmp.replace(target)


def _check_resets(expected, task, trials):
    for trial in trials:
        key = (task, trial["seed"])
        if expected.setdefault(key, trial["reset"]) != trial["reset"]:
            raise ValueError(f"Unmatched reset for {task} scene {trial['seed']}")


def _open_search(root, job, tape, prefix):
    """Reserve each job once. Missing work must never silently become new paid work."""
    path = root / "searches" / job.key
    ticket = root / "reservations" / (job.key + ".json")
    if not path.exists():
        if ticket.exists():
            raise ValueError(f"Missing reserved search {job.key}. Restore its journal.")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            staging = Path(tmp) / "new"
            logs.create(staging, job.config, tape, shared_prefix=prefix)
            staging.rename(path)
    saved, state, saved_tape = logs.load(path)
    if saved != job.config or tape != saved_tape or logs.shared_founders(path) != (prefix or []):
        raise ValueError(f"Search inputs changed for {job.key}")
    reservation = {"job": job.key, "manifest": state["manifest"]}
    if ticket.exists():
        if logs.read(ticket) != reservation:
            raise ValueError(f"Search reservation changed for {job.key}")
    else:
        if state["history"] or (path / "slots").exists():
            raise ValueError(f"Missing reservation for a started search {job.key}")
        ticket.parent.mkdir(parents=True, exist_ok=True)
        logs.write(ticket, reservation)
    return path, state


def _searches(root, plan, tapes, stop):
    """No validation outcomes exist when this stage generates the next proposal."""
    states, peers, resets = {}, {}, {}
    for index, job in enumerate(plan.jobs):
        cfg = job.config
        limit = min(cfg.slots, stop - index * cfg.slots)
        if limit <= 0:
            break
        group = peers.setdefault((cfg.task, cfg.seed), [])
        prefix = _prefix(cfg, group) if plan.live else None
        tape = tapes[job.key]["turns"] if plan.recorded else None
        path, state = _open_search(root, job, tape, prefix)
        reference = root / "panels" / cfg.task / "starts"
        if len(state["history"]) < limit:
            _copy_starts(reference, path / "starts", cfg.scenes)
            print(f"Search {index + 1}/{len(plan.jobs)} {job.key}", flush=True)
            state = engine.advance(path, stop_after=limit)
        if len(state["history"]) < cfg.slots:
            break
        _copy_starts(path / "starts", reference, cfg.scenes)
        turns = []
        for row in state["history"]:
            _check_resets(resets, cfg.task, row["trials"])
            response = logs.read(logs.folder(path, row["slot"]) / "response.json")
            turns.append({**response, "decision": engine.decision(row)})
        group.append(turns)
        states[job.key] = state
    return states


def _panel(env, path, search, candidate, scenes):
    """Use the search's durable attempt markers, without returning data to the model."""
    result = {
        "slot": candidate["slot"] if candidate else None,
        "policy": candidate["policy"] if candidate else None,
        "episodes": len(scenes),
        "simulator_calls": 0,
        "trials": [],
        "successes": 0,
        "status": "empty",
        "milestones": {},
    }
    if candidate is not None:
        source = sandbox.load_source(logs.folder(search, candidate["slot"]) / "program.py")
        if sandbox.identifier(source) != candidate["policy"]:
            raise ValueError("Selected program changed")
        path.mkdir(exist_ok=True, parents=True)
        evaluation.run_trials(
            path, env, SimpleNamespace(scenes=scenes, condition=None), source, [], result
        )
        events = Counter()
        for trial in result["trials"]:
            record = logs.read(path / f"{trial['seed']}.json")
            events.update(record["episode"]["milestones"].keys())
        result["milestones"] = dict(events)
    result["rate"] = result["successes"] / len(scenes)
    return result


def _score(root, env, job, state, checkpoints):
    cfg = job.config
    search = root / "searches" / job.key
    path = root / "panels" / job.key
    rows = state["history"]
    curve = []
    for slot in checkpoints:
        prefix = rows[:slot]
        elites = population.archive(prefix, cfg.elite_size)
        best = rows[elites[0] - 1] if elites else None
        validation = _panel(env, path / str(slot), search, best, job.validation)
        cumulative = population.summary(cfg, prefix)
        curve.append(
            {
                "checkpoint": slot,
                "charged": cumulative["charged_scenes"],
                "actual": cumulative["simulator_calls"],
                "tokens": cumulative["input_tokens"] + cumulative["output_tokens"],
                "search_rate": best["successes"] / len(cfg.scenes) if best else 0,
                "validation": validation,
            }
        )
    # An empty archive cannot win a tie against a real program. Earlier slots
    # win remaining ties. The separate research panel never chooses the policy.
    available = [p for p in curve if p["validation"]["slot"] is not None]
    chosen = max(available, key=lambda p: p["validation"]["successes"], default=None)
    candidate = rows[chosen["validation"]["slot"] - 1] if chosen else None
    research = _panel(env, path / "research", search, candidate, job.research)
    return {
        "key": job.key,
        "task": cfg.task,
        "method": job.method,
        "seed": cfg.seed,
        "curve": curve,
        "selected_at": chosen["checkpoint"] if chosen else None,
        "research": research,
    }


def _outcomes(jobs):
    """Check policy selection and every scoring trial independent of timing and RGB rounding."""

    def panel_result(panel):
        return {
            **{key: panel[key] for key in ("slot", "policy", "status", "successes", "milestones")},
            "trials": [
                {key: t[key] for key in ("seed", "reset", "actions", "feedback")}
                for t in panel["trials"]
            ],
        }

    return logs.digest(
        {
            job["key"]: {
                "resets": job["resets"],
                "selected_at": job["selected_at"],
                "validation": [
                    (point["checkpoint"], panel_result(point["validation"]))
                    for point in job["curve"]
                ],
                "research": panel_result(job["research"]),
            }
            for job in jobs
        }
    )


def _bundle(root, plan, outcomes):
    """Write a self-contained no-key configuration using the actual saved responses."""
    paths = {}
    for job in plan.jobs:
        path = root / "transcripts" / (job.key + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            engine.export(root / "searches" / job.key, path)
        paths[job.key] = str(path.relative_to(root))
    replay = {
        **plan.spec,
        "mode": "recorded",
        "transcripts": paths,
        "replay": {
            "outcomes": outcomes,
            "frames": {
                str(path.relative_to(root)): records.file_hash(path)
                for path in sorted((root / "panels").glob("*/starts/*.bin"))
            },
        },
        "budget": {**plan.spec["budget"], "live_calls": 0, "completion_tokens": 0},
    }
    tmp = root / "replay.tmp"
    tmp.write_text(json.dumps(replay, indent=2) + "\n")
    tmp.replace(root / "replay.json")


def _scores(root, plan, states):
    from .analysis import metrics

    jobs = []
    resets = {}
    for task in sorted(plan.spec["tasks"]):
        (root / "panels" / task).mkdir(parents=True, exist_ok=True)
        env = MatchedStarts(sim.make_env(task, False), root / "panels" / task)
        try:
            for job in plan.jobs:
                if job.config.task != task:
                    continue
                print(f"Score {job.key}", flush=True)
                state = states[job.key]
                row = _score(root, env, job, state, plan.spec["checkpoints"])
                for panel in [p["validation"] for p in row["curve"]] + [row["research"]]:
                    _check_resets(resets, task, panel["trials"])
                jobs.append(metrics(root, job, state, row))
        finally:
            env.close()
    return jobs


def _check_boundaries(plan, live, stop):
    if plan.live != live:
        raise ValueError("Live experiments require --live. Omit it for recorded and local designs.")
    if stop is not None and not 1 <= stop <= plan.budget["proposals"]:
        raise ValueError("Choose a stop boundary within the total proposal budget")


def start(spec, root=None, *, live=False, stop_after=None):
    plan, tapes = config.read(spec)
    _check_boundaries(plan, live, stop_after)
    if root is None:
        root = records.REPO / "runs" / "experiments" / plan.spec["id"]
    records.create(root, plan, tapes, spec.parent)
    return root, advance(root, live=live, stop_after=stop_after)


def replay(root, key, scene, video=None):
    """Verify one scored research scene twice without changing the research record."""
    with logs.locked(root):
        _, result = records.results(root)
        job = next((j for j in result["jobs"] if j["key"] == key), None)
        if job is None:
            raise ValueError("Choose a task/seed/method listed in the experiment plan")
        panel = job["research"]
        if not any(t["seed"] == scene for t in panel["trials"]):
            raise ValueError("Choose a completed research scene from this job")
        search = root / "searches" / job["key"]
        source = sandbox.load_source(logs.folder(search, panel["slot"]) / "program.py")
        policy = sandbox.identifier(source)
        if policy != panel["policy"]:
            raise ValueError("Selection differs from the saved source")
        path = root / "panels" / job["key"] / "research" / f"{scene}.json"
        expected = logs.read(path)
        saved, meta = recording.read(path, expected_policy=policy)
        task = job["task"]
        env = MatchedStarts(sim.make_env(task, False), root / "panels" / task, replay=True)
        try:
            repeated = evaluation.evaluate(env, source, scene)
            for record in (expected, repeated):
                del record["episode"]["elapsed_s"], record["episode"]["policy_s"], record["capture"]
            if repeated != expected:
                raise ValueError("Selected program diverged from the saved trial")
            recording.replay(env, saved, meta, video)
        finally:
            env.close()
        return saved


def advance(root, *, live=False, stop_after=None):
    """Absolute stop across all jobs. A completed experiment is read-only."""
    from .analysis import aggregate

    with logs.locked(root):
        if (root / "results.json").exists():
            return records.results(root)[1]
        manifest, plan, tapes = records.inputs(root)
        _check_boundaries(plan, live, stop_after)
        stop = stop_after or plan.budget["proposals"]
        timing = root / "timing.json"
        active = logs.read(timing)["active_s"] if timing.exists() else 0
        start_time = time.perf_counter()
        try:
            states = _searches(root, plan, tapes, stop)
            if stop < plan.budget["proposals"]:
                return None

            jobs = _scores(root, plan, states)
            summary = aggregate(plan, jobs)
            outcomes = _outcomes(jobs)
            if "replay" in plan.spec and plan.spec["replay"]["outcomes"] != outcomes:
                raise ValueError(
                    "Replayed checkpoint or scoring outcomes differ from the original experiment"
                )
            replayable = not summary["usage"]["interrupted"]
            if replayable:
                _bundle(root, plan, outcomes)
        finally:
            active += time.perf_counter() - start_time
            logs.write(timing, {"active_s": active})
        if manifest["code"] != records.code():
            raise ValueError("Code changed during the experiment. Restore the original checkout.")
        result = {
            "manifest": logs.digest(manifest),
            "finished": records.now(),
            "active_s": active,
            "outcomes": outcomes,
            "evidence": records.evidence_hash(root),
            "replayable": replayable,
            "jobs": jobs,
            **summary,
        }
        logs.write(root / "results.json", result)
        return result
