"""Check ToolHang worker exits by replaying the recorded inputs under the same CPU limit."""

import argparse
import math
import os
import resource
import select
import subprocess
import time
from contextlib import nullcontext
from pathlib import Path

from evaluator import protocol, recording, rollout, sandbox
from evaluator import simulator as sim
from search import logs
from study import register

from . import design as d
from . import movies, probes, readings, sensors

OUT = d.HERE / "runtime.json"
SAMPLES = d.HERE / "worker_time.json"
PROGRAMS = [f"hang-prefix-{t:02d}.{v}" for t in (3, 4) for v in range(3)]


class Witness:
    """Send only public frames to the original source. Discard every reply after comparison."""

    def __init__(self, process, source, episode, clock=None):
        self.reader = process.stdout.fileno()
        self.writer = process.stdin.fileno()
        self.header = protocol.LENGTH.pack(len(source)) + source
        self.actions = episode.actions
        self.stop = len(self.actions) + int(episode.error_type == "CandidateExited")
        self.elapsed = 0.0
        self.matched = 0
        self.status = "finished"
        self.clock = clock
        self.ticks = [] if clock is None else [ticks(clock)]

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
        if self.clock is not None and self.status in {"finished", "one_more_reply"}:
            self.ticks.append(ticks(self.clock))


def child_seconds():
    # On this machine the directly reaped launcher only accounts for itself.
    # Never present this as CPU consumption of the inner Python process.
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def worker_stat(pid):
    """Follow our single worker chain after READY, before submitting any model code."""
    for _ in range(6):
        task = Path("/proc") / str(pid)
        name = (task / "comm").read_text().strip()
        children = (task / "task" / str(pid) / "children").read_text().split()
        if name == "python3.12" and not children:
            # Keep the open file tied to the same process, even on an early exit.
            return (task / "stat").open("rb", buffering=0)
        d.check(name == "bwrap" and len(children) == 1, "single replay worker")
        pid = int(children[0])
    raise ValueError("Unexpected replay process tree")


def ticks(stream):
    """Linux procfs fields 14 and 15, after the parenthesized process name."""
    stream.seek(0)
    tail = stream.read().rsplit(b") ", 1)[1].split()
    return int(tail[11]) + int(tail[12])


def replay(env, frames, source, saved, *, sample=False):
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
            with worker_stat(proc.pid) if sample else nullcontext() as clock:
                observer = Witness(proc, source, episode, clock)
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
        **({"ticks": observer.ticks, "ticks_per_s": os.sysconf("SC_CLK_TCK")} if sample else {}),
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


def verify(cases, outputs, *, sample=False):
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
        if sample:
            series = row["ticks"]
            frequency = row["ticks_per_s"]
            d.check(type(frequency) is int and frequency > 0, "CPU clock frequency")
            d.check(
                len(series) == 1 + row["matched"] + (row["status"] == "one_more_reply")
                and all(type(t) is int and t >= 0 for t in series)
                and series == sorted(series),
                "one CPU reading at startup and after each matching reply",
            )


def measure(root, cases, sample):
    rows = []
    env = sim.make_env(sim.TOOLHANG, False)
    try:
        for path, source, job in cases:
            item = logs.read(path)
            d.check(job["record"] == logs.digest(item), "original trial")
            metrics = replay(env, root / "frames" / "hang", source, item["result"], sample=sample)
            rows.append({**job, **metrics})
            if sample:
                metrics = {k: v for k, v in metrics.items() if k != "ticks"}
                metrics["last_worker_cpu_s"] = rows[-1]["ticks"][-1] / metrics["ticks_per_s"]
            print(job["id"], job["steps"], metrics, flush=True)
    finally:
        env.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument(
        "--sample-cpu",
        action="store_true",
        help="Read CPU ticks of the worker itself after each reply",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify", action="store_true", help="Check associations, without simulation"
    )
    mode.add_argument("--repeat", action="store_true", help="Measure again, without saving")
    args = parser.parse_args()
    digest = logs.digest(logs.read(d.RECEIPTS["test"]))
    cases = jobs(args.root)
    target = SAMPLES if args.sample_cpu else OUT
    if args.verify:
        data = logs.read(target)
        d.check(data["test"] == digest and data["cpu_limit"] == sandbox.CPU_SECONDS, "context")
        rows = data["cases"]
    else:
        if not args.repeat:
            d.check(not target.exists(), "new runtime check")
            register.publication(d.RECEIPTS["test"])
        with logs.locked(args.root):
            rows = measure(args.root, cases, args.sample_cpu)
    verify(cases, rows, sample=args.sample_cpu)
    if not args.verify and not args.repeat:
        logs.write(target, {"test": digest, "cpu_limit": sandbox.CPU_SECONDS, "cases": rows})
    print(len(rows), "ToolHang replays,", sum(r["steps"] for r in rows), "recorded commands")


if __name__ == "__main__":
    main()
