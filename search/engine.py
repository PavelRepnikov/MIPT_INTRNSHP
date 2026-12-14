"""One proposal per budget slot. Only the isolated worker executes a proposal."""

import json
import time

from benchmarks import deepseek
from evaluator import sandbox
from evaluator import simulator as sim

from . import evaluation, logs, model, numeric, population, program, variation
from .repair import rules
from .resets import MatchedStarts


def _anchor(root, row):
    source = sandbox.load_source(logs.folder(root, row["slot"]) / "program.py")
    if sandbox.identifier(source) != row["policy"]:
        raise ValueError("The reference program changed")
    return source


def _request(root, config, history):
    operation, parent, instruction = population.select(config, history)
    parent_id, content = None, None
    edit = None
    retry = None
    rejected = ""
    if parent is not None:
        parent_id = parent["slot"]
        if config.condition and operation == "repair" and "edit" in parent:
            # A rejected rewrite must never become the new immutable source.
            retry = parent["edit"]
            rejected = parent["diagnostic"]
            if parent["trials"]:
                fault = parent["trials"][0]["feedback"]
                rejected += f" {fault['outcome']} {fault.get('fault', {})}"
            parent = history[parent["edit"]["anchor"] - 1]
        if config.condition and parent["status"] in ("evaluated", "failed"):
            evidence = rules.review(parent["trials"])
            edit = {
                "anchor": parent["slot"],
                "evidence": evidence,
                "allowed": (
                    retry["allowed"]
                    if retry is not None
                    else rules.allowed(
                        config, evidence, len(history) + 1, parent_successes=parent["successes"]
                    )
                ),
            }
            content = program.definitions(_anchor(root, parent)).decode()
        else:
            previous = logs.read(logs.folder(root, parent_id) / "response.json")
            content = previous["generation"]["source"]
    if config.peg_start:
        body = numeric.parameters(config, history, edit)
    else:
        body = model.request(
            config.task,
            config.max_tokens,
            parent=parent,
            content=content,
            instruction=instruction,
            edit=edit,
            rejected=rejected,
            repair=bool(config.condition),
            camera_clearance=config.camera_clearance,
            placement_entry=config.placement_entry,
            prompt_profile=config.prompt_profile,
        )
    request = {"slot": len(history) + 1, "operation": operation, "parent": parent_id, "body": body}
    if edit:
        request["edit"] = edit
    if config.max_prompt_bytes and len(json.dumps(body).encode()) > config.max_prompt_bytes:
        raise ValueError(f"Request in slot {request['slot']} exceeds the prompt byte limit")
    return request


def _response(path, request, recorded):
    """Journal intent before contacting DeepSeek. A lost reply is never re-billed."""
    ask, answer = path / "request.json", path / "response.json"
    fingerprint = logs.digest(request)
    if recorded is not None and recorded["request"] != fingerprint:
        raise ValueError(f"Recorded request mismatch in slot {request['slot']}")
    if ask.exists():
        if logs.read(ask) != request:
            raise ValueError("Partial request differs from the deterministic next edit")
        if answer.exists():
            saved = logs.read(answer)
            if saved["request"] != fingerprint:
                raise ValueError("Response belongs to another request")
            return saved["generation"]
        # A previous process may have paid for this request. Offline playback
        # can safely recover from a local recording.
        result = None if recorded is None else recorded["generation"]
    else:
        if recorded is None:
            deepseek.token()  # fail before reserving a slot if no key is configured
        logs.write(ask, request)
        if recorded is None:
            try:
                result = model.propose(request["body"])
            except Exception as exc:  # noqa: BLE001 - never include provider bodies or secrets
                raise RuntimeError(
                    f"DeepSeek request failed ({type(exc).__name__}). "
                    "Resume will charge this interrupted slot without resending it."
                ) from None
        else:
            result = recorded["generation"]
    logs.write(answer, {"request": fingerprint, "generation": result})
    return result


def _prepare(path, request, generation, history, *, patches=False):
    row = {
        "slot": request["slot"],
        "operation": request["operation"],
        "parent": request["parent"],
        "usage": None,
        "diagnostic": "",
        "simulator_calls": 0,
        "trials": [],
        "successes": 0,
        "progress": 0,
    }
    edit = request.get("edit")
    if edit:
        row["edit"] = edit
    if generation is None:
        row.update(status="interrupted", diagnostic="No durable model response")
        return row, None
    row["usage"] = {"input": generation["input_tokens"], "output": generation["output_tokens"]}
    row["generation_s"] = generation["seconds"]
    anchor = _anchor(path.parents[1], history[edit["anchor"] - 1]) if edit else None
    try:
        if generation["finish_reason"] != "stop":
            raise ValueError("Incomplete completion. Return a shorter complete program.")
        checked = program.validate(
            generation["source"],
            anchor=anchor,
            allowed=edit["allowed"] if edit else None,
            single=patches and bool(edit and edit["allowed"]),
        )
        source, identity = checked.source, checked.identity
        if edit:
            row["changed"] = checked.changed
    except ValueError as exc:
        row.update(status="invalid", diagnostic=str(exc)[:180])
        return row, None
    row["identity"] = identity
    row["policy"] = sandbox.identifier(source)
    for earlier in history:
        if earlier.get("identity") == identity and earlier["status"] != "interrupted":
            row.update(status="duplicate", diagnostic=f"Equivalent to slot {earlier['slot']}")
            return row, None
    # Always rebuild from the saved model response and trusted driver after a restart.
    pending = path / "program.tmp"
    pending.write_bytes(source)
    pending.replace(path / "program.py")
    return row, source


def decision(row):
    """Deterministic evidence for offline reproduction, excluding wall time."""
    diagnostics = {}
    if any("ik_calls" in trial for trial in row["trials"]):
        diagnostics["ik_calls"] = [trial["ik_calls"] for trial in row["trials"]]
    return {
        **diagnostics,
        **{
            key: row[key]
            for key in ("edit", "changed", "recovered", "lost", "parameters")
            if key in row
        },
        "slot": row["slot"],
        "parent": row["parent"],
        "operation": row["operation"],
        "status": row["status"],
        "policy": row.get("policy"),
        "successes": row["successes"],
        "progress": row["progress"],
        "behavior": row.get("behavior"),
        "trials": [t["feedback"] for t in row["trials"]],
    }


def export(root, output):
    """Save a portable transcript, without raw private episode diagnostics."""
    if output.exists():
        raise FileExistsError(output)
    with logs.locked(root):
        config, state, _ = logs.load(root)
        if len(state["history"]) != config.slots:
            raise ValueError("Finish the search before exporting it")
        turns = []
        for row in state["history"]:
            if row["status"] == "interrupted":
                raise ValueError("Cannot reproduce an interrupted slot")
            response = logs.read(logs.folder(root, row["slot"]) / "response.json")
            turns.append({**response, "decision": decision(row)})
        settings = logs.read(root / "manifest.json")["config"]
        logs.write(output, {"config": settings, "turns": turns})


def advance(root, *, stop_after=None, on_checkpoint=None):
    """Run up to an absolute slot boundary. Re-opening a finished run is a no-op."""
    with logs.locked(root):
        config, state, tape = logs.load(root)
        founders = logs.shared_founders(root)
        limit = config.slots if stop_after is None else stop_after
        if not 1 <= limit <= config.slots:
            raise ValueError("Choose a stop boundary within the original slot budget")
        history = state["history"]
        env = None
        started = time.perf_counter()
        elapsed = state["elapsed_s"]
        try:
            while len(history) < limit:
                before = time.perf_counter()
                local = None
                if config.variation:
                    request, proposal = variation.proposal(config.variation, len(history) + 1)
                    local = {"request": logs.digest(request), "generation": proposal}
                else:
                    request = _request(root, config, history)
                    if config.peg_start:
                        local = {
                            "request": logs.digest(request),
                            "generation": numeric.proposal(request["body"]),
                        }
                slot = request["slot"]
                path = logs.folder(root, slot)
                path.mkdir(exist_ok=True, parents=True)
                # Lost simulator attempts consume their slot and end the common
                # history. Independent founder requests are still identical.
                shared = slot <= len(founders) and (
                    slot <= config.founders
                    or not any(r["status"] == "interrupted" for r in history)
                )
                recorded = founders[slot - 1] if shared else local
                if tape is not None:
                    recorded = tape[slot - 1]
                generation = _response(path, request, recorded)
                if local is not None and generation != local["generation"]:
                    raise ValueError("Local proposal differs from its fixed design")
                row, source = _prepare(
                    path,
                    request,
                    generation,
                    history,
                    patches=config.prompt_profile in population.PATCH_PROFILES,
                )
                if config.peg_start:
                    row["parameters"] = request["body"]
                if config.condition:
                    row["origin"] = "transcript" if tape else "shared" if shared else "live"
                    if local is not None:
                        row["origin"] = "local"
                if source is not None:
                    if env is None:
                        env = MatchedStarts(sim.make_env(config.task, False), root)
                    evaluation.run_trials(
                        path, env, config, source, history, row, checkpoint=on_checkpoint
                    )
                if (
                    shared
                    and "expected" in recorded
                    and any(row.get(k) != v for k, v in recorded["expected"].items())
                ):
                    raise ValueError(f"Shared founder differs in slot {slot}")
                if tape is not None and recorded["decision"] != decision(row):
                    raise ValueError(f"Reproduced decision differs in slot {slot}")
                if shared and "decision" in recorded:
                    expected = recorded["decision"]
                    interrupted = "interrupted" in (expected["status"], row["status"])
                    if row.get("policy") != expected["policy"] or (
                        not interrupted and expected != decision(row)
                    ):
                        raise ValueError(f"Shared decision differs in slot {slot}")
                row["elapsed_s"] = time.perf_counter() - before
                row["artifacts"] = logs.artifacts(path)
                history.append(row)
                state = logs.save(root, config, history, elapsed + time.perf_counter() - started)
                if on_checkpoint:
                    on_checkpoint()
                print(
                    f"Slot {slot}/{config.slots} {row['operation']} parent={row['parent']} "
                    f"allowed={row.get('edit', {}).get('allowed') or 'any'} "
                    f"{row['status']} successes={row['successes']}/{len(config.scenes)} "
                    f"progress={row['progress']} elites={state['summary']['elites']}",
                    flush=True,
                )
        finally:
            if env is not None:
                env.close()
        return state
