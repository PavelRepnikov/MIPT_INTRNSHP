"""Replay predeclared examples and check which camera estimators ran in motion."""

import argparse
import hashlib
import tempfile
from contextlib import ExitStack
from pathlib import Path

from evaluator import recording, sandbox
from evaluator import simulator as sim
from evaluator.rollout import Episode
from search import logs
from search.resets import MatchedStarts

from . import collect, evolution, examples, probes, program, registry
from . import design as d
from .design import check

OUT = d.HERE / "movies"
APIS = ("landmarks", "track_peg", "track_piece", "hook", "point_cloud", "box_pose")
# The measured source runs only in the second sandbox. Each helper's presence
# (+1 return, -1 absent) is read on accepted steps. No control values are set.
CAMERA = b"""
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
"""
OBSERVE = (
    CAMERA
    + b"""_measured_act=act
def act(obs):
    _signal_counts[:]=[0]*6
    value=_measured_act(obs)
    if any(_signal_counts):
        trace(255,*_signal_counts)
    else:
        trace()
    return value
"""
)


class Instrumented(MatchedStarts):
    """Match the original reset and copy only public inputs to the diagnostic worker."""

    def __init__(self, env, path, *observers):
        super().__init__(env, path, replay=True)
        self.observers = observers

    def reset(self, **kwargs):
        obs, info = super().reset(**kwargs)
        for observer in self.observers:
            observer.observe(obs)
        return obs, info

    def step(self, action):
        row = self.env.step(action)
        obs = sim.observe(row[0], False)
        for observer in self.observers:
            observer.observe(obs)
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


def spec(key, rows, choices, revisions):
    if revisions:
        pair = examples.choose(key, rows, examples.load())
        if pair:
            label, a, b = pair
            for role, trial in (("leader", a), ("revision", b)):
                yield (
                    role,
                    int(trial["index"]),
                    label,
                    trial["stage"],
                    trial["version"],
                    trial["outcome"],
                    trial["record"],
                )
        return
    for index, kind in selected_cases(choices["outcomes"]):
        for arm in d.ARMS:
            name = choices["selected"][arm]
            if name is not None:
                yield (
                    arm,
                    index,
                    kind,
                    "test",
                    name,
                    choices["outcomes"][arm][index]["result"],
                    None,
                )


def closures(actions):
    """Zero-based first close commands after a non-closing command or reset."""
    return [i for i, a in enumerate(actions) if a[-1] < 0 and (not i or actions[i - 1][-1] >= 0)]


def retry_cases(root, choices):
    """Exploratory examples. Include both tested siblings whenever either closed twice."""
    roles = ("local_v0", "local")
    selected = choices["selected"]
    check([selected[k] for k in roles] == ["kits-local-10.0", "kits-local-10.1"], "kit siblings")
    seen = {}
    examples_to_show = set()
    for r in examples.load():
        if r["stage"] != "test" or r["task"] != "kits" or r["assignment"] not in roles:
            continue
        role, index = r["assignment"], int(r["index"])
        check((role, index) not in seen and r["version"] == selected[role], "one kit trial")
        path = collect.path_for(root / "test" / "kits", r["policy"], int(r["seed"]))
        item = logs.read(path)
        check(logs.digest(item) == r["record"], "original kit record")
        if len(closures(item["result"]["episode"]["actions"])) > 1:
            examples_to_show.add(index)
        seen[role, index] = r["record"]
    check(
        set(seen) == {(role, i) for role in roles for i in range(d.SIZES["test"])}, "all kit starts"
    )
    for i in sorted(examples_to_show):
        for role in roles:
            yield (
                role,
                i,
                "retry",
                "test",
                selected[role],
                choices["outcomes"][role][i]["result"],
                seen[role, i],
            )


def scheduled(root, key, revisions=False, retries=False):
    plan, _, prior = registry.context("test")
    prior["test"] = logs.read(d.RECEIPTS["test"])
    choices = registry.load(root, "test", key, prior)
    rows = registry.history_for(root, "test", key, prior)
    sources = evolution.materialize(rows)
    cases = []
    check(not retries or (key == "kits" and not revisions), "kit retry panel")
    selected = retry_cases(root, choices) if retries else spec(key, rows, choices, revisions)
    for arm, index, kind, stage, name, outcome, expected in selected:
        check(stage in (("prefix", "fork") if revisions else ("test",)), "movie stage")
        seed = plan["layouts"][key]["train" if revisions else "test"][index]
        source = sources[name]
        pid = sandbox.identifier(source)
        path = collect.path_for(root / stage / key, pid, seed)
        item = logs.read(path)
        check(item["binding"]["previous"] == prior[stage]["previous"], "sealed episode")
        if expected is not None:
            check(expected == logs.digest(item), "recorded example")
        if item["result"] is None:
            continue
        ep = item["result"]["episode"]
        check(ep["outcome"] == outcome, "example score")
        check(item["result"]["policy"] == pid and ep["seed"] == seed, "example and reset")
        cases.append(
            (
                {
                    "task": key,
                    "stage": stage,
                    "index": index,
                    "case": kind,
                    "arm": arm,
                    "seed": seed,
                    "version": name,
                    "policy": pid,
                    "record": logs.digest(item),
                    "commands": len(ep["actions"]),
                    **({"close_at": closures(ep["actions"])} if retries else {}),
                    "outcome": ep["outcome"],
                    "milestones": ep["milestones"],
                    "hand": item["result"]["hand"],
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


def return_sites(case, source):
    """Post-test illustration only. The original controller bytes stay untouched."""
    from . import execution

    v = int(case["version"].split(".")[-1])
    header = program.HEADER.format(v=v).encode()
    check(source.startswith(header), "original observer preamble")
    return execution.instrument(source[len(header) :].decode("utf-8"), v)


def film(root, key, env, case, source, result, path):
    from . import execution

    sites = (
        return_sites(case, source) if case["stage"] != "test" or case["case"] == "retry" else None
    )
    with ExitStack() as stack:
        observer = stack.enter_context(probes.worker(d.TASKS[key], source + OBSERVE))
        extra = [stack.enter_context(probes.worker(d.TASKS[key], sites[0]))] if sites else []
        observed = Instrumented(env, root / "frames" / key, observer, *extra)
        ep = Episode(**result["episode"])
        recording.replay(observed, ep, result["simulator"], path)
        usage = measurements(observer.finish(ep.actions))
        lines = (
            execution.decode(extra[0].finish(ep.actions), sites[1], len(ep.actions))
            if sites
            else None
        )
    return {
        **case,
        "camera": usage,
        "return_lines": lines,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def build(root, key, folder, *, revisions=False, retries=False):
    paths = scheduled(root, key, revisions, retries)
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


def verify(root, key, folder, *, revisions=False, retries=False):
    import imageio_ffmpeg

    planned = scheduled(root, key, revisions, retries)
    records = logs.read(folder / (key + ".json"))["clips"]
    seen = {}
    for (case, source, _), row in zip(planned, records, strict=True):
        check(all(row[k] == v for k, v in case.items()), "movie choice")
        fn = f"{key}-{case['index']:03d}-{case['arm']}.mp4"
        check(row["file"] == seen.setdefault(row["record"], fn), "movie mapping")
        path = folder / row["file"]
        check(hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], "film digest")
        n, _ = imageio_ffmpeg.count_frames_and_secs(str(path))
        check(n == row["commands"] + 1, "frame count")
        check(len(row["hand"]) == n, "state per frame")
        if row["return_lines"] is not None:
            check(
                (revisions or retries) and len(row["return_lines"]) == row["commands"],
                "return coverage",
            )
            _, allowed = return_sites(case, source)
            check(all(type(t) is int and t in allowed for t in row["return_lines"]), "return site")
        check(row["camera"]["status"] in {"matched", "unavailable", "diverged"}, "camera status")
        check(not row["camera"]["calls"] or row["camera"]["status"] == "matched", "confirmed calls")
        for t, api, _ in row["camera"]["calls"]:
            check(0 <= t < row["commands"] and api in APIS, "observer event")
    check({p.name for p in folder.glob(key + "-*.mp4")} == set(seen.values()), "movie coverage")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--task", choices=d.TASKS)
    panel = parser.add_mutually_exclusive_group()
    panel.add_argument(
        "--revisions", action="store_true", help="Illustrative before/after training examples"
    )
    panel.add_argument(
        "--retries", action="store_true", help="Repeated closing attempts by the two kit siblings"
    )
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.retries:
        if args.task not in ("kits", None):
            parser.error("Retries concern only kits")
        args.task = "kits"
    folder = args.out / ("revisions" if args.revisions else "retries" if args.retries else "")
    options = {"revisions": args.revisions, "retries": args.retries}
    if not args.verify:
        if not args.task:
            parser.error("Use a separate process per task when filming")
        build(args.root, args.task, folder, **options)
    for k in (args.task,) if args.task else d.TASKS:
        print(k, len(verify(args.root, k, folder, **options)), "assignments verified")


if __name__ == "__main__":
    main()
