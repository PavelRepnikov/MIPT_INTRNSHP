"""Replay sealed test commands and log when native goal conditions coincide.

Post hoc diagnostics only. Dispatch is by recorded action, never by model text.
"""

import argparse
import json
import lzma
import multiprocessing
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from discovery import closed_loop, collect
from discovery.design import check
from evaluator import recording
from evaluator import simulator as sim
from evaluator.rollout import Episode
from experiments import records
from lessons import journal, replay
from lessons import publish as files
from search import logs
from search.resets import MatchedStarts
from study import register

from . import check as independent
from . import evidence, plan, publish

OUT = plan.HERE / "conditions"
DESIGN = plan.HERE / "CONDITIONS_RU.md"
RAW = "margins.jsonl.xz"
BY_CASE = "episodes.csv"


def peg_margins(head, radius):
    # The comparison in ManiSkill uses the precision of the head position tensor.
    x, y, z = map(float, head)
    distance = float(np.asarray(-0.015, dtype=head.dtype))
    return [distance - x, abs(y) - radius, abs(z) - radius]


def assembly_margins(native):
    positions = native.sim.data.body_xpos
    base, insert, cap = (positions[native.obj_body_id[k]] for k in ("base", "piece_1", "piece_2"))
    return [
        float(np.linalg.norm(insert[:2] - base[:2])) - 0.02,
        float(np.linalg.norm(cap[:2] - insert[:2])) - 0.02,
        abs(float(cap[2] - (base[2] + 0.08))) - 0.02,
        bool(native._free(native.piece_1)),
        bool(native._free(native.piece_2)),
    ]


class Observer(MatchedStarts):
    """Observe post-action values. Leave the environment and all return values unchanged."""

    def __init__(self, env, root, task):
        super().__init__(env, root, replay=True)
        self.task = task
        self.values = []

    def step(self, action):
        result = self.env.step(action)
        info = result[-1]
        if self.task == "peg":
            vector = sim.array(info["peg_head_pos_at_hole"])[0]
            radius = float(self.env.unwrapped.box_hole_radii.item())
            margins = peg_margins(vector, radius)
        else:
            margins = assembly_margins(self.env.native)
        success = bool(sim.array(info["success"]).item())
        check(
            all(independent.condition_flags(self.task, margins)) == success, "same native decision"
        )
        self.values.append(margins)
        return result


def observe(root, trial):
    job = {**trial, **{k: int(trial[k]) for k in ("steps", "repeat", "index", "seed")}}
    task = job["task"]
    check(job["stage"] == "test" and task in plan.SPEC.tasks, "fixed test only")
    base = journal.folder(root, job["repeat"])
    result = closed_loop.original(base, job)
    env = Observer(collect._env, base / "frames" / task, task)
    recording.replay(env, Episode(**result["episode"]), result["simulator"])
    independent.condition_episode(trial, env.values)
    return {"record": job["record"], "values": env.values}


def inputs():
    independent.verify()
    source = publish.OUT / "trials.csv"
    trials = [r for r in independent.table(source) if r["stage"] == "test"]
    check(len(trials) == len({t["record"] for t in trials}) == 1536, "distinct test recordings")
    identity = {
        "design": records.file_hash(DESIGN),
        "test": logs.digest(logs.read(plan.RECEIPTS / "test.json")),
        "observer": records.file_hash(Path(__file__)),
        "measurements": records.file_hash(Path(independent.__file__)),
        "trials": records.file_hash(source),
        "steps": sum(int(t["steps"]) for t in trials),
        "evaluator": logs.code_hash(),
    }
    return trials, identity


def save(job):
    root, work, trial, tag = job
    sample = observe(root, trial)
    logs.write(work / (sample["record"] + ".json"), {"context": tag, **sample})
    return sample["record"]


def run(root, work, workers, identity, trials):
    tag = logs.digest(identity)
    binding = work / "inputs.json"
    if not binding.exists():
        check({p.name for p in work.iterdir()} == {".lock"}, "empty observation directory")
        logs.write(binding, identity)
    check(logs.read(binding) == identity, "same tests, evaluator and protocol")
    with records.ActiveTimer(work) as timer:
        for task in plan.SPEC.tasks:
            pending = [
                (root, work, t, tag)
                for t in trials
                if t["task"] == task and not (work / (t["record"] + ".json")).exists()
            ]
            if not pending:
                continue
            with ProcessPoolExecutor(
                max_workers=workers,
                mp_context=multiprocessing.get_context("spawn"),
                initializer=collect.initialize,
                initargs=(task,),
            ) as pool:
                for i, found in enumerate(pool.map(save, pending), 1):
                    check(found == pending[i - 1][2]["record"], "measured recording")
                    if i % 32 == 0 or i == len(pending):
                        timer.checkpoint()
                        print(task, i, "/", len(pending), "measured", flush=True)
    return logs.read(work / "timing.json")


def export(work, out, identity, trials, timing):
    tag = logs.digest(identity)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        dest = Path(temp) / "report"
        dest.mkdir()
        with lzma.open(dest / RAW, "wb", preset=5) as f:
            for t in trials:
                m = logs.read(work / (t["record"] + ".json"))
                check(
                    m.pop("context") == tag and m["record"] == t["record"], "verified observation"
                )
                f.write(json.dumps(m, separators=(",", ":"), allow_nan=False).encode() + b"\n")
        with lzma.open(dest / RAW, "rb") as f:
            rows = list(independent.condition_rows(trials, f))
        (dest / BY_CASE).write_bytes(files.csv_bytes(rows))
        summary = {
            **identity,
            "timing": timing,
            "episodes": records.file_hash(dest / BY_CASE),
            "observations": records.file_hash(dest / RAW),
            "counts": independent.condition_counts(rows),
        }
        logs.write(dest / "summary.json", summary)
        check(not out.exists() and not out.is_symlink(), "unused report path")
        dest.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=5)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--work", type=Path)
    action.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    trials, identity = inputs()
    if args.work:
        register.publication(DESIGN)
        register.publication(Path(__file__).resolve())
        check(evidence.chain(args.root, "test") == identity["test"], "restored test decisions")
        check(not args.output.exists() and not args.output.is_symlink(), "new report path")
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.work.mkdir(exist_ok=True, parents=True)
        with logs.locked(args.work):
            timing = run(args.root, args.work, args.workers, identity, trials)
            export(args.work, args.output, identity, trials, timing)
    summary = logs.read(args.output / "summary.json")
    replay.timer_ok(summary["timing"])
    check(all(summary[k] == v for k, v in identity.items()), "same source and verifier")
    independent.conditions(directory=args.output)
    print("Verified", len(trials), "trials,", identity["steps"], "native checks")


if __name__ == "__main__":
    main()
