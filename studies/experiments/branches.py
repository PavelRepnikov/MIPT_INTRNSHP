"""Freeze and evaluate matched edits from independent phase-only searches."""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from benchmarks import deepseek
from evaluator import sandbox
from evaluator import simulator as sim
from search import evaluation, logs, model, population, program
from search.resets import MatchedStarts

from . import audit, branch_stats, config, parents, records


def _cost(design, n):
    calls = 2 * design["children"] * n
    return {
        "episodes": (n + calls) * len(design["scenes"]),
        "live_calls": calls,
        "completion_tokens": calls * design["collection"].get("max_tokens", 4096),
    }


def plan(design):
    config._fields(
        design,
        ("schema", "collection", "hypothesis", "children", "scenes", "seed", "budget"),
        ("min_unique_per_group",),
    )
    if config._number(design["schema"], "schema") != 1:
        raise ValueError("Expected paired edit schema 1")
    if not isinstance(design["hypothesis"], str) or not design["hypothesis"].strip():
        raise ValueError("Describe the paired edit hypothesis")
    config._number(design["children"], "children")
    config._number(design["seed"], "seed", 0)
    scenes = config._list(design["scenes"], "scenes")
    sample = config.build(design["collection"])
    if not sample.live or sample.spec["methods"] != ["phase"] or len(sample.spec["tasks"]) != 1:
        raise ValueError("Expected a single-task live phase-only collection design")
    minimum = config._number(design.get("min_unique_per_group", 0), "min_unique_per_group", 0)
    if 2 * minimum > len(sample.jobs):
        raise ValueError("The sampling budget cannot supply the specified minimum per group")
    task = sample.jobs[0].config.task
    panels = sample.spec["tasks"][task]
    # Check all four sets jointly, including board identities for the procedural task.
    config._scenes(task, {**panels, "research": panels["research"] + scenes}, False)
    reserve = _cost(design, len(sample.jobs))
    config._fields(design["budget"], reserve)
    for name, count in reserve.items():
        if count > config._number(design["budget"][name], name, 0):
            raise ValueError(f"{name} budget exceeded for paired edits, need {count}")
    return {
        "task": task,
        "parent_ceiling": len(sample.jobs),
        "min_unique_per_group": minimum,
        "children_per_phase": design["children"],
        "scenes": scenes,
        "collection": {k: sample.budget[k] for k in reserve},
        "branches": reserve,
        "combined": {k: sample.budget[k] + v for k, v in reserve.items()},
    }


def read(spec):
    design = json.loads(spec.read_text(), object_pairs_hook=config._unique)
    if not isinstance(design, dict) or not isinstance(design.get("collection"), str):
        raise TypeError("Specify the collection design filename")
    design["collection"] = config.read(spec.parent / design["collection"])[0].spec
    return design


def _order(design, cohort):
    result = []
    limit = design["collection"].get("max_prompt_bytes")
    for item in cohort["searches"]:
        if not (first := item["first"]):
            continue
        block = cohort["evidence"][first["evidence"]]
        if (
            logs.digest(block) != first["evidence"]
            or sandbox.identifier(block["source"].encode()) != first["policy"]
            or block["review"]["phase"] != "place"
            or block["review"]["redirect"] != first["flagged"]
        ):
            raise ValueError("Invalid parent evidence")
        if limit and any(len(json.dumps(p).encode()) > limit for p in block["prompts"].values()):
            raise ValueError("A branch prompt exceeds the byte limit")
        arms = list(branch_stats.PHASES) * design["children"]
        random.Random(f"branches/{design['seed']}/{item['job']}").shuffle(arms)
        result.extend({"job": item["job"], "evidence": first["evidence"], "phase": p} for p in arms)
    return result


def _sufficient(frozen):
    groups = frozen["cohort"]["summary"]["first_eligible"]
    minimum = frozen["design"].get("min_unique_per_group", 0)
    return min(groups["unique_flagged"], groups["unique_unflagged"]) >= minimum


def freeze(design, sample, root, reference=None):
    """Make all evidence and prompts immutable before asking for any child."""
    budget = plan(design)
    manifest, _ = records.results(sample)
    if manifest["spec"] != design["collection"]:
        raise ValueError("Collection differs from the planned sampling procedure")
    cohort = parents.collect(sample, budget["task"])
    if reference and logs.read(reference) != cohort:
        raise ValueError("The sampled parents differ from the frozen cohort")
    order = _order(design, cohort)
    n = sum(bool(s["first"]) for s in cohort["searches"])
    design_record = {
        "created": records.now(),
        "code": records.code(),
        "revision": records._git("rev-parse", "HEAD"),
        "design": design,
        "cohort": cohort,
        "order": order,
        "budget": _cost(design, n),
    }
    root.mkdir(exist_ok=False, parents=True)
    logs.write(root / "design.json", design_record)
    logs.write(root / "inputs.json", {"design": logs.digest(design_record), "responses": []})
    return {
        "parents": cohort["summary"],
        "branches": design_record["budget"],
        "minimum_met": _sufficient(design_record),
    }


def _inputs(root):
    """Lock unfinished work to its code. Finished studies are audited from the raw records."""
    frozen = logs.read(root / "design.json")
    state = logs.read(root / "inputs.json")
    if state["design"] != logs.digest(frozen) or (
        not (root / "results.json").exists() and frozen["code"] != records.code()
    ):
        raise ValueError("Paired edit design or code changed")
    plan(frozen["design"])
    if frozen["order"] != _order(frozen["design"], frozen["cohort"]) or len(
        state["responses"]
    ) > len(frozen["order"]):
        raise ValueError("Branch schedule differs from the frozen design")
    return frozen, state


def _generate(root, frozen, state, limit, timer):
    replies = state["responses"]
    while len(replies) < limit:
        turn = frozen["order"][len(replies)]
        evidence = frozen["cohort"]["evidence"][turn["evidence"]]
        deepseek.token()
        # Persist an unknown reply BEFORE billing. A hard stop never triggers a resend.
        replies.append(None)
        logs.write(root / "inputs.json", state)
        try:
            replies[-1] = model.propose(evidence["prompts"][turn["phase"]])
        except Exception as exc:  # noqa: BLE001 - suppress provider details and credentials
            raise RuntimeError(
                f"Branch request failed ({type(exc).__name__}). Resume skips the lost request."
            ) from None
        logs.write(root / "inputs.json", state)
        timer.checkpoint()


def _programs(frozen, state):
    """The anchor stays fixed. Duplicate checks are local to the same parent search."""
    sample = config.build(frozen["design"]["collection"])
    patches = sample.jobs[0].config.prompt_profile in population.PATCH_PROFILES
    children = defaultdict(list)
    for turn, reply in zip(frozen["order"], state["responses"], strict=True):
        children[turn["job"]].append((turn["phase"], reply))
    for item in frozen["cohort"]["searches"]:
        if not (first := item["first"]):
            continue
        anchor = frozen["cohort"]["evidence"][first["evidence"]]["source"].encode()
        candidates = [("parent", "ready", anchor)]
        seen = set()
        for phase, reply in children[item["job"]]:
            if reply is None:
                candidates.append((phase, "interrupted", None))
                continue
            try:
                if reply["finish_reason"] != "stop":
                    raise ValueError("Truncated reply")
                checked = program.validate(
                    reply["source"], anchor=anchor, allowed=phase, single=patches
                )
            except ValueError:
                candidates.append((phase, "invalid", None))
                continue
            if checked.identity in seen:
                candidates.append((phase, "duplicate", None))
            else:
                seen.add(checked.identity)
                candidates.append((phase, "ready", checked.source))
        yield item, candidates


def _score(root, task, scenes, groups, timer):
    base = root / "panels"
    base.mkdir(exist_ok=True)
    env = MatchedStarts(sim.make_env(task, False), base)
    try:
        for i, (_, candidates) in enumerate(groups):
            for j, (_, _, source) in enumerate(candidates):
                if source is None:
                    continue
                path = base / str(i) / str(j)
                path.mkdir(exist_ok=True, parents=True)
                row = {
                    "policy": sandbox.identifier(source),
                    "trials": [],
                    "simulator_calls": 0,
                    "successes": 0,
                }
                evaluation.run_trials(
                    path,
                    env,
                    SimpleNamespace(scenes=scenes, condition=None),
                    source,
                    [],
                    row,
                    checkpoint=timer.checkpoint,
                )
                timer.checkpoint()
    finally:
        env.close()


def _candidate(path, phase, status, source, task, scenes, resets, counts):
    """Derive scores from journals, including the zero credit for partial batches."""
    row = {"phase": phase, "status": status, "policy": None, "solved": [], "attempted": 0}
    if not source:
        if path.exists():
            raise ValueError("Unexpected trials for an unusable proposal")
        return row
    row["policy"] = sandbox.identifier(source)
    existing = [s for s in scenes if (path / f"{s}.json").exists()]
    missing = len(existing) < len(scenes)
    if existing != scenes[: len(existing)] or (
        missing and logs.read(path / "attempt.json")["seed"] != scenes[len(existing)]
    ):
        raise ValueError("Missing or out-of-order scoring evidence")
    row["attempted"] = len(existing) + int(missing)
    observed = audit._trials(path, task, row["policy"], existing, resets, counts)
    row["status"] = "interrupted" if missing else observed["status"]
    if not missing:
        row["solved"] = [
            t["seed"] for t in observed["trials"] if t["feedback"]["outcome"] == "success"
        ]
    return row


def _results(root, frozen, state):
    cohort = frozen["cohort"]
    scenes = frozen["design"]["scenes"]
    task = cohort["summary"]["task"]
    counts = dict.fromkeys(("episodes", "actions", "state_hashes", "successes"), 0)
    resets, rows, estimates = {}, [], []
    for i, (selection, candidates) in enumerate(_programs(frozen, state)):
        group = [
            _candidate(root / "panels" / str(i) / str(j), *entry, task, scenes, resets, counts)
            for j, entry in enumerate(candidates)
        ]
        estimates.append(branch_stats.per_parent(selection, group, scenes))
        rows.extend({"job": selection["job"], "index": j, **r} for j, r in enumerate(group))
    replies = state["responses"]
    usage = {
        "charged": len(rows) * len(scenes),
        "attempted": sum(r["attempted"] for r in rows),
        **counts,
        "statuses": dict(Counter(r["status"] for r in rows)),
        "live_calls": len(replies),
        "unknown_usage": replies.count(None),
        **{k: sum(r[k] for r in replies if r) for k in ("input_tokens", "output_tokens")},
    }
    if (
        usage["charged"] != frozen["budget"]["episodes"]
        or usage["live_calls"] != frozen["budget"]["live_calls"]
    ):
        raise ValueError("Incomplete paired edit schedule")
    return {
        "collection": cohort["summary"],
        "usage": usage,
        "parents": estimates,
        "candidates": rows,
        "interrupted": bool(usage["statuses"].get("interrupted")),
        "estimates": None
        if usage["statuses"].get("interrupted")
        else branch_stats.summarize(estimates),
        "timing": logs.read(root / "timing.json"),
    }


def _verified(root):
    frozen, state = _inputs(root)
    saved = logs.read(root / "results.json")
    if saved["evidence"] != records.evidence_hash(root):
        raise ValueError("Paired edit evidence changed")
    if saved["results"] != _results(root, frozen, state):
        raise ValueError("Paired edit analysis differs from the journals")
    return saved["results"]


def advance(root, *, live=False, stop_after=None):
    if not live:
        raise ValueError("Starting or resuming paired edits requires --live")
    with logs.locked(root):
        if (root / "results.json").exists():
            return _verified(root)
        frozen, state = _inputs(root)
        if not _sufficient(frozen):
            raise ValueError(
                "Frozen cohort falls below min_unique_per_group. No paired requests sent."
            )
        total = len(frozen["order"])
        if stop_after is not None and not 1 <= stop_after <= total:
            raise ValueError("Stop after a positive number of child requests within the budget")
        with records.ActiveTimer(root) as timer:
            _generate(root, frozen, state, stop_after or total, timer)
            if stop_after is not None and stop_after < total:
                return None
            if total:
                groups = list(_programs(frozen, state))
                _score(
                    root,
                    frozen["cohort"]["summary"]["task"],
                    frozen["design"]["scenes"],
                    groups,
                    timer,
                )
        results = _results(root, frozen, state)
        if frozen["code"] != records.code():
            raise ValueError("Code changed during paired edits")
        logs.write(
            root / "results.json", {"results": results, "evidence": records.evidence_hash(root)}
        )
        return results


def register(commands):
    branch = commands.add_parser("branches", help="plan and run paired grasp and placement edits")
    actions = branch.add_subparsers(dest="action", required=True)
    actions.add_parser("plan").add_argument("spec", type=Path)
    freeze_cmd = actions.add_parser("freeze")
    freeze_cmd.add_argument("spec", type=Path)
    freeze_cmd.add_argument("sample", type=Path, help="completed phase-only collection")
    freeze_cmd.add_argument(
        "--output", type=Path, required=True, help="new directory for the frozen branches"
    )
    freeze_cmd.add_argument("--reference", type=Path, help="require this exact parent cohort")
    run = actions.add_parser("run")
    run.add_argument("--live", action="store_true", help="allow billed branch calls")
    run.add_argument("--stop-after", type=int, help="absolute child request count before pausing")
    for item in (run, actions.add_parser("verify")):
        item.add_argument("root", type=Path)


def dispatch(args):
    match args.action:
        case "plan":
            output = plan(read(args.spec))
        case "freeze":
            output = freeze(read(args.spec), args.sample, args.output, args.reference)
        case "run" | "verify":
            if args.action == "verify":
                with logs.locked(args.root):
                    result = _verified(args.root)
            else:
                result = advance(args.root, live=args.live, stop_after=args.stop_after)
            if result is None:
                print("Paused", args.root)
                return
            output = {k: v for k, v in result.items() if k not in ("parents", "candidates")}
    print(json.dumps(output, indent=2))
