"""Run one published model variant on a user-specified layout without API access."""

import argparse
import json
from pathlib import Path

from discovery import program, sensors
from discovery.design import TASKS, check
from evaluator import recording, sandbox
from evaluator import simulator as sim
from evaluator.rollout import Episode
from search import logs
from search.resets import MatchedStarts

from . import check as independent
from . import plan, signals


def lookup(files, unit, version):
    data = files["manifest.json"]["design"]["units"][unit]
    task = data["task"]
    rows = files[f"{unit}/fork/{task}/seal.json"]["data"]["rows"]
    if version in plan.ARMS:
        version = files["choices.json"]["choices"][unit]["new"][version]
    eligible = {v["name"]: (r, v) for r in rows.values() for v in r["versions"]}
    check(version in eligible, "choose an accepted version among " + ", ".join(eligible))
    row, v = eligible[version]
    check(program.inspect(row["text"]) == row["code"], "same static inspection")
    bind = program.bind if row["arm"] == "anchor" else signals.bind
    source = bind(row["text"], v["v"])
    check(sandbox.identifier(source) == v["policy"], "exact published Python source")
    return task, version, source


def demo(case, version, seed, dest, video=True):
    independent.verify()
    files = logs.read(plan.HERE / "results/journal.json")["files"]
    unit = next(
        p for p, u in files["manifest.json"]["design"]["units"].items() if u["case"] == case
    )
    task, version, source = lookup(files, unit, version)
    check(0 <= seed < 2**31, "valid seed")
    check(not dest.exists() and not dest.is_symlink(), "choose an unused demo directory")
    dest.mkdir(parents=True)
    (dest / "program.py.txt").write_bytes(source)
    (dest / "starts").mkdir()
    env = sim.make_env(TASKS[task], False)
    try:
        result = sensors.evaluate(MatchedStarts(env, dest), source, seed, probe=True)
        logs.write(dest / "episode.json", result)
        ep = Episode(**result["episode"])
        recording.replay(
            MatchedStarts(env, dest, replay=True),
            ep,
            result["simulator"],
            dest / "video.mp4" if video else None,
        )
        report = {
            "unit": unit,
            "version": version,
            "task": ep.task,
            "seed": seed,
            "outcome": ep.outcome,
            "steps": len(ep.actions),
            "events": ep.milestones,
            "self_report": signals.read(result) if version[0] not in "AB" else None,
            "policy": result["policy"],
            "scope": "standalone demo",
            "episode": logs.digest(result),
        }
        logs.write(dest / "summary.json", report)
        return report
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, choices=range(1, 11), required=True)
    parser.add_argument(
        "--version",
        default="paired",
        help="Use standard or paired for the frozen selection, or a version such as C.0",
    )
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-video", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            demo(args.case, args.version, args.seed, args.out, not args.no_video),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
