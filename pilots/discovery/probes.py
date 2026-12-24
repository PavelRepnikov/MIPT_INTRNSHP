"""Read the model's own instruments on a second, isolated copy of its program.

The scoring worker has one output, an action. This shadow receives the same
public observations one step later. Its second packet encodes six numbers
and an event ID. Neither packet is ever executed. Drop the entire diagnostic
stream if any reproduced robot command differs, including after an error.
"""

import math
import os
import select
import subprocess
import time
from contextlib import contextmanager

from evaluator import protocol, rollout, sandbox

SUFFIX = b"""
__original = act
__reading = False
def act(obs):
    global __reading, __note
    __reading = not __reading
    if __reading:
        __note = ()
        return __original(obs)
    if not __note:
        return [0.] * 7
    return [float(x)/1024 for x in __note] + [0.] * (7-len(__note))
"""


def packet(reader, writer, data):
    while data:
        written = os.write(writer, data)
        if not written:
            raise EOFError
        data = data[written:]
    result = os.read(reader, protocol.RESPONSE.size + 1)
    if len(result) != protocol.RESPONSE.size:
        raise EOFError
    status, *values = protocol.RESPONSE.unpack(result)
    if status != protocol.OK or not all(-1 <= v <= 1 and math.isfinite(v) for v in values):
        raise ValueError("Invalid probe packet")
    return values


def note(values):
    code, *numbers = [v * 1024 for v in values]
    if not code and not any(numbers):
        return None
    if not 1 <= code <= 255 or int(code) != code:
        raise ValueError("Invalid probe code")
    return [int(code), *numbers]


class Shadow:
    def __init__(self, process, source):
        data = source + SUFFIX
        if len(data) > protocol.MAX_SOURCE:
            raise ValueError("Shadow source exceeds worker limit")
        self.header = protocol.LENGTH.pack(len(data)) + data
        self.reader = process.stdout.fileno()
        self.writer = process.stdin.fileno()
        self.seconds = 0.0
        self.pending = None
        self.predicted = []
        self.events = []
        self.failed = False

    def observe(self, obs):
        # on_frame sees RESET and each *accepted* step. The previous frame
        # therefore needs a prediction, and a terminal observation never does.
        if self.failed:
            return
        started = time.perf_counter()
        try:
            if self.pending is not None:
                remaining = sandbox.POLICY_SECONDS - self.seconds
                if remaining <= 0:
                    raise TimeoutError
                with rollout._deadline(min(5.0, remaining)):
                    action = packet(
                        self.reader, self.writer, memoryview(self.header + self.pending)
                    )
                    self.header = b""
                    values = packet(self.reader, self.writer, memoryview(self.pending))
                    log = note(values)
                    if log:
                        self.events.append([len(self.predicted), *log])
                    self.predicted.append(action)
            self.pending = rollout.sensor_frame(obs, False)
        except (OSError, EOFError, ValueError, rollout._Deadline):
            self.failed = True
            self.pending = None
        finally:
            self.seconds += time.perf_counter() - started

    def finish(self, actions):
        status = "matched"
        if self.failed:
            status = "unavailable"
        elif self.predicted != actions:
            status = "diverged"
        return {
            "status": status,
            "events": self.events if status == "matched" else [],
            "seconds": self.seconds,
        }


@contextmanager
def worker(task, source):
    """Reuse the pinned Bubblewrap command, bootstrap and binary protocol unchanged."""
    with subprocess.Popen(
        sandbox._command(False, task),
        cwd="/",
        env={},
        close_fds=True,
        bufsize=0,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            fd = proc.stdout.fileno()
            ready, _, _ = select.select([fd], [], [], sandbox.STARTUP_SECONDS)
            if not ready or os.read(fd, 1) != protocol.READY:
                raise sandbox.SandboxUnavailable("Probe worker did not pass isolation checks")
            yield Shadow(proc, source)
        finally:
            proc.kill()
            proc.wait(timeout=2)
