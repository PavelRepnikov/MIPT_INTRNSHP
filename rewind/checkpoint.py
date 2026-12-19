"""Persist one ordered supplemental measurement at a time outside publication paths."""

from experiments.records import ActiveTimer
from search import logs

from . import design as d


def directory(dest, published):
    if dest.resolve() == published.resolve():
        return d.ROOT / "checks" / published.name
    return dest.with_name(dest.name + ".work")


def measure(folder, binding, jobs, produce, label):
    """Reuse completed rows only for the identical method, data and ordered jobs."""
    folder.mkdir(exist_ok=True, parents=True)
    d.require(not folder.is_symlink() and jobs, "checkpoint folder and schedule")
    identity = logs.digest([binding, jobs])
    with logs.locked(folder):
        header = folder / "schedule.json"
        if not header.exists():
            d.require(not any(folder.glob("trial*.json")), "unbound checkpoints")
            logs.write(header, {"schedule": identity})
        d.require(logs.read(header) == {"schedule": identity}, "checkpoint schedule")
        results = [None] * len(jobs)
        pending = []
        paths = [folder / f"trial{i:05}.json" for i in range(len(jobs))]
        for i, path in enumerate(paths):
            d.require(not path.is_symlink(), "checkpoint path")
            if not path.exists():
                pending.append(i)
                continue
            row = logs.read(path)
            d.require(
                (row["schedule"], row["index"]) == (identity, i) and row["result"] is not None,
                "checkpoint identity",
            )
            results[i] = row["result"]
        done = len(jobs) - len(pending)
        print(f"{label} · {done}/{len(jobs)} already saved", flush=True)
        if pending:
            with ActiveTimer(folder) as timer:
                stream = produce([jobs[i] for i in pending])
                for i, result in zip(pending, stream, strict=True):
                    d.require(result is not None, "completed measurement")
                    logs.write(paths[i], {"schedule": identity, "index": i, "result": result})
                    results[i] = result
                    timer.checkpoint()
                    done += 1
                    if done % 25 == 0 or done == len(jobs):
                        print(f"{label} · {done}/{len(jobs)}", flush=True)
        timing = logs.read(folder / "timing.json")
        return results, timing["active_s"], timing["partial"] or timing["running"]
