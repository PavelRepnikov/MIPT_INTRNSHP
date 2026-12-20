"""Check ToolHang worker exits by replaying the recorded inputs under the same CPU limit."""

import argparse
import math
import os
import resource
import select
import subprocess
import time
from pathlib import Path

from evaluator import protocol, recording, rollout, sandbox
from evaluator import simulator as sim
from search import logs
from study import register

from . import design as d
from . import movies, probes, readings, sensors

OUT = d.HERE / "runtime.json"
PROGRAMS = [f"hang-prefix-{t:02d}.{v}" for t in (3, 4) for v in range(3)]


class Witness:
    """Send only public frames to the original source. Discard every reply after comparison."""

    def __init__(self, process, source, episode):
        self.reader = process.stdout.fileno()
        self.writer = process.stdin.fileno()
        self.header = protocol.LENGTH.pack(len(source)) + source
        self.actions = episode.actions
        self.stop = len(self.actions) + int(episode.error_type == "CandidateExited")
        self.elapsed = 0.0
        self.matched = 0
        self.status = "finished"

    def observe(self, obs):
        if self.status != "finished" or self.matched >= self.stop:
            return
        started = time.monotonic()
        try:
            budget = sandbox.POLICY_SECONDS - self.elapsed
            if budget <= 0:
                self.status = "timeout"
                return
            with rollout._deadline(min(sensors.LIMIT, budget)):
                data = self.header + rollout.sensor_frame(obs, False)
                self.header = b""
                reply = probes.packet(self.reader, self.writer, memoryview(data))
            if self.matched >= len(self.actions):
                self.status = "one_more_reply"
            elif reply != self.actions[self.matched]:
                self.status = "diverged"
            else:
                self.matched += 1
        except (BrokenPipeError, EOFError):
            self.status = "exit"
        except ValueError:
            self.status = "invalid"
        except rollout._Deadline:
            self.status = "timeout"
        finally:
            self.elapsed += time.monotonic() - started


def child_seconds():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def replay(env, frames, source, saved):
    """Run sequentially with one child at a time. Include launch and termination overhead."""
    episode = rollout.Episode(**saved["episode"])
    d.check(sandbox.identifier(source) == saved["policy"], "unmodified controller bytes")
    command = sandbox._command(False, episode.task)
    start = child_seconds()
    with subprocess.Popen(
        command,
        cwd="/",
        env={},
        close_fds=True,
        bufsize=0,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            reader = proc.stdout.fileno()
            ready, _, _ = select.select([reader], [], [], sandbox.STARTUP_SECONDS)
            if not ready or os.read(reader, 1) != protocol.READY:
                raise sandbox.SandboxUnavailable("Replay worker did not pass isolation checks")
            observer = Witness(proc, source, episode)
            target = movies.Instrumented(env, frames, observer)
            recording.replay(target, episode, saved["simulator"])
            proc.stdin.close()
            try:
                code = proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                code = proc.wait(timeout=2)
                observer.status = "forced_stop"
        finally:
            if proc.returncode is None:
                proc.kill()
                proc.wait(timeout=2)
    return {
        "status": observer.status,
        "matched": observer.matched,
        "returncode": code,
        "child_cpu_s": round(child_seconds() - start, 6),
        "wall_s": round(observer.elapsed, 6),
    }


def jobs(root):
    cases = [item for item in readings.jobs(root, "hang") if item[2]["id"] in PROGRAMS]
    d.check([job["id"] for _, _, job in cases] == PROGRAMS, "all six paired observations")
    d.check(all(job["index"] == 0 for _, _, job in cases), "first training layout")
    return cases


def verify(cases, outputs):
    for (_, _, job), row in zip(cases, outputs, strict=True):
        d.check(all(row[k] == v for k, v in job.items()), "original ToolHang episode")
        d.check(0 <= row["matched"] <= job["steps"], "reply coverage")
        d.check(isinstance(row["returncode"], int), "worker termination")
        d.check(
            row["status"]
            in {
                "finished",
                "exit",
                "one_more_reply",
                "invalid",
                "diverged",
                "timeout",
                "forced_stop",
            },
            "worker result",
        )
        if row["status"] in {"finished", "one_more_reply"}:
            d.check(row["matched"] == job["steps"], "all compared controls")
        for field in ("child_cpu_s", "wall_s"):
            d.check(math.isfinite(row[field]) and row[field] >= 0, "time measurement")


def measure(root, cases):
    rows = []
    env = sim.make_env(sim.TOOLHANG, False)
    try:
        for path, source, job in cases:
            item = logs.read(path)
            d.check(job["record"] == logs.digest(item), "original trial")
            metrics = replay(env, root / "frames" / "hang", source, item["result"])
            rows.append({**job, **metrics})
            print(job["id"], job["steps"], metrics, flush=True)
    finally:
        env.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify", action="store_true", help="Check associations, without simulation"
    )
    mode.add_argument("--repeat", action="store_true", help="Measure again, without saving")
    args = parser.parse_args()
    digest = logs.digest(logs.read(d.RECEIPTS["test"]))
    cases = jobs(args.root)
    if args.verify:
        data = logs.read(OUT)
        d.check(data["test"] == digest and data["cpu_limit"] == sandbox.CPU_SECONDS, "context")
        rows = data["cases"]
    else:
        if not args.repeat:
            d.check(not OUT.exists(), "new runtime check")
            register.publication(d.RECEIPTS["test"])
        with logs.locked(args.root):
            rows = measure(args.root, cases)
    verify(cases, rows)
    if not args.verify and not args.repeat:
        logs.write(OUT, {"test": digest, "cpu_limit": sandbox.CPU_SECONDS, "cases": rows})
    print(len(rows), "ToolHang replays,", sum(r["steps"] for r in rows), "recorded commands")


if __name__ == "__main__":
    main()
