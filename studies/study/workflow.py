"""Separate irreversible collection stages and rebuild their evidence chain offline."""

import tempfile
from contextlib import closing, nullcontext
from pathlib import Path

from benchmarks import deepseek
from evaluator import sandbox
from experiments import records
from search import logs

from . import design, register, rehearsal, searches
from .ledger import Journal
from .rollouts import Trials

STAGES = ("search", "validation", "test")


def _identity(demo, collect):
    if demo:
        return {
            "id": rehearsal.ID,
            "plan": rehearsal.plan(),
            "simulators": register.simulators(),
            "code": records.code(),
            "registration": None,
        }
    locked = register.verify(history=True, runtime=collect)
    return {
        "id": locked["id"],
        "plan": locked["plan"],
        "simulators": locked["simulators"],
        "code": locked["hashes"],
        "registration": logs.digest(locked),
    }


def _open(root, identity, create):
    if not root.exists() and create:
        if identity["id"] == design.ID and register.SELECTION.exists():
            raise ValueError("A cohort was already selected. Restore the original collection.")
        root.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
            staging = Path(tmp) / "new"
            staging.mkdir()
            logs.write(
                staging / "manifest.json",
                {
                    "created": records.now(),
                    "identity": identity,
                    "revision": records._git("rev-parse", "HEAD"),
                    "machine": register.machine(),
                },
            )
            staging.rename(root)
    if not (root / "manifest.json").is_file():
        raise ValueError("Missing collection. Complete the search stage first.")
    manifest = logs.read(root / "manifest.json")
    if manifest["identity"] != identity:
        raise ValueError("Collection belongs to a different registration or rehearsal")
    if identity["id"] == design.ID and manifest["revision"] != register.publication(register.LOCK):
        # Subsequent documentation commits are allowed. The original implementation
        # and the registration must already have been in the starting commit.
        register.git(
            "merge-base", "--is-ancestor", register.publication(register.LOCK), manifest["revision"]
        )
    return manifest


def program_path(root, key, slot):
    return logs.folder(root / "search" / key, slot) / "program.py"


def _source(root, job, candidate):
    if candidate["slot"] is None:
        return None
    source = sandbox.load_source(program_path(root, job.key, candidate["slot"]))
    if sandbox.identifier(source) != candidate["policy"]:
        raise ValueError("Selected program changed")
    return source


def choose(curve):
    """Validation sees nothing from the test set. A later real checkpoint wins equal scores."""
    available = [
        r
        for r in curve
        if r["policy"] is not None and any(t["outcome"] != "interrupted" for t in r["trials"])
    ]
    chosen = max(available, key=lambda r: (r["wins"], r["checkpoint"]), default={})
    return {k: chosen.get(k) for k in ("checkpoint", "slot", "policy")}


def _score(root, trials, job, candidate, scenes, *, validation):
    source = _source(root, job, candidate)
    path = trials.journal.path / job.key
    if validation:
        path /= str(candidate["checkpoint"])
    rows = trials.score(path, job, scenes, source)
    return {
        **{k: candidate[k] for k in ("checkpoint", "slot", "policy")},
        "wins": sum(r["outcome"] == "success" for r in rows),
        "trials": rows,
    }


def _panels(root, stage, plan, trials, previous):
    results = {}
    for idx, job in enumerate(design.jobs(plan), 1):
        scenes = plan["panels"][job.task][stage]
        if stage == "validation":
            curve = [
                _score(root, trials, job, c, scenes, validation=True)
                for c in previous[job.key]["curve"]
            ]
            result = {"curve": curve, "selected": choose(curve)}
        else:
            result = _score(
                root, trials, job, previous[job.key]["selected"], scenes, validation=False
            )
        trials.journal.fixed(trials.journal.path / job.key / "panel.json", result)
        results[job.key] = result
        if not trials.journal.readonly:
            print(f"{stage.title()} {idx}/{plan['budget']['searches']} {job.key}", flush=True)
    return results


def _stage(root, name, identity, prior, results, readonly, stop):
    plan = identity["plan"]
    path = root / name
    journal = Journal(path, prior, readonly=readonly)
    if not journal.readonly:
        later = STAGES[STAGES.index(name) + 1 :]
        if (
            any((root / s).exists() for s in later)
            or (root / "selection.json").exists()
            and name != "test"
        ):
            raise ValueError("Later records exist before this stage was sealed")
        if name == "search" and identity["id"] == design.ID:
            deepseek.token()
    timing = nullcontext() if journal.readonly else records.ActiveTimer(path)
    with (
        timing as timer,
        closing(
            Trials(journal, identity["simulators"], timer.checkpoint if timer else None)
        ) as trials,
    ):
        if name == "search":
            provider = rehearsal.fixture if identity["id"] == rehearsal.ID else searches.live_reply
            stage = searches.collect(plan, trials, provider, stop=stop)
            if stage is None:
                return None
        else:
            previous = results["search" if name == "validation" else "validation"]
            stage = _panels(root, name, plan, trials, previous)
    elapsed = logs.read(path / "timing.json")
    if elapsed["running"]:
        raise ValueError("Unfinished timing record")
    counts = dict(trials.counts)
    seal = journal.finish({"jobs": stage, "timing": elapsed, "counts": counts})
    results[name] = stage
    results["stages"][name] = {"seal": seal, "timing": elapsed, "counts": counts}
    return logs.digest(seal)


def _selection(root, identity, results, *, publish):
    receipt = {
        "registration": identity["registration"],
        "search": results["stages"]["search"]["seal"],
        "validation": results["stages"]["validation"]["seal"],
        "programs": {k: r["selected"] for k, r in results["validation"].items()},
    }
    if len(receipt["programs"]) != identity["plan"]["budget"]["searches"]:
        raise ValueError("Missing selections")
    targets = [root / "selection.json"]
    if publish and identity["id"] == design.ID:
        targets.append(register.SELECTION)
    for path in targets:
        if publish and not path.exists():
            logs.write(path, receipt)
        if not path.exists() or logs.read(path) != receipt:
            raise ValueError("Missing or different selection receipt")
    return receipt


def run(target, *, rehearsal_root=None, live=False, stop=None, audit=False):
    """A validation/test invocation can only read earlier seals, never finish the search."""
    if target not in STAGES or (stop is not None and (target != "search" or audit)):
        raise ValueError("Unexpected stage or stop boundary")
    demo = rehearsal_root is not None
    root = Path(rehearsal_root) if demo else register.ROOT
    if demo and root.resolve() == register.ROOT.resolve():
        raise ValueError("Keep the official directory separate")
    if live != (not demo and target == "search" and not audit):
        raise ValueError("Use --live only for paid main search")
    identity = _identity(demo, not audit)
    manifest = _open(root, identity, target == "search" and not audit)
    output = {"manifest": manifest, "stages": {}}
    with logs.locked(root):
        previous = logs.digest(manifest)
        for stage in STAGES:
            readonly = audit or stage != target
            if stage == "test":
                receipt = output["selection"]
                commitment = None if demo else register.check_selection(receipt)
                previous = logs.digest([previous, receipt, commitment])
            previous = _stage(root, stage, identity, previous, output, readonly, stop)
            if previous is None:
                return None
            if stage == "validation":
                output["selection"] = _selection(root, identity, output, publish=not readonly)
            if stage == target:
                return output
