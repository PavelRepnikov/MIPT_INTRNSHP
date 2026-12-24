"""Run one method at a time, retaining shared replies only within a matched group."""

import json
import tempfile
from pathlib import Path

from experiments.analysis import _mutations
from search import engine, logs, model, population
from search.repair.rules import random_draw

from . import design


def live_reply(job, request):
    """The journal has already recorded intent. This operation never retries."""
    try:
        return model.propose(request["body"])
    except Exception as exc:  # noqa: BLE001 - never include provider bodies or credentials
        raise RuntimeError(
            f"Provider failure ({type(exc).__name__}). Resume charges this slot without retry."
        ) from None


def _reply(journal, job, path, request, fingerprint, size, peer, provider):
    saved = path / "response.json"
    if size > design.MAX_BYTES:
        origin = "oversize"
        generation = {
            "source": "",
            "model": None,
            "seconds": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "finish_reason": "prompt_limit",
        }
    elif peer is not None:
        origin = "shared"
        generation = peer["generation"]
    elif provider is live_reply:
        origin = "live"
        record = journal.attempt(
            saved,
            fingerprint,
            lambda: {"request": fingerprint, "generation": provider(job, request)},
            lost={"request": fingerprint, "generation": None},
        )
        if record["request"] != fingerprint:
            raise ValueError("Provider response is bound to another request")
        generation = record["generation"]
        if generation is not None and (
            generation["model"] != model.MODEL
            or type(generation["output_tokens"]) is not int
            or type(generation["input_tokens"]) is not int
            or not 0 <= generation["output_tokens"] <= job.max_tokens
            or generation["input_tokens"] < 0
        ):
            raise ValueError(
                "Provider model or usage differs from registration. Stop and disclose."
            )
        return origin, generation
    else:
        origin = "fixture"
        generation = provider(job, request)
    journal.fixed(saved, {"request": fingerprint, "generation": generation})
    return origin, generation


def _leader(job, history):
    counts = population.summary(job, history)
    elite = counts["elites"]
    leader = history[elite[0] - 1] if elite else {}
    return {
        "checkpoint": len(history),
        "slot": leader.get("slot"),
        "policy": leader.get("policy"),
        "wins": leader.get("successes", 0),
        "assigned": counts["charged_scenes"],
        "attempts": counts["simulator_calls"],
        "executed": sum(len(r["trials"]) for r in history),
        "tokens": counts["input_tokens"] + counts["output_tokens"],
        "unknown": counts["unknown_usage"],
    }


def _search(job, trials, points, peers, provider, scratch, stop):
    journal = trials.journal
    history, curve = [], []
    chain = None
    interrupted = False
    for slot in range(1, stop + 1):
        path = logs.folder(journal.path / job.key, slot)
        temp = logs.folder(scratch, slot)
        temp.mkdir(parents=True)
        request = engine._request(scratch, job, history)
        journal.fixed(path / "request.json", request)
        founder = slot <= design.FOUNDERS
        # A fresh control gets no parent or previous outcomes. Its later draws
        # never consume a peer's fallback initialization, even on a byte match.
        share = founder or (job.condition != "fresh" and not interrupted)
        fingerprint = logs.digest(request)
        size = len(json.dumps(request["body"]).encode())
        key = (None if founder else chain, fingerprint)
        peer = peers.get(key) if share else None
        origin, generation = _reply(journal, job, path, request, fingerprint, size, peer, provider)
        logs.write(temp / "response.json", {"generation": generation})
        row, source = engine._prepare(temp, request, generation, history, patches=True)
        row["origin"] = origin
        row["request_sha256"] = fingerprint
        row["request_bytes"] = size
        if origin == "oversize":
            row["diagnostic"] = f"Prompt exceeds the {design.MAX_BYTES}-byte request limit"
        row["shared_from"] = peer["key"] if origin == "shared" else None
        row["model"] = generation["model"] if generation else None
        if source is not None:
            journal.program(path / "program.py", source)
            trials.search(path, job, source, row, history)
        if (
            job.condition == "random"
            and row["operation"] == "mutate"
            and row["edit"]["evidence"]["phase"] == "place"
        ):
            row["draw"] = random_draw(job, slot)
        journal.fixed(path / "decision.json", row)
        decision = engine.decision(row)
        interrupted = interrupted or row["status"] == "interrupted"
        chain = logs.digest([chain, fingerprint, generation, decision])
        if share:
            if peer and not (interrupted or peer["interrupted"]) and decision != peer["decision"]:
                raise ValueError("Identical proposals yielded different decisions")
            peers.setdefault(
                key,
                {
                    "key": job.key,
                    "generation": generation,
                    "decision": decision,
                    "interrupted": interrupted,
                },
            )
        history.append(row)
        if slot in points:
            curve.append(_leader(job, history))
    return {
        "curve": curve,
        "decisions": _mutations(job, history),
        "proposals": [
            {
                **{k: v for k, v in row.items() if k not in ("trials", "edit")},
                "anchor": row.get("edit", {}).get("anchor"),
                "allowed": row.get("edit", {}).get("allowed"),
            }
            for row in history
        ],
        "usage": population.summary(job, history),
    }


def collect(plan, trials, provider, *, stop=None):
    """Only this stage has a response source. Finish all searches before validation."""
    prior = None
    results = {}
    limit = plan["budget"]["proposal_slots"] if stop is None else stop
    if not 1 <= limit <= plan["budget"]["proposal_slots"]:
        raise ValueError("Choose an absolute stop within the proposal budget")
    for idx, job in enumerate(design.jobs(plan)):
        if (job.task, job.seed) != prior:
            peers = {}
            prior = job.task, job.seed
        upto = min(job.slots, limit - idx * job.slots)
        if upto <= 0:
            return None
        with tempfile.TemporaryDirectory() as work:
            results[job.key] = _search(
                job, trials, plan["checkpoints"], peers, provider, Path(work), upto
            )
        if upto < job.slots:
            return None
        if not trials.journal.readonly:
            print(f"Search {idx + 1}/{plan['budget']['searches']} {job.key}", flush=True)
    return results
