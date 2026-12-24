"""Reconstruct scores and selections from archived episode journals without a simulator."""

from collections import Counter

from evaluator import sandbox
from search import engine, evaluation, logs, numeric, population, program, variation
from search.repair import rules

from . import analysis, config, records, runner


def _check(actual, expected, what):
    if actual != expected:
        raise ValueError(f"Audit mismatch in {what}")


def _trials(folder, task, policy, scenes, resets, counts, *, allow_partial=False):
    """Count native outcomes and commands from the episode files, including policy faults."""
    trials, milestones = [], Counter()
    interrupted = False
    if allow_partial:
        # A stopped attempt leaves a contiguous prefix and a marker for exactly
        # the next scene. Never let a saved prefix earn an archive or panel score.
        completed = [s for s in scenes if (folder / f"{s}.json").exists()]
        if len(completed) != len(scenes):
            _check(completed, list(scenes[: len(completed)]), f"{folder} trial prefix")
            _check(
                logs.read(folder / "attempt.json"),
                {"seed": scenes[len(completed)]},
                f"{folder} interrupted scene",
            )
            counts["unfinished_attempts"] += 1
            scenes, interrupted = completed, True
    for scene in scenes:
        path = folder / f"{scene}.json"
        data = logs.read(path)
        episode = data["episode"]
        _check(data["policy"], policy, f"{path} policy")
        _check((episode["task"], episode["seed"]), (task, scene), f"{path} reset")
        _check(data["success"], episode["outcome"] == "success", f"{path} native result")
        actions = len(episode["actions"])
        _check(len(episode["state_hashes"]), actions + 1, f"{path} state count")
        if "driver" in data:
            _check(len(data["driver"]), actions, f"{path} driver tags")
        trial = evaluation.summarize(data)
        _check(trial["reset"], resets.setdefault((task, scene), trial["reset"]), f"{path} reset")
        milestones.update(episode["milestones"].keys())
        trials.append(trial)
        counts["episodes"] += 1
        counts["actions"] += actions
        counts["state_hashes"] += actions + 1
        counts["successes"] += int(data["success"])
    if interrupted:
        return {
            "trials": trials,
            "successes": 0,
            "simulator_calls": len(trials) + 1,
            "status": "interrupted",
            "milestones": dict(milestones),
            "diagnostic": "Interrupted simulator attempt",
        }
    outcomes = [t["feedback"]["outcome"] for t in trials]
    return {
        "trials": trials,
        "successes": outcomes.count("success"),
        "simulator_calls": len(trials),
        "status": "failed" if all(o in evaluation.ERRORS for o in outcomes) else "evaluated",
        "progress": sum(t["progress"] for t in trials),
        "behavior": logs.digest([(t["actions"], t["feedback"]["outcome"]) for t in trials]),
        "milestones": dict(milestones),
    }


def _search(root, job, fingerprint, resets, counts, *, partial=False):
    cfg = job.config
    search = root / "searches" / job.key
    manifest = logs.read(search / "manifest.json")
    state = logs.read(search / "checkpoint.json")
    _check(manifest["code"], fingerprint, f"{job.key} implementation")
    _check(population.Config(**manifest["config"]), cfg, f"{job.key} design")
    _check(state["manifest"], logs.digest(manifest), f"{job.key} manifest")
    ticket = logs.read(root / "reservations" / (job.key + ".json"))
    _check(ticket, {"job": job.key, "manifest": state["manifest"]}, f"{job.key} reservation")
    history = state["history"]
    _check(len(history), cfg.slots, f"{job.key} slot count")
    turns = []
    for slot, row in enumerate(history, 1):
        path = logs.folder(search, slot)
        _check(row["slot"], slot, f"{path} slot")
        _check(row["artifacts"], logs.artifacts(path), f"{path} artifacts")
        request = logs.read(path / "request.json")
        response = logs.read(path / "response.json")
        _check(response["request"], logs.digest(request), f"{path} request")
        for field in ("slot", "parent", "operation", "edit"):
            _check(request.get(field), row.get(field), f"{path} {field}")
        if not cfg.variation:
            operation, parent, _ = population.select(cfg, history[: slot - 1])
            _check(row["operation"], operation, f"{path} scheduled operation")
            _check(row["parent"], parent["slot"] if parent else None, f"{path} scheduled parent")
        generation = response["generation"]
        if partial and not cfg.variation:
            # There is no full replay bundle for an interrupted study. Recreate
            # each request from its observed prefix instead.
            _check(
                engine._request(search, cfg, history[: slot - 1]),
                request,
                f"{path} regenerated request",
            )
        if not partial and (generation is None or row["status"] == "interrupted"):
            raise ValueError("A complete episode audit requires uninterrupted evidence")
        if row.get("edit") and row["operation"] == "mutate":
            edit = row["edit"]
            if edit["anchor"] != row["parent"] or not 1 <= edit["anchor"] < slot:
                raise ValueError(f"Invalid edit parent at {path}")
            parent = history[edit["anchor"] - 1]
            evidence = rules.review(parent["trials"])
            _check(edit["evidence"], evidence, f"{path} edit evidence")
            allowed = rules.allowed(cfg, evidence, slot, parent_successes=parent["successes"])
            _check(edit["allowed"], allowed, f"{path} edit permission")
        if cfg.peg_start:
            values = numeric.parameters(cfg, history[: slot - 1], row.get("edit"))
            _check(values, row["parameters"], f"{path} parameters")
            _check(numeric.proposal(values), generation, f"{path} proposal")
        if cfg.variation:
            _check(variation.proposal(cfg.variation, slot), (request, generation), f"{path} grid")
        if generation is None:
            _check(row["status"], "interrupted", f"{path} missing reply")
            _check(row["diagnostic"], "No durable model response", f"{path} missing reply")
            _check(
                (
                    row["usage"],
                    row["trials"],
                    row["simulator_calls"],
                    row["successes"],
                    row["progress"],
                ),
                (None, [], 0, 0, 0),
                f"{path} lost request",
            )
            _check((path / "program.py").exists(), False, f"{path} unavailable program")
            counts["missing_replies"] += 1
            continue
        expected_usage = {
            "input": generation["input_tokens"],
            "output": generation["output_tokens"],
        }
        _check(row["usage"], expected_usage, f"{path} token usage")
        if row["status"] in ("invalid", "duplicate"):
            _check((row["trials"], row["simulator_calls"], row["successes"]), ([], 0, 0), path)
        else:
            raw = sandbox.load_source(path / "program.py")
            policy = sandbox.identifier(raw)
            if partial and not cfg.variation:
                edit = row.get("edit")
                anchor = engine._anchor(search, history[edit["anchor"] - 1]) if edit else None
                allowed = edit.get("allowed") if edit else None
                checked = program.validate(
                    generation["source"],
                    anchor=anchor,
                    allowed=allowed,
                    single=bool(allowed) and cfg.prompt_profile in population.PATCH_PROFILES,
                )
                _check(checked.source, raw, f"{path} regenerated source")
            _check(policy, row["policy"], f"{path} source")
            interrupted = row["status"] == "interrupted"
            if interrupted:
                _check(row["diagnostic"], "Interrupted simulator attempt", f"{path} interrupted")
                _check(row["progress"], 0, f"{path} partial score")
            observed = _trials(
                path, cfg.task, policy, cfg.scenes, resets, counts, allow_partial=interrupted
            )
            for key, value in observed.items():
                if key != "milestones":
                    _check(row[key], value, f"{path} {key}")
        turns.append({**response, "decision": engine.decision(row)})
    _check(state["summary"], population.summary(cfg, history), f"{job.key} accounting")
    if not partial:
        transcript = logs.read(root / "transcripts" / (job.key + ".json"))
        _check(transcript, {"config": manifest["config"], "turns": turns}, f"{job.key} transcript")
    return state


def _panel(folder, task, candidate, scenes, resets, counts, *, partial=False):
    if candidate is None:
        return {
            "slot": None,
            "policy": None,
            "episodes": len(scenes),
            "simulator_calls": 0,
            "trials": [],
            "successes": 0,
            "status": "empty",
            "milestones": {},
            "rate": 0,
        }
    policy = candidate["policy"]
    observed = _trials(folder, task, policy, scenes, resets, counts, allow_partial=partial)
    return {
        "slot": candidate["slot"],
        "policy": policy,
        "episodes": len(scenes),
        **observed,
        "rate": observed["successes"] / len(scenes),
    }


def _rebuild(root, job, state, checkpoints, resets, counts, *, partial=False):
    """Independently rank all valid candidates. Only the first tie can win a checkpoint."""
    cfg = job.config
    history = state["history"]
    folder = root / "panels" / job.key
    curve = []
    selected, selected_at, best_score = None, None, -1

    def rank(row):
        arrivals = 0
        if cfg.rank_arrivals:
            arrivals = sum(
                "place" in trial["feedback"]["diagnosis"]["reached"] for trial in row["trials"]
            )
        return row["successes"], arrivals, row["progress"], -row["slot"]

    for checkpoint in checkpoints:
        prefix = history[:checkpoint]
        leader = max(
            (r for r in prefix if r["status"] == "evaluated"),
            key=rank,
            default=None,
        )
        panel = _panel(
            folder / str(checkpoint),
            cfg.task,
            leader,
            job.validation,
            resets,
            counts,
            partial=partial,
        )
        if leader and panel["successes"] > best_score:
            selected, selected_at, best_score = leader, checkpoint, panel["successes"]
        curve.append(
            {
                "checkpoint": checkpoint,
                "charged": checkpoint * len(cfg.scenes),
                "actual": sum(r["simulator_calls"] for r in prefix),
                "tokens": sum(sum(r["usage"].values()) for r in prefix if r["usage"]),
                "search_rate": leader["successes"] / len(cfg.scenes) if leader else 0,
                "validation": panel,
            }
        )
    research = _panel(
        folder / "research", cfg.task, selected, job.research, resets, counts, partial=partial
    )
    return analysis.metrics(
        root,
        job,
        state,
        {
            "key": job.key,
            "task": cfg.task,
            "method": job.method,
            "seed": cfg.seed,
            "curve": curve,
            "selected_at": selected_at,
            "research": research,
        },
    )


def audit(root, *, allow_interrupted=False):
    """Read-only check. Physics and sensor reconstruction require a separate replay."""
    manifest, result = records.results(root)
    records.conclusion(root, result)
    partial = not result["replayable"]
    if partial and not allow_interrupted:
        raise ValueError("A complete episode audit requires uninterrupted evidence")
    plan = config.build(manifest["spec"])
    _check(plan.summary(), manifest["plan"], "frozen plan")
    inputs = logs.read(root / "inputs.json")["transcripts"]
    _check(logs.digest(inputs), manifest["inputs"], "frozen input transcripts")
    config.check_tapes(plan, inputs)
    timing = logs.read(root / "timing.json")
    _check(timing["active_s"], result["active_s"], "active time")
    _check(timing.get("running", False), False, "unfinished timing session")
    _check(timing.get("partial", False), result.get("partial_time", False), "partial time")
    _check([job.key for job in plan.jobs], [job["key"] for job in result["jobs"]], "job order")
    counts = dict.fromkeys(("episodes", "actions", "state_hashes", "successes"), 0)
    if partial:
        if (root / "replay.json").exists() or (root / "transcripts").exists():
            raise ValueError("Interrupted studies cannot claim a complete replay bundle")
        counts.update(unfinished_attempts=0, missing_replies=0)
    resets, rebuilt = {}, []
    for job, saved in zip(plan.jobs, result["jobs"], strict=True):
        state = _search(root, job, manifest["code"]["search"], resets, counts, partial=partial)
        actual = _rebuild(
            root, job, state, plan.spec["checkpoints"], resets, counts, partial=partial
        )
        for key in actual:
            _check(actual[key], saved[key], f"{job.key} {key}")
        rebuilt.append(actual)
    _check(runner._outcomes(rebuilt), result["outcomes"], "panel outcomes")
    for key, value in analysis.aggregate(plan, rebuilt).items():
        _check(value, result[key], key)
    usage = result["usage"]
    if partial:
        _check(
            counts["unfinished_attempts"] + counts["missing_replies"],
            usage["interrupted"],
            "interrupted batches",
        )
        _check(counts["missing_replies"], usage["unknown_usage"], "lost responses")
        _check(bool(usage["interrupted"]), True, "interruption evidence")
    _check(counts["actions"], usage["steps"], "total actions")
    _check(
        counts["episodes"] + counts.get("unfinished_attempts", 0),
        sum(usage[k + "_calls"] for k in ("search", "validation", "research")),
        "total episodes",
    )
    return {
        "searches": len(rebuilt),
        "proposals": usage["proposals"],
        "charged": plan.budget["episodes"],
        **counts,
        "live_calls": usage["live_calls"],
    }
