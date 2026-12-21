"""Check a cited intervention on the pre-specified training example, after search is closed."""

import argparse
import json
import multiprocessing
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from discovery import activation, collect, movies, probes, program
from discovery import design as d
from discovery.design import check
from evaluator import protocol, recording, sandbox
from evaluator.rollout import Episode
from experiments import records
from search import logs

from . import _sites, journal, plan

OUT = plan.HERE / "probe.json"
HEAD = (
    activation.HEAD
    + b"""
def __seen_v(i, value):
    __helper_entry(i)
    return value
"""
)
# On step zero also retain any reads made during module initialization.
TAIL = b"""
__marked_act = act
def act(obs):
    global __note
    command = __marked_act(obs)
    __note = (255, *__hits)
    __hits[:] = [0]*6
    return command
"""


def mark(text):
    """No untrusted Python is parsed or executed in the host process."""
    raw = program.bind(text, 1)
    header = program.HEADER.format(v=1).encode()
    try:
        job = subprocess.run(
            [sys.executable, "-IBS", _sites.__file__],
            env={},
            input=raw[len(header) :],
            stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            timeout=4,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None, []
    if job.returncode:
        return None, []
    data = json.loads(job.stdout)
    source = header + HEAD + data["text"].encode() + TAIL
    if not data["sites"] or len(source) + len(probes.SUFFIX) > protocol.MAX_SOURCE:
        return None, []
    return source, data["sites"]


def choose(row):
    """The first shared change in command, otherwise the first case with actions from both."""
    a, b = row["versions"][:2]
    choices = []
    for i, step in enumerate(row["first_move_diff"][0]):
        n = min(v["train"][i]["steps"] for v in (a, b))
        if n and step is not None and step < n:
            return i, step
        if n:
            choices.append(i)
    return (choices[0] if choices else None), None


def jobs(root):
    for i in journal.REPEATS:
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            for name, row in journal.stage(base, "fork", task)["data"]["rows"].items():
                if row["reuse"]["status"] != "paired":
                    continue
                v = row["versions"][1]
                scene, difference = choose(row)
                seed = digest = None
                if scene is not None:
                    seed = logs.read(base / "manifest.json")["panels"][task]["train"][scene]
                    path = journal.episode_path(base, "fork", task, v["policy"], seed)
                    packet = logs.read(path)
                    digest = logs.digest(packet)
                    ep = packet["result"]["episode"]
                    check(
                        (ep["seed"], len(ep["actions"])) == (seed, v["train"][scene]["steps"]),
                        "probe input scene",
                    )
                check(
                    v["policy"] == sandbox.identifier(program.bind(row["text"], 1)),
                    "original V1 controller",
                )
                yield (
                    {
                        "repeat": i,
                        "task": task,
                        "program": name,
                        "scene": scene,
                        "source_id": row["reuse"]["source"],
                        "first_difference": difference,
                        "actions": v["train"][scene]["steps"] if scene is not None else 0,
                        "seed": seed,
                        "policy": v["policy"],
                        "record": digest,
                    },
                    row["text"],
                )


def measure(root, job, text):
    start = time.monotonic()
    code, sites = mark(text)
    result = {"job": job, "sites": sites, "status": "unavailable", "events": [], "steps": 0}
    if job["scene"] is None:
        result["status"] = "no_shared_commands"
    elif code is not None:
        base = journal.folder(root, job["repeat"])
        task = job["task"]
        data = logs.read(journal.episode_path(base, "fork", task, job["policy"], job["seed"]))
        check(logs.digest(data) == job["record"], "frozen training record")
        item = data["result"]
        ep = Episode(**item["episode"])
        with probes.worker(d.TASKS[task], code) as shadow:
            env = movies.Instrumented(collect._env, base / "frames" / task, shadow)
            recording.replay(env, ep, item["simulator"])
            report = shadow.finish(ep.actions)
        result["steps"] = len(ep.actions)
        if report["status"] != "matched" or activation.decode(
            report["events"], len(ep.actions), list(range(len(sites)))
        ):
            result.update(status=report["status"], events=report["events"])
    result["seconds"] = time.monotonic() - start
    return result


def interpret(item):
    sites = item["sites"]
    status = item["status"]
    output = {
        "status": status,
        "condition": None,
        "entered": None,
        "read": None,
        "sites": sites,
        "direct_one_site": False,
    }
    kinds = [s["kind"] for s in sites]
    output["direct_one_site"] = kinds.count("eq1") == 1 and "other" not in kinds
    if status != "matched":
        check(
            status in ("no_shared_commands", "unavailable", "diverged") and not item["events"],
            "no evidence from a divergent worker",
        )
        return output
    decoded = activation.decode(item["events"], item["steps"], list(range(len(sites))))
    check(decoded is not None, "complete command-by-command observations")
    details = [{**site, **decoded["entries"][i]} for i, site in enumerate(sites)]
    output["sites"] = details
    for key, roles in [
        ("condition", ("eq1",)),
        ("entered", ("entered",)),
        ("read", ("eq1", "eq2", "other")),
    ]:
        subset = [s for s in details if s["kind"] in roles]
        if subset:
            output[key] = any(s["steps"] for s in subset)
            output[key + "_at"] = min((s["first"] for s in subset if s["steps"]), default=None)
    return output


def context(root):
    return {
        "fork": journal.receipt(root, "fork"),
        "evaluator": logs.code_hash(),
        "marked_copy": records.file_hash(Path(_sites.__file__)),
        "probe": records.file_hash(Path(__file__)),
    }


def run(root, work, workers):
    signature = context(root)
    work.mkdir(parents=True, exist_ok=True)
    allocation = list(jobs(root))
    results = []
    with logs.locked(work):
        binding = work / "binding.json"
        if not binding.exists():
            check({p.name for p in work.iterdir()} == {".lock"}, "empty verification directory")
            logs.write(binding, signature)
        check(logs.read(binding) == signature, "same probe")
        for task in plan.SPEC.tasks:
            todo = []
            for job, text in allocation:
                if job["task"] != task:
                    continue
                path = work / (logs.digest(job) + ".json")
                if not path.exists():
                    todo.append((job, text, path))
            if todo:
                with ProcessPoolExecutor(
                    max_workers=workers,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=collect.initialize,
                    initargs=(task,),
                ) as pool:
                    pending = [
                        (pool.submit(measure, root, job, text), path) for job, text, path in todo
                    ]
                    for future, path in pending:
                        item = future.result()
                        interpret(item)
                        logs.write(path, item)
                        print(item["job"]["program"], item["status"], flush=True)
        for job, text in allocation:
            result = logs.read(work / (logs.digest(job) + ".json"))
            check(job == result["job"] and mark(text)[1] == result["sites"], "probe assignment")
            interpret(result)
            results.append(result)
    return {**signature, "results": results}


def verify(root, document):
    signature = context(root)
    check({k: document[k] for k in signature} == signature, "frozen diagnostic code")
    counts = Counter()
    for (job, text), item in zip(jobs(root), document["results"], strict=True):
        check((item["job"], item["sites"]) == (job, mark(text)[1]), "probe coverage and sites")
        check(item["steps"] == (job["actions"] if item["sites"] else 0), "probe length")
        check((item["status"] == "no_shared_commands") == (job["scene"] is None), "joint action")
        details = interpret(item)
        counts[item["status"]] += 1
        for key in ("condition", "entered", "read", "direct_one_site"):
            counts[key] += int(details[key] is True)
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--work", type=Path)
    mode.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.work:
        check(not args.output.exists(), "new diagnostic file")
        data = run(args.root, args.work, args.workers)
        verify(args.root, data)
        logs.write(args.output, data)
    print(verify(args.root, logs.read(args.output)))


if __name__ == "__main__":
    main()
