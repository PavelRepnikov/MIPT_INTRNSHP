"""Identify the first eligible phase-only decision in each completed search."""

import json
from pathlib import Path

from evaluator import sandbox
from search import logs, model, program
from search.repair import rules

from . import audit, config, records


def _evidence(folder, cfg, decision):
    """The pair uses only the unchanged parent and its public search observations."""
    history = logs.read(folder / "checkpoint.json")["history"]
    parent = history[decision["parent"] - 1]
    raw = sandbox.load_source(logs.folder(folder, parent["slot"]) / "program.py")
    review = rules.review(parent["trials"])
    if (
        sandbox.identifier(raw) != decision["policy"]
        or review["phase"] != "place"
        or review["redirect"] != decision["flagged"]
        or decision["allowed"] != "place"
    ):
        raise ValueError(f"Inconsistent phase-only decision {decision['slot']}")
    requests = {}
    for phase in ("grasp", "place"):
        requests[phase] = model.request(
            cfg.task,
            cfg.max_tokens,
            parent=parent,
            content=program.definitions(raw).decode(),
            edit={"evidence": review, "allowed": phase},
            repair=True,
            camera_clearance=cfg.camera_clearance,
            placement_entry=cfg.placement_entry,
            prompt_profile=cfg.prompt_profile,
        )
    if not cfg.peg_start:
        original = logs.read(logs.folder(folder, decision["slot"]) / "request.json")
        if original["body"] != requests["place"]:
            raise ValueError("The reconstructed placement prompt differs from the original")
    return {
        "source": raw.decode(),
        "review": review,
        "resets": {str(t["seed"]): t["reset"] for t in parent["trials"]},
        "prompts": requests,
        "prompt_bytes": {k: len(json.dumps(v).encode()) for k, v in requests.items()},
    }


def collect(root: Path, task=None, *, allow_interrupted=False):
    """Keep zero-yield searches, count repeated sources and never pool different tasks."""
    manifest, result = records.results(root)
    plan = config.build(manifest["spec"])
    if task is None and len(plan.spec["tasks"]) == 1:
        task = next(iter(plan.spec["tasks"]))
    if task not in plan.spec["tasks"]:
        raise ValueError("Choose one --task from the experiment")
    if "phase" not in plan.spec["methods"]:
        raise ValueError("Parent collection requires a phase-only arm")
    audit.audit(root, allow_interrupted=allow_interrupted)
    configs = {job.key: job.config for job in plan.jobs}
    jobs = [j for j in result["jobs"] if j["method"] == "phase" and j["task"] == task]
    selections, evidence = [], {}
    for job in sorted(jobs, key=lambda x: x["seed"]):
        decisions = [d for d in job["decisions"] if d["eligible"]]
        selected = None
        if decisions:
            first = min(decisions, key=lambda d: d["slot"])
            payload = _evidence(root / "searches" / job["key"], configs[job["key"]], first)
            digest = logs.digest(payload)
            evidence[digest] = payload
            selected = {
                **{k: first[k] for k in ("slot", "parent", "policy", "flagged", "votes", "checks")},
                "evidence": digest,
            }
        selections.append(
            {
                "job": job["key"],
                "fresh_mutations": len(job["decisions"]),
                "eligible": len(decisions),
                "first": selected,
            }
        )
    parents = [s["first"] for s in selections if s["first"]]
    flagged = sum(d["flagged"] for d in parents)
    distinct = {d["policy"] for d in parents}
    opportunities = result["statistics"][task]["phase"]["opportunities"]
    return {
        "manifest": logs.digest(manifest),
        "summary": {
            "experiment": plan.spec["id"],
            "task": task,
            "mode": plan.spec["mode"],
            "generator": manifest["model"],
            "searches": len(selections),
            "without_eligible_parent": len(jobs) - len(parents),
            "all_decisions": opportunities,
            "first_eligible": {
                "flagged": flagged,
                "unflagged": len(parents) - flagged,
                "unique_sources": len(distinct),
                "unique_flagged": len({d["policy"] for d in parents if d["flagged"]}),
                "unique_unflagged": len({d["policy"] for d in parents if not d["flagged"]}),
            },
        },
        "searches": selections,
        "evidence": evidence,
    }


def freeze(root, task=None, *, output=None, reference=None):
    data = collect(root, task)
    if reference and logs.read(reference) != data:
        raise ValueError("Frozen parent cohort differs from the audited selection")
    if output:
        if output.suffix != ".json":
            raise ValueError("Choose a new JSON file for the cohort")
        output.parent.mkdir(exist_ok=True, parents=True)
        with output.open("x") as stream:
            json.dump({**data, "checksum": logs.digest(data)}, stream, indent=2, allow_nan=False)
            stream.write("\n")
    return data["summary"]
