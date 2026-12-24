"""Repeat each distinct stage, program and layout once, outside the collection budget."""

import argparse
import json
import multiprocessing as mp
import os
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from report import diagnostics, repeatability
from report.replay import fingerprint
from search import evaluation, logs
from search.resets import MatchedStarts
from study.rollouts import Trials
from wrist import repeat, reproduce

from . import collect, feedback, metrics
from . import protocol as p
from .observations import Study
from .protocol import require

STAGES = ("test", "repairs", "parents")
CACHE = p.ROOT.with_name(p.ID + "-repeat")
OUTPUT = p.HERE / "replication"
_env = None


def catalogue(study, stage):
    """Deduplicate identical code on identical starts within a stage only."""
    groups, programs = defaultdict(list), {}
    for slot, arm in study.order(stage):
        series = study.series(stage, slot, arm)
        if series.policy:
            require(
                sandbox.identifier(sandbox.load_source(series.program)) == series.policy,
                "program digest",
            )
        for path, scene, _, record in series.trials():
            if record:
                groups[series.policy, scene].append(path)
                programs.setdefault(series.policy, series.program)
    require(
        sum(map(len, groups.values())) == study.data[stage]["executions"].get("episodes", 0),
        "replay coverage",
    )
    result = {}
    for (policy, scene), paths in groups.items():
        case = repeat.Case(
            stage,
            sim.PEG,
            policy,
            scene,
            tuple(paths),
            programs[policy],
            stage != "test",
            stage != "test",
        )
        key = case.key()
        require(key not in result, "replay identity")
        result[key] = case
    return result


def initialize(base, settings):
    global _env
    require(_env is None, "fresh simulator")
    _env = MatchedStarts(sim.make_env(sim.PEG, False), base, replay=True)
    require(sim.metadata(_env, False) == settings, "replay settings")


def execute(task):
    key, case, path = task
    require(not path.exists() and key == case.key(), "unique reservation")
    source = sandbox.load_source(case.program)
    require(sandbox.identifier(source) == case.policy, "replay policy")
    first = logs.read(case.paths[0])
    require(
        (first["policy"], first["episode"]["seed"]) == (case.policy, case.scene),
        "original identity",
    )
    # Leave an explicit gap on interruption. A resume never issues this case again.
    logs.write(path, {"pending": key})
    trial = evaluation.evaluate(
        _env,
        source,
        case.scene,
        diagnose=case.stage != "test",
        camera=case.camera,
        entry=case.entry,
    )
    packet = repeat.pack(first, trial)
    repeat.restore(first, packet)
    logs.write(path, packet)
    return key


def estimates(study, repeated):
    return {
        "diagnostic_rule": decision_check(study, repeated),
        "original_decisions_with_repeated_test": metrics.estimate(study.blocks(repeated["test"])),
    }


@dataclass(frozen=True)
class Schedule:
    stages: tuple[str, ...] = STAGES
    files: tuple[str, ...] = ()
    summarize: Callable = estimates


DEFAULT = Schedule()


def implementation(schedule=DEFAULT):
    inputs = (
        "recovery/replay.py",
        "recovery/observations.py",
        "wrist/repeat.py",
        "wrist/reproduce.py",
        "report/repeatability.py",
        "report/replay.py",
        *schedule.files,
    )
    return {f: records.file_hash(p.PROJECT / f) for f in inputs}


def manifest(study, schedule=DEFAULT):
    return {
        "study": study.identity["id"],
        "registration": study.identity["registration"],
        "receipts": study.receipts,
        "implementation": implementation(schedule),
    }


def rerun(study, cache, workers, stages, *, schedule=DEFAULT):
    require(set(stages) <= set(schedule.stages), "replay stages")
    require(1 <= workers <= 8, "worker count")
    cache.mkdir(exist_ok=True, parents=True)
    with logs.locked(cache):
        path = cache / "manifest.json"
        identity = {**manifest(study, schedule), "workers": workers}
        if not path.exists():
            logs.write(path, identity)
        require(logs.read(path) == identity, "replay cache")
        for stage in stages:
            cases = catalogue(study, stage)
            folder = cache / stage / "episodes"
            folder.mkdir(exist_ok=True, parents=True)
            saved = {file.stem for file in folder.glob("*.json")}
            require(saved <= cases.keys(), "cached cases")
            jobs = [
                (key, case, folder / f"{key}.json")
                for key, case in cases.items()
                if key not in saved
            ]
            print(stage, len(cases), "distinct cases,", len(jobs), "unreserved", flush=True)
            if not jobs and (folder.parent / "timing.json").exists():
                continue
            with (
                records.ActiveTimer(folder.parent) as timer,
                ProcessPoolExecutor(
                    max_workers=workers,
                    mp_context=mp.get_context("spawn"),
                    initializer=initialize,
                    initargs=(study.root / stage / sim.PEG, study.identity["simulators"][sim.PEG]),
                ) as pool,
            ):
                for k, key in enumerate(pool.map(execute, jobs), 1):
                    require(key == jobs[k - 1][0], "completed job")
                    if k % 100 == 0 or k == len(jobs):
                        timer.checkpoint()
                        print(stage, k, "of", len(jobs), round(timer.active_s, 1), "s", flush=True)


def compare(stage, key, case, packet, checker, root):
    if "pending" in packet:
        require(packet == {"pending": key}, "interrupted replay")
        fresh = None
    else:
        fresh = repeat.restore(logs.read(case.paths[0]), packet)
        checker._check(case.task, case.scene, case.policy, fresh, stage != "test")
    for idx, path in enumerate(case.paths):
        original = logs.read(path)
        a = original["episode"]
        b = fresh["episode"] if fresh else {}
        row = {
            "stage": stage,
            "key": key,
            "original": path.relative_to(root).as_posix(),
            "policy": case.policy,
            "scene": case.scene,
            "first": idx == 0,
            "original_identity": fingerprint(original),
            "fresh_identity": fingerprint(fresh) if fresh else None,
            "classification": repeatability.compare(original, fresh) if fresh else "missing",
            "before": a["outcome"],
            "after": b.get("outcome"),
            "before_steps": len(a["actions"]),
            "after_steps": len(b["actions"]) if fresh else None,
            "elapsed_s": b.get("elapsed_s") if idx == 0 else None,
            "native_changed": original["success"] != fresh["success"] if fresh else None,
            "rounded_channels": fresh["capture"]["rounded_channels"] if fresh else None,
        }
        for field in ("actions", "state_hashes", "milestones", "reset_sensor_hash", "outcome"):
            row[field + "_changed"] = a[field] != b[field] if fresh else None
        yield row


def decision_check(study, repeated):
    """Reconstruct hypothetical gate churn separately. Never let it affect assessment."""
    counts = Counter()
    for slot in study.pairs:
        for arm in p.ARMS:
            old = study.gates[slot][arm]
            before, after = repeated["parents"][slot, "parent"], repeated["repairs"][slot, arm]
            if old == "unavailable":
                counts["unavailable"] += 1
            elif "interrupted" in before + after:
                counts["unverified"] += 1
            else:
                new = feedback.gate(before, after)
                counts["match" if old == new else f"{old}_to_{new}"] += 1
    return dict(counts)


def derive(study, directory, out, *, cache=None, schedule=DEFAULT):
    """Save lossless deltas once, then derive the same comparisons from published files."""
    source = cache or directory
    identity = logs.read(source / "manifest.json")
    require(
        type(identity["workers"]) is int
        and 1 <= identity["workers"] <= 8
        and identity == {**manifest(study, schedule), "workers": identity["workers"]},
        "replay manifest",
    )
    if cache:
        logs.write(directory / "manifest.json", identity)
    repeated, stages, rows = {}, {}, []
    for stage in schedule.stages:
        file = directory / f"{stage}.json.xz"
        cases = catalogue(study, stage)
        saved = reproduce.packets(cases, file, cache / stage / "episodes" if cache else None)
        timer = logs.read(
            cache / stage / "timing.json" if cache else directory / f"{stage}-timing.json"
        )
        require(not timer["running"] and timer["active_s"] >= 0, "timer")
        if cache:
            logs.write(directory / f"{stage}-timing.json", timer)
        checker = Trials(
            SimpleNamespace(path=study.root / stage), study.identity["simulators"], None
        )
        trials = [
            r
            for key, case in cases.items()
            for r in compare(stage, key, case, saved[key], checker, study.root)
        ]
        rows.extend(trials)
        stages[stage] = {
            **reproduce.comparisons(trials),
            "changed": {
                f: sum(r[f + "_changed"] is True for r in trials)
                for f in ("actions", "state_hashes", "milestones", "reset_sensor_hash", "outcome")
            },
            "timing": timer,
            "sha256": records.file_hash(file),
        }
        lookup = {r["original"]: r["after"] or "interrupted" for r in trials}
        repeated[stage] = {}
        for slot, arm in study.order(stage):
            series = study.series(stage, slot, arm)
            prefix = series.folder.relative_to(study.root)
            repeated[stage][slot, arm] = [
                lookup.pop((prefix / f"{s}.json").as_posix()) if o not in metrics.MISSING else o
                for s, o in zip(series.scenes, series.outcomes, strict=True)
            ]
        require(not lookup, "trial coverage")
    if rows:
        diagnostics._csv(out / "comparisons.csv", rows)
    summary = {"stages": stages, **schedule.summarize(study, repeated)}
    diagnostics._json(out / "summary.json", summary)
    return summary


def save(study, cache, output, *, schedule=DEFAULT):
    if output.exists() or output.is_symlink():
        raise FileExistsError("Use a new output directory")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "replication"
        staged.mkdir()
        with logs.locked(cache):
            result = derive(study, staged, staged, cache=cache, schedule=schedule)
        staged.rename(output)
    return result


def verify(study, output=OUTPUT, *, schedule=DEFAULT):
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        summary = derive(study, output, dest, schedule=schedule)
        for file in dest.iterdir():
            require(
                records.file_hash(file) == records.file_hash(output / file.name),
                "recomputed " + file.name,
            )
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "save", "verify"))
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--stage", choices=STAGES)
    args = parser.parse_args()
    require(not args.stage or args.action == "collect", "stage option")
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[name] = "1"
    if args.rehearsal:
        require(
            not args.cache.resolve().is_relative_to(CACHE.resolve())
            and not args.output.resolve().is_relative_to(OUTPUT.resolve()),
            "rehearsal paths",
        )
    if args.action == "collect":
        collect.run("test", audit=True, demo_root=args.rehearsal)
    study = Study(args.rehearsal or p.ROOT, demo=bool(args.rehearsal))
    if args.action == "collect":
        rerun(study, args.cache, args.workers, [args.stage] if args.stage else STAGES)
    else:
        result = (
            save(study, args.cache, args.output)
            if args.action == "save"
            else verify(study, args.output)
        )
        print(
            json.dumps(
                {k: v for k, v in result.items() if k != "original_decisions_with_repeated_test"},
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
