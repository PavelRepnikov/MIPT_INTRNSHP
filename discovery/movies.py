"""Replay predeclared examples and check which camera estimators ran in motion."""

import argparse
import hashlib
import tempfile
from pathlib import Path

from evaluator import recording, sandbox
from evaluator import simulator as sim
from evaluator.rollout import Episode
from search import logs
from search.resets import MatchedStarts

from . import collect, evolution, probes, registry
from . import design as d
from .design import check

OUT = d.HERE / "movies"
APIS = ("landmarks", "track_peg", "track_piece", "hook", "point_cloud", "box_pose")
# The measured source runs only in the second sandbox. Each helper's presence
# (+1 return, -1 absent) is read on accepted steps. No control values are set.
OBSERVE = b"""
_saved_robot = robot
_signal_names = ("landmarks","track_peg","track_piece","hook","point_cloud","box_pose")
_signal_counts = [0]*6
class _Facade:
    def __getattr__(self,key):
        f=getattr(_saved_robot,key)
        if key not in _signal_names:
            return f
        def read(*a,**kw):
            value=f(*a,**kw)
            _signal_counts[_signal_names.index(key)]=1 if value is not None else -1
            return value
        return read
robot=_Facade()
_measured_act=act
def act(obs):
    _signal_counts[:]=[0]*6
    value=_measured_act(obs)
    if any(_signal_counts):
        trace(255,*_signal_counts)
    else:
        trace()
    return value
"""


class Instrumented(MatchedStarts):
    """Match the original reset and copy only public inputs to the diagnostic worker."""

    def __init__(self, env, path, observer):
        super().__init__(env, path, replay=True)
        self.observer = observer

    def reset(self, **kwargs):
        obs, info = super().reset(**kwargs)
        self.observer.observe(obs)
        return obs, info

    def step(self, action):
        row = self.env.step(action)
        self.observer.observe(sim.observe(row[0], False))
        return row


def selected_cases(values):
    flags = {a: [r["result"] == "success" for r in values[a]] for a in d.ARMS}
    pairs = list(zip(flags["local"], flags["transfer"], strict=True))
    output = []
    for target, label in (((False, True), "gain"), ((True, False), "loss")):
        if target in pairs:
            output.append((pairs.index(target), label))
    if not output:
        for target, label in (((True, True), "both"), ((False, False), "neither")):
            if target in pairs:
                output.append((pairs.index(target), label))
    return sorted(output)


def scheduled(root, key):
    plan, _, prior = registry.context("test")
    prior["test"] = logs.read(d.RECEIPTS["test"])
    choices = registry.load(root, "test", key, prior)
    rows = registry.history_for(root, "test", key, prior)
    sources = evolution.materialize(rows)
    cases = []
    for index, kind in selected_cases(choices["outcomes"]):
        seed = plan["layouts"][key]["test"][index]
        for arm in d.ARMS:
            name = choices["selected"][arm]
            if name is None:
                continue
            source = sources[name]
            pid = sandbox.identifier(source)
            path = collect.path_for(root / "test" / key, pid, seed)
            item = logs.read(path)
            check(item["binding"]["previous"] == prior["test"]["previous"], "sealed episode")
            if item["result"] is None:
                continue
            ep = item["result"]["episode"]
            check(ep["outcome"] == choices["outcomes"][arm][index]["result"], "example score")
            check(item["result"]["policy"] == pid and ep["seed"] == seed, "example and reset")
            cases.append(
                (
                    {
                        "task": key,
                        "index": index,
                        "case": kind,
                        "arm": arm,
                        "seed": seed,
                        "version": name,
                        "policy": pid,
                        "record": logs.digest(item),
                        "commands": len(ep["actions"]),
                        "outcome": ep["outcome"],
                        "milestones": ep["milestones"],
                    },
                    source,
                    item["result"],
                )
            )
    return cases


def measurements(data):
    if data["status"] != "matched":
        return {"status": data["status"], "calls": []}
    calls = []
    for step, tag, *vals in data["events"]:
        if tag != 255 or len(vals) != len(APIS) or not set(vals) <= {-1.0, 0.0, 1.0}:
            return {"status": "unavailable", "calls": []}
        calls.extend([step, api, bool(v == 1)] for api, v in zip(APIS, vals, strict=True) if v)
    return {"status": "matched", "calls": calls}


def film(root, key, env, case, source, result, path):
    with probes.worker(d.TASKS[key], source + OBSERVE) as observer:
        observed = Instrumented(env, root / "frames" / key, observer)
        ep = Episode(**result["episode"])
        recording.replay(observed, ep, result["simulator"], path)
        usage = measurements(observer.finish(ep.actions))
    return {
        **case,
        "camera": usage,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def build(root, key, folder):
    paths = scheduled(root, key)
    folder.mkdir(exist_ok=True, parents=True)
    receipt = folder / (key + ".json")
    check(not receipt.exists(), "fresh movie set")
    env = sim.make_env(d.TASKS[key], False)
    clips = {}
    records = []
    try:
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            for case, source, result in paths:
                clip = case["record"]
                if clip not in clips:
                    fn = f"{key}-{case['index']:03d}-{case['arm']}.mp4"
                    path = Path(temp) / fn
                    check(not (folder / fn).exists(), "new recording")
                    clips[clip] = film(root, key, env, case, source, result, path)
                    print(path.name, case["outcome"], clips[clip]["camera"]["status"], flush=True)
                records.append({**clips[clip], **case})
            for path in Path(temp).glob("*.mp4"):
                path.rename(folder / path.name)
    finally:
        env.close()
    logs.write(receipt, {"clips": records})


def verify(root, key, folder):
    import imageio_ffmpeg

    planned = scheduled(root, key)
    records = logs.read(folder / (key + ".json"))["clips"]
    seen = {}
    for (case, _, _), row in zip(planned, records, strict=True):
        check(all(row[k] == v for k, v in case.items()), "movie choice")
        fn = f"{key}-{case['index']:03d}-{case['arm']}.mp4"
        check(row["file"] == seen.setdefault(row["record"], fn), "movie mapping")
        path = folder / row["file"]
        check(hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], "film digest")
        n, _ = imageio_ffmpeg.count_frames_and_secs(str(path))
        check(n == row["commands"] + 1, "frame count")
        for t, api, _ in row["camera"]["calls"]:
            check(0 <= t < row["commands"] and api in APIS, "observer event")
    check({p.name for p in folder.glob(key + "-*.mp4")} == set(seen.values()), "movie coverage")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--task", choices=d.TASKS)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        if not args.task:
            parser.error("Use a separate process per task when filming")
        build(args.root, args.task, args.out)
    for k in (args.task,) if args.task else d.TASKS:
        print(k, len(verify(args.root, k, args.out)), "assignments verified")


if __name__ == "__main__":
    main()
