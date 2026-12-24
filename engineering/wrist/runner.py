"""Run one stage at a time with the registered reservation and recovery machinery."""

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from benchmarks import deepseek
from collection import amendment
from collection import verify as dispatch
from search import engine, logs
from study import register, rehearsal, searches, workflow

from . import capture, protocol


@contextmanager
def adapters():
    """Limit the adapters to this single-coordinator command, including on failure."""
    original = workflow.Trials
    if amendment.engine is not engine or searches._search is amendment._search:
        raise RuntimeError("Unexpected search context")
    with amendment.applied() as events:
        try:
            # Keep request construction in the amended loop. Its call to
            # _request is the only changed dependency of that loop.
            amendment.engine = SimpleNamespace(
                _request=capture.request, _prepare=engine._prepare, decision=engine.decision
            )
            workflow.Trials = capture.Trials
            yield events
        finally:
            amendment.engine = engine
            workflow.Trials = original


def run(stage, *, live=False, demo_root=None, audit=False, stop=None):
    if stage not in workflow.STAGES or (stop is not None and (stage != "search" or audit)):
        raise ValueError("Unexpected stage or stop boundary")
    demo = demo_root is not None
    if live != (stage == "search" and not demo and not audit):
        raise ValueError("Use --live only for paid pilot search")
    root = Path(demo_root) if demo else protocol.ROOT
    if demo and any(
        root.resolve().is_relative_to(p.resolve()) for p in (protocol.ROOT, register.ROOT)
    ):
        raise ValueError("Rehearse in a separate directory")
    identity = protocol.identity(demo=demo, runtime=not audit)
    if identity["id"] != (rehearsal.ID if demo else protocol.ID):
        raise ValueError("Wrong pilot mode")
    plan = identity["plan"]
    if stop is not None and not 1 <= stop <= plan["budget"]["proposal_slots"]:
        raise ValueError("Stop after a positive absolute number of proposal slots")
    if live:
        if protocol.SELECTION.exists() and not root.exists():
            raise ValueError("Selections already exist. Restore the pilot journal.")
        deepseek.token()
    manifest = workflow._open(root, identity, stage == "search" and not audit)
    if not demo:
        register.git("merge-base", "--is-ancestor", identity["commit"], manifest["revision"])
        register.git("merge-base", "--is-ancestor", manifest["revision"], "HEAD")
    result = {"manifest": manifest, "stages": {}}
    with logs.locked(root), adapters() as events:
        previous = logs.digest(manifest)
        for name in workflow.STAGES:
            readonly = audit or stage != name
            if name == "test":
                receipt = result["selection"]
                commitment = None if demo else protocol.selection(receipt)
                previous = logs.digest([previous, receipt, commitment])
            previous = workflow._stage(
                root, name, identity, previous, result, readonly, stop if name == stage else None
            )
            if previous is None:
                return None
            if name == "validation":
                receipt = workflow._selection(root, identity, result, publish=not readonly)
                if not demo:
                    if not readonly and not protocol.SELECTION.exists():
                        logs.write(protocol.SELECTION, receipt)
                    if logs.read(protocol.SELECTION) != receipt:
                        raise ValueError("Inconsistent pilot selection")
                result["selection"] = receipt
            if name == stage:
                break
        result["timing_differences"] = list(events)
        if audit:
            result["dispatch"] = {s: dispatch.verify(root, s) for s in result["stages"]}
    return result
