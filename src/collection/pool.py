"""Schedule reset-to-termination evaluations, retaining the registered serial journal.

Only scenes of ONE already accepted source can be in flight. A second durable
reservation covers all outstanding scenes before any worker receives the source.
The original serial audit reconstructs the decisions without this module.
"""

import multiprocessing as mp
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import evaluation, logs
from study.rollouts import LOST, Trials

WIDTH = 8
_worker = None


def _execute(stage, settings, job, source, scene, search, folder, token):
    """The trusted host runs the existing isolated candidate once on this reset."""
    global _worker
    if _worker is None:
        _worker = Trials(SimpleNamespace(path=stage), settings, None)
    if _worker.journal.path != stage or _worker.simulators != settings:
        raise ValueError("Worker cannot cross stages or simulator configurations")
    result = evaluation.evaluate(
        _worker.environment(job.task),
        source,
        scene,
        diagnose=search,
        camera=search and job.camera_clearance,
        entry=search and job.placement_entry,
    )
    file = folder / f"{scene}.json"
    if file.exists():
        raise ValueError("Worker output already exists")
    logs.write(file, {"batch": token, "record": result})
    return logs.digest(result)


def implementation():
    return {
        "width": WIDTH,
        "sources": {
            name: records.file_hash(Path(__file__).with_name(name))
            for name in ("__init__.py", "__main__.py", "pool.py")
        },
    }


def staged(folder, batch, scene):
    """Read an existing reservation, never replacing an uncertain attempt."""
    meta = logs.read(folder / "intent.json")
    if meta["batch"] != batch or scene not in batch["scenes"]:
        raise ValueError("Different concurrent reservation")
    if meta["skip_first"] and scene == batch["scenes"][0]:
        return LOST
    done = folder / "complete.json"
    item = folder / f"{scene}.json"
    if not item.is_file() and not done.exists():
        return LOST
    data = logs.read(item)
    if data["batch"] != logs.digest(meta):
        raise ValueError("Unbound concurrent result")
    if done.exists() and logs.read(done)["results"][str(scene)] != logs.digest(data["record"]):
        raise ValueError("Concurrent result changed")
    return data["record"]


class SceneTrials(Trials):
    """A drop-in scheduler. All ranking, scoring and sealing stay in the registered code."""

    def __init__(self, journal, simulators, checkpoint):
        super().__init__(journal, simulators, checkpoint)
        self.pool = None
        self.backend = None
        self.dispatch = journal.path.parent / "dispatch" / journal.path.name
        if not journal.readonly:
            self.dispatch.mkdir(parents=True, exist_ok=True)
            file = self.dispatch / "implementation.json"
            if not file.exists():
                if journal.saved["count"] or journal.saved["pending"]:
                    raise ValueError("Missing original scheduling metadata")
                logs.write(file, implementation())
            if logs.read(file) != implementation():
                raise ValueError("A different scheduler started this stage")

    def close(self):
        if self.pool is not None:
            self.pool.shutdown(wait=True)
            self.pool = None
        super().close()

    def search(self, path, job, source, row, history):
        self.scenes = job.scenes
        super().search(path, job, source, row, history)

    def score(self, path, job, scenes, source):
        self.scenes = tuple(scenes)
        return super().score(path, job, scenes, source)

    def _start(self, folder, batch, job, source, *, skip_first=False):
        backend = "egl" if job.task in sim.OSC_TASKS else "vulkan"
        if self.backend != backend:
            self.close()
            self.backend = backend
        if self.pool is None:
            self.pool = ProcessPoolExecutor(max_workers=WIDTH, mp_context=mp.get_context("spawn"))
        start = time.monotonic()
        intent = {
            "batch": batch,
            "utc": records.now(),
            "head": self.journal.head,
            "skip_first": skip_first,
        }
        folder.mkdir(parents=True, exist_ok=True)
        logs.write(folder / "intent.json", intent)
        token = logs.digest(intent)
        futures = {
            str(scene): self.pool.submit(
                _execute,
                self.journal.path,
                self.simulators,
                job,
                source,
                scene,
                batch["search"],
                folder,
                token,
            )
            for scene in batch["scenes"][int(skip_first) :]
        }
        hashes = {s: f.result() for s, f in futures.items()}
        logs.write(
            folder / "complete.json",
            {
                "batch": token,
                "results": hashes,
                "seconds": time.monotonic() - start,
            },
        )

    def one(self, path, job, scene, source, *, search):
        journal = self.journal
        if journal.readonly or journal.count < journal.saved["count"]:
            return super().one(path, job, scene, source, search=search)
        policy = sandbox.identifier(source)
        binding = logs.digest([job.key, scene, policy, search])
        file = path / f"{scene}.json"
        offset = self.scenes.index(scene) // WIDTH * WIDTH
        chunk = self.scenes[offset : offset + WIDTH]
        relative = path.relative_to(journal.path)
        folder = self.dispatch / relative / f"batch-{offset:03d}"
        batch = {
            "path": str(relative),
            "stage": journal.path.name,
            "key": job.key,
            "policy": policy,
            "search": search,
            "scenes": list(chunk),
        }
        intent = folder / "intent.json"

        def consume():
            if not intent.exists():
                if scene != chunk[0] or any(folder.glob("*.json")):
                    raise ValueError("Missing concurrent reservation")
                self._start(folder, batch, job, source)
            return staged(folder, batch, scene)

        # The original journal reserves the first item before dispatch. If the
        # coordinator died between its own reservation and the batch intent, no
        # worker could have started. Keep the one loss and start the remaining
        # scoring scenes under a separate reservation, if there are any.
        recovered = LOST
        if journal.saved["pending"] and not file.exists():
            if intent.exists():
                recovered = staged(folder, batch, scene)
            elif scene == chunk[0] and not any(folder.glob("*.json")):
                if not search and len(chunk) > 1:
                    # An interrupted first reservation never means the later
                    # scenes in this group have been attempted.
                    pending = journal.saved["pending"]
                    if pending != {
                        "file": file.relative_to(journal.path).as_posix(),
                        "input": binding,
                    }:
                        raise ValueError("Different pending reservation")
                    self._start(folder, batch, job, source, skip_first=True)
            else:
                raise ValueError("Missing concurrent reservation")
        result = journal.attempt(file, binding, consume, lost=recovered)
        if self.checkpoint:
            self.checkpoint()
        if result == LOST:
            self.counts["lost_attempts"] += 1
            return None
        self._check(job.task, scene, policy, result, search)
        return result
