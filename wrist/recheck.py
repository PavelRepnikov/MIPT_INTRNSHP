"""Cross-check live observations by inspecting the prior frame in an action replay.

No provider is used. Privileged quantities from this analysis never flow into
the registered request code. A second implementation knows the entire driver
sequence, so it can sample at the placement tick before taking the step.
"""

import argparse
import json
from collections import Counter
from contextlib import closing
from pathlib import Path

from evaluator import simulator as sim
from report import entry_feedback, peg_signal
from search import logs
from study import design

from . import capture, protocol


def projected(sample):
    fields = {}
    if sample["reason"] == "measured":
        for key in ("wrist", "rigid"):
            fields[key] = tuple(sample[key]["offset"])
    return entry_feedback.Entry(sample["entry"], sample["reason"], **fields)


def check(root, cache, *, demo):
    manifest = logs.read(root / "manifest.json")
    plan = protocol.schedule(demo=demo)
    if manifest["identity"]["plan"] != plan:
        raise ValueError("Unexpected search plan")
    stage = root / "search"
    logs.read(stage / "seal.json")
    cache.mkdir(exist_ok=True, parents=True)
    counts = Counter()
    with logs.locked(cache), closing(sim.make_env(sim.PEG, False)) as env:
        replay = peg_signal.Replay(env, stage / sim.PEG, replay=True)
        for job in design.jobs(plan):
            for slot in range(1, job.slots + 1):
                folder = logs.folder(stage / job.key, slot)
                decision = logs.read(folder / "decision.json")
                for trial in decision["trials"]:
                    path = folder / f"{trial['seed']}.json"
                    original = logs.read(path)
                    online = capture.verify_entry(original)
                    if online != capture.decode(trial[capture.FIELD]):
                        raise ValueError("Decision differs from its trial")
                    digest = logs.digest(original)
                    target = cache / f"{digest}.json"
                    if not target.exists():
                        value = replay.run(path, original)
                        logs.write(target, {"record": digest, "sample": value})
                    data = logs.read(target)
                    other = projected(data["sample"])
                    if data["record"] != digest or online != other:
                        raise ValueError(f"Different command-boundary observation in {path}")
                    counts["episodes"] += 1
                    counts["actions"] += len(original["episode"]["actions"])
                    counts[online.reason] += 1
            print(job.key, counts["episodes"], flush=True)
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--rehearsal", type=Path)
    args = parser.parse_args()
    root = args.rehearsal or protocol.ROOT
    print(json.dumps(check(root, args.cache, demo=args.rehearsal is not None), indent=2))


if __name__ == "__main__":
    main()
