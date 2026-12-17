"""Audit earlier stages under the original collector before unlocking the next one."""

from pathlib import Path

from benchmarks import deepseek
from collection import verify as dispatch
from search import logs
from study import register, rehearsal, workflow
from wrist import protocol as pilot
from wrist.runner import adapters

from . import decisions, protocol


def run(stage, *, live=False, demo_root=None, audit=False, stop=None):
    if stage not in workflow.STAGES or (stop is not None and (stage != "search" or audit)):
        raise ValueError("Unexpected stage or stop boundary")
    demo = demo_root is not None
    if live != (stage == "search" and not demo and not audit):
        raise ValueError("Use --live only for paid quartet search")
    root = Path(demo_root) if demo else protocol.ROOT
    if demo and any(
        root.resolve().is_relative_to(p.resolve())
        for p in (protocol.ROOT, pilot.ROOT, register.ROOT)
    ):
        raise ValueError("Rehearse in a separate directory")
    identity = protocol.identity(demo=demo, runtime=not audit)
    if identity["id"] != (rehearsal.ID if demo else protocol.ID):
        raise ValueError("Wrong collection mode")
    plan = identity["plan"]
    if stop is not None and not 1 <= stop <= plan["budget"]["proposal_slots"]:
        raise ValueError("Stop after a positive absolute number of proposal slots")
    if live:
        if protocol.ALLOCATION.exists() or protocol.SELECTION.exists():
            raise ValueError("Search decisions are frozen. Restore the journal.")
        deepseek.token()
    manifest = workflow._open(root, identity, stage == "search" and not audit)
    prior = manifest["revision"]
    if not demo:
        register.git("merge-base", "--is-ancestor", identity["commit"], prior)
        register.git("merge-base", "--is-ancestor", prior, "HEAD")
    result = {"manifest": manifest, "stages": {}}
    with logs.locked(root), adapters() as events:
        previous = logs.digest(manifest)
        for name in workflow.STAGES:
            readonly = audit or stage != name
            if name != "search":
                key, path = (
                    ("allocation", protocol.ALLOCATION)
                    if name == "validation"
                    else ("selection", protocol.SELECTION)
                )
                record = result[key]
                prior = None if demo else protocol.commitment(path, record, prior)
                previous = logs.digest([previous, record, prior])
            previous = workflow._stage(
                root, name, identity, previous, result, readonly, stop if name == stage else None
            )
            if previous is None:
                return None
            if name == "search":
                result["allocation"] = decisions.founders(
                    root, identity, result["stages"][name]["seal"], result[name]
                )
            elif name == "validation":
                receipt = workflow._selection(root, identity, result, publish=not readonly)
                result["selection"] = decisions.selection(
                    plan, result["allocation"], prior, receipt, result[name]
                )
            if name == stage:
                break
        result["timing_differences"] = list(events)
        if audit:
            result["dispatch"] = {s: dispatch.verify(root, s) for s in result["stages"]}
    return result


def freeze_decision(stage):
    key, path, next_stage = {
        "search": ("allocation", protocol.ALLOCATION, "validation"),
        "validation": ("selection", protocol.SELECTION, "test"),
    }[stage]
    pilot.require_clean()
    if path.exists() or (protocol.ROOT / next_stage).exists():
        raise ValueError(f"Freeze {key} once before {next_stage}")
    data = run(stage, audit=True)
    with logs.locked(protocol.ROOT):
        if path.exists() or (protocol.ROOT / next_stage).exists():
            raise ValueError("Collection advanced during review")
        logs.write(path, data[key])
    return path
