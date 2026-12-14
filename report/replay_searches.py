"""Reexecute saved search, validation and research episodes without any provider calls."""

import argparse
import json
import tempfile
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import config, records
from search import evaluation, logs
from search.resets import MatchedStarts

from . import discovery, evidence, provenance
from .replay import fingerprint


def _check_job(root, job, cfg, env=None):
    """Fingerprint actual journal records. When requested also match every new execution."""
    search = root / "searches" / job["key"]
    trials = {}
    counts = Counter(episodes=0, actions=0, state_hashes=0, successes=0)
    for panel, _, batch, folder in discovery._batches(root, job):
        if not batch["trials"]:
            continue
        source = sandbox.load_source(logs.folder(search, batch["slot"]) / "program.py")
        if sandbox.identifier(source) != batch["policy"]:
            raise ValueError(f"{folder} has different source")
        for t in batch["trials"]:
            scene = t["seed"]
            path = folder / f"{scene}.json"
            key = path.relative_to(root).as_posix()
            reference = logs.read(path)
            digest = fingerprint(reference)
            if env is not None:
                actual = evaluation.evaluate(
                    env,
                    source,
                    scene,
                    diagnose=panel == "search" and bool(cfg.condition),
                    camera=cfg.camera_clearance,
                    entry=cfg.placement_entry,
                )
                if fingerprint(actual) != digest:
                    raise ValueError(f"Program execution differs from original at {key}")
            if key in trials:
                raise ValueError(f"Duplicate episode {key}")
            trials[key] = digest
            episode = reference["episode"]
            counts["episodes"] += 1
            counts["actions"] += len(episode["actions"])
            counts["state_hashes"] += len(episode["state_hashes"])
            counts["successes"] += int(reference["success"])
    if counts["actions"] != job["usage"]["steps"]:
        raise ValueError(f"Replay count differs at {job['key']}")
    return {"job": job["key"], **counts, "trace_sha256": logs.digest(trials)}


def _manifest(root):
    manifest, result = records.results(root)
    configs = {job.key: job.config for job in config.build(manifest["spec"]).jobs}
    return manifest["spec"]["id"], result, configs


def _totals(jobs):
    return {
        k: sum(job[k] for job in jobs) for k in ("episodes", "actions", "state_hashes", "successes")
    }


def collect(root, *, work=None):
    """Each checkout may resume its own fully checked jobs, never a partial replay."""
    name, result, configs = _manifest(root)
    previous = None
    if work:
        previous = work / name
        previous.mkdir(exist_ok=True, parents=True)
    identity = {
        "original": result["evidence"],
        "search": logs.code_hash(),
        "replay": {
            name: records.file_hash(Path(__file__).with_name(name))
            for name in ("replay_searches.py", "discovery.py", "replay.py")
        },
    }
    jobs, elapsed = [], 0.0
    for i, job in enumerate(result["jobs"], 1):
        save = previous / f"{i:04d}.json" if previous else None
        cfg = configs[job["key"]]
        print(f"{name} {i}/{len(configs)} {job['key']}", flush=True)
        if save and save.exists():
            saved = logs.read(save)
            if saved["identity"] != identity or saved["checked"] != _check_job(root, job, cfg):
                raise ValueError("Replay checkpoint does not match implementation or records")
            measured = saved["seconds"]
            checked = saved["checked"]
        else:
            start = time.monotonic()
            path = root / "panels" / cfg.task
            with closing(MatchedStarts(sim.make_env(cfg.task, False), path, replay=True)) as env:
                checked = _check_job(root, job, cfg, env)
            measured = time.monotonic() - start
            if save:
                logs.write(save, {"identity": identity, "checked": checked, "seconds": measured})
        jobs.append(checked)
        elapsed += measured
    return {
        "id": name,
        "original": result["evidence"],
        "jobs": jobs,
        "totals": _totals(jobs),
        "simulation_s": round(elapsed, 3),
    }


def verify(root, saved):
    """Check receipt coverage against the archived evidence. This does not start physics."""
    name, result, configs = _manifest(root)
    jobs = [_check_job(root, j, configs[j["key"]]) for j in result["jobs"]]
    if (
        saved["id"] != name
        or saved["original"] != result["evidence"]
        or saved["jobs"] != jobs
        or saved["totals"] != _totals(jobs)
    ):
        raise ValueError(f"Replay receipt for {name} differs from original records")
    return saved["totals"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+", help="search journals only")
    parser.add_argument("--work", type=Path, help="keep a checkpoint after each verified search")
    dest = parser.add_mutually_exclusive_group()
    dest.add_argument("--output", type=Path, help="write a new replay receipt")
    dest.add_argument("--reference", type=Path, help="compare with a prior receipt")
    args = parser.parse_args()
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    checks = {}
    for archive in args.archives:
        with tempfile.TemporaryDirectory() as work:
            root = Path(work) / "study"
            checked = evidence.unpack(archive, root)
            name = checked.get("experiment")
            if not name or name in checks:
                raise ValueError("Provide each distinct search archive once")
            provenance.proposals(root, logs.read(root / "manifest.json"))
            saved = collect(root, work=args.work)
            counts = verify(root, saved)
            if any(checked["verified"][k] != v for k, v in counts.items()):
                raise ValueError("Replay missed an episode")
            checks[name] = saved
            print(name, counts, flush=True)
    if args.reference:
        original = logs.read(args.reference)["studies"]
        for name, result in checks.items():
            if name not in original or original[name] != {
                **result,
                "simulation_s": original[name]["simulation_s"],
            }:
                raise ValueError(f"Reexecution differed for {name}")
    if args.output:
        receipt = {"studies": checks}
        with args.output.open("x") as stream:
            json.dump(
                {**receipt, "checksum": logs.digest(receipt)}, stream, indent=2, allow_nan=False
            )
            stream.write("\n")
    print(_totals([study["totals"] for study in checks.values()]))


if __name__ == "__main__":
    main()
