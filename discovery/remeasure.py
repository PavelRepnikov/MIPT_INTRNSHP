"""Trace both selected kit programs when the initial image lacks a target."""

import argparse
import csv
import hashlib
import tempfile
from pathlib import Path

from evaluator import protocol, recording, sandbox
from evaluator import simulator as sim
from evaluator.rollout import Episode
from experiments import records
from search import logs

from . import closed_loop, estimates, export, movies, probes, results
from . import design as d

PLAN = d.HERE / "REMEASURE.md"
OUT = movies.OUT / "remeasure"
FILMS = (117, 96)
RETURNS = {"kits-local-10.1": (89, 129), "kits-prefix-04.0": (77, 104)}
# These two programs use only one vision API. The return markers come from
# execution.instrument. Neither of the two diagnostic packets controls a replay.
OBSERVER = b"""
_base_robot = robot
_before_trace = act
class _MeasuredPiece:
    def __getattr__(self, name):
        return getattr(_base_robot, name)
    def landmarks(self, obs, name):
        answer = _base_robot.landmarks(obs, name)
        if name != "piece" or _called:
            _called.append((2, 2))
        else:
            reading = answer or {}
            _called.append(tuple(1 if reading.get(k) is not None else -1
                                 for k in ("pose", "target")))
        return answer
robot = _MeasuredPiece()
_called = []
def act(obs):
    global __note
    _called.clear()
    action = _before_trace(obs)
    __note = (*__note, *(_called[-1] if _called else (0, 0)))
    return action
"""


def schedule():
    journal = logs.read(results.DATA / "journal.json")
    jobs = [j for j in closed_loop.schedule() if j["task"] == "kits" and j["primary"]]
    report = logs.read(estimates.OUT)
    d.check(records.file_hash(estimates.TABLE) == report["table"], "archived reset audit")
    d.check(report["test"] == journal["receipt"], "same pilot")
    with estimates.TABLE.open(newline="") as file:
        by_index = {
            int(row["index"]): row
            for row in csv.DictReader(file)
            if row["task"] == "kits" and row["phase"] == "test"
        }
    d.check(set(by_index) == set(range(128)), "all kit starts")
    indices = [i for i, row in by_index.items() if row["target"] == "False"]
    d.check(len(indices) == 19 and set(FILMS) <= set(indices), "19 missing targets")
    lookup = {(j["index"], j["primary"]): j for j in jobs}
    programs = {}
    for arm in d.ARMS:
        name, source = export.rebuild(journal, "kits", arm=arm)
        marked, lines = movies.return_sites({"version": name}, source)
        d.check(set(RETURNS[name]) <= set(lines), "planned branches")
        programs[arm] = (name, sandbox.identifier(source), marked + OBSERVER, lines)
    for i in sorted(indices):
        r = by_index[i]
        for arm in d.ARMS:
            job = lookup[i, arm]
            name, policy, source, lines = programs[arm]
            d.check(
                (job["seed"], job["version"], job["policy"], job["outcome"])
                == (int(r["seed"]), name, policy, r[arm]),
                "selected original",
            )
            yield job, source, lines, r["sensor"]


def decode(event, step, valid):
    if len(event) != 8 or event[:2] != [step, 255] or any(event[5:]):
        return None
    line, pose, target = event[2:5]
    if line * 32 not in valid or (pose, target) not in ((0, 0), (-1, -1), (1, -1), (1, 1)):
        return None
    call = [step, pose == 1, target == 1] if pose else None
    return int(line * 32), call


class Witness:
    """Compare reported fields to independent readings on the very same public bytes."""

    def __init__(self, shadow, valid):
        self.shadow = shadow
        self.valid = valid
        self.lines = []
        self.calls = []
        self.verified = True

    def observe(self, obs):
        before = self.shadow.pending
        self.shadow.observe(obs)
        if before is None or self.shadow.failed or not self.verified:
            return
        i = len(self.lines)
        events = self.shadow.events
        value = decode(events[i], i, self.valid) if len(events) == i + 1 else None
        if value is None:
            self.verified = False
            return
        line, call = value
        self.lines.append(line)
        if call is not None:
            public = protocol.decode(before, False)
            host = estimates.availability("kits", public)
            self.verified = call[1:] == [host["pose"], host["target"]]
            self.calls.append(call)

    def finish(self, actions):
        status = self.shadow.finish(actions)["status"]
        if status != "matched":
            return {"status": status}
        if not self.verified or len(self.lines) != len(actions):
            return {"status": "unverified"}
        return {"status": status, "lines": self.lines, "calls": self.calls}


def measure(root, env, source, valid, result, path):
    with probes.worker(d.TASKS["kits"], source) as shadow:
        witness = Witness(shadow, valid)
        wrapped = movies.Instrumented(env, root / "frames" / "kits", witness)
        ep = Episode(**result["episode"])
        recording.replay(wrapped, ep, result["simulator"], path)
        return witness.finish(ep.actions)


def analyze(job, ep, signal, valid):
    """Report one-based commands, preserving unavailable telemetry as missing."""
    row = {
        "index": job["index"],
        "seed": job["seed"],
        "arm": job["primary"],
        "version": job["version"],
        "record": job["record"],
        "commands": job["steps"],
        "outcome": job["outcome"],
        "lifted": ep["milestones"].get("lifted"),
        "status": signal["status"],
        "calls": None,
        "initial_missing": None,
        "first_target": None,
        "transition": None,
    }
    if signal["status"] != "matched":
        d.check(
            signal in [{"status": x} for x in ("unavailable", "diverged", "unverified")],
            "no unverified readings",
        )
        return row
    lines, calls = signal["lines"], signal["calls"]
    d.check(
        len(lines) == job["steps"] and all(type(t) is int and t in valid for t in lines),
        "complete return line evidence",
    )
    previous = -1
    for i, pose, target in calls:
        d.check(
            type(i) is int
            and previous < i < job["steps"]
            and type(pose) is bool
            and type(target) is bool
            and (pose or not target),
            "ordered kit calls",
        )
        previous = i
    row["calls"] = len(calls)
    row["initial_missing"] = bool(calls and calls[0][0] == 0 and not calls[0][2])
    if row["initial_missing"]:
        first = next((i for i, _, present in calls if present), None)
        if first is not None:
            wait, approach = RETURNS[job["version"]]
            row["first_target"] = first + 1
            row["transition"] = lines[: first + 1] == [wait] * first + [approach]
    return row


def summary(rows):
    groups = {}
    for arm in d.ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        matched = [r for r in subset if r["status"] == "matched"]
        observed = [r for r in matched if r["initial_missing"]]
        transitions = [r for r in observed if r["transition"]]
        groups[arm] = {
            "n": len(subset),
            "verified": len(matched),
            "initial_missing": len(observed),
            "new_target": sum(r["first_target"] is not None for r in observed),
            "approach": len(transitions),
            "then_lifted": sum((r["lifted"] or 0) > r["first_target"] for r in transitions),
            "then_succeeded": sum(r["outcome"] == "success" for r in transitions),
        }
    return groups


def clip(path, row, result, signal):
    import imageio_ffmpeg

    frames, _ = imageio_ffmpeg.count_frames_and_secs(str(path))
    d.check(frames == row["commands"] + 1 == len(result["hand"]), "original movie length")
    return {
        **row,
        "task": "kits",
        "stage": "test",
        "case": "remeasure",
        "file": path.name,
        "sha256": records.file_hash(path),
        "hand": result["hand"],
        "milestones": result["episode"]["milestones"],
        "return_lines": signal.get("lines"),
        "camera": {
            "status": signal["status"],
            "calls": [[i, "landmarks", pose] for i, pose, _ in signal.get("calls", [])],
        },
        "estimates": signal.get("calls", []),
    }


def audit(root, folder, env=None):
    """Rebuild the table, movie metadata and record identities during offline verification."""
    dest = folder / "kits.json"
    table = folder / "cases.csv"
    saved = logs.read(dest)["signals"] if env is None else None
    rows, signals, clips = [], {}, []
    for job, source, valid, sensor in schedule():
        i, arm = job["index"], job["primary"]
        result = closed_loop.original(root, job)
        d.check(result["episode"]["reset_sensor_hash"] == sensor, "measured reset")
        path = folder / f"kits-{i:03d}-{arm}.mp4" if i in FILMS else None
        key = job["record"]
        if saved is None:
            signal = measure(root, env, source, valid, result, path)
            print(i, arm, signal["status"], flush=True)
        else:
            signal = saved[key]
        signals[key] = signal
        r = analyze(job, result["episode"], signal, valid)
        rows.append(r)
        if path is not None:
            clips.append(clip(path, r, result, signal))
    d.check(len(signals) == len(rows) == 38, "all missing-target trials")
    d.check({p.name for p in folder.glob("*.mp4")} == {c["file"] for c in clips}, "all films")
    raw = results.tabular(rows)
    report = {
        "test": logs.digest(logs.read(d.RECEIPTS["test"])),
        "plan": records.file_hash(PLAN),
        "estimates": records.file_hash(estimates.OUT),
        "code": records.file_hash(Path(__file__)),
        "table": hashlib.sha256(raw).hexdigest(),
        "summary": summary(rows),
        "signals": signals,
        "clips": clips,
    }
    if saved is None:
        with table.open("xb") as f:
            f.write(raw)
        logs.write(dest, report)
    d.check(logs.read(dest) == report and table.read_bytes() == raw, "kit evidence")
    print(report["summary"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        audit(args.root, args.out)
        return
    if args.out.exists() or args.out.is_symlink():
        parser.error("Choose a new observation directory")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    env = sim.make_env(d.TASKS["kits"], False)
    try:
        with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
            folder = Path(temp) / "remeasure"
            folder.mkdir()
            audit(args.root, folder, env)
            folder.rename(args.out)
    finally:
        env.close()


if __name__ == "__main__":
    main()
