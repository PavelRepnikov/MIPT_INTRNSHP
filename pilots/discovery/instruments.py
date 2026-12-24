"""Optional measurement of overwritten trace writes in a separate replay worker.

The native evaluator, its seven-number protocol and the ordinary trace path
are unchanged. Only the diagnostic copy can ever issue extra packets. The
simulator always follows the previously sealed actions.
"""

import math
import time

from evaluator import recording, rollout, sandbox
from evaluator.rollout import Episode

from . import collect, movies, probes, sensors, telemetry
from . import design as d

# Keep the first three and the last write. A subsequent write can replace
# the last entry but cannot make the queue grow. Site 0 denotes an alias.
CAPTURE = b"""
__writes = []
__count = 0
def __capture(site, *values):
    global __count
    __count = min(127, __count + 1)
    if len(__writes) == 4:
        __writes.pop()
    __writes.append((site,values))
def trace(*values):
    __capture(0,*values)
"""

# The existing probes.SUFFIX wraps act. The first call of each pair emits
# seven numbers. The second emits a tag and six values from __note. For the
# first pair the seven numbers are the model's predicted command. Later
# pairs send only readings and never invoke the controller. An odd-sized
# batch has one zero-padded empty packet. All metadata is exactly encoded
# with binary fractions. A line <= 24576 fits after dividing by 32.
OUTPUT = b"""
__writes.clear()
__model_act = act
def act(obs):
    global __note, __count
    if __writes:
        first = __writes.pop(0)[1]
        __note = __writes.pop(0)[1] if __writes else ()
        return [float(x)/1024 for x in first] + [0.] * (7-len(first))
    __count = 0
    _signal_counts[:] = [0]*6
    command = __model_act(obs)
    # __record_output in the instrumented return has set (255, line/32)
    camera = sum((flag % 3) * 3**j for j,flag in enumerate(_signal_counts))
    __note = (255, __note[1], camera + __count/128, *(n/32 for n,_ in __writes))
    return command
"""

LEGEND = """Extra signal audit from an isolated replay on the same training example.
Only action-matched sensor readings are admitted. No simulator-only state.
'vision' maps a helper to [steps called, steps returning a non-null estimate,
first step, last step, last non-null step or null]. This records the last
completed call per helper per step. A returned estimate need not be correct.
'writes' contains up to 12 [source line, tag, observed writes, writes that
were last on their step, first step, last step, first values, last values].
Line 0 means an unknown call site. Trailing zeros are omitted. The ordinary
log keeps only the last write per step, then samples. This audit preserves
the first three writes and the final one when there are more than four.
'clipped_steps' and 'omitted_groups' count limitations on this report.
Compare what the code measured with what you inferred from it."""


def unpack(header):
    """The tag channel carries line, count, camera flags and up to four trace sites."""
    if header is None or header[0] != 255 or len(header) != 7:
        raise ValueError("Invalid signal header")
    _, line, code, *sites = header
    fields = [line * 32, code * 128, *(s * 32 for s in sites)]
    if not all(0 <= f <= 131072 and f == int(f) for f in fields):
        raise ValueError("Inexact signal header")
    n, encoded, *places = map(int, fields)
    camera, count = divmod(encoded, 128)
    if camera >= 3 ** len(movies.APIS) or any(places[count:]):
        raise ValueError("Invalid signal metadata")
    return n, camera, count, places[:count]


def check_frame(frame, returns, locations):
    if type(frame) is not list or len(frame) != 4:
        raise ValueError("Invalid replay frame")
    line, camera, count, writes = frame
    d.check(type(line) is int and line in returns, "known act return")
    d.check(type(camera) is int and 0 <= camera < 3 ** len(movies.APIS), "camera mask")
    d.check(type(count) is int and 0 <= count <= 127, "bounded write count")
    d.check(type(writes) is list and len(writes) == min(count, 4), "write coverage")
    for reading in writes:
        d.check(type(reading) is list and len(reading) == 8, "one trace packet")
        site, tag, *values = reading
        d.check(type(site) is int and type(tag) is int and 1 <= tag <= 255, "site and tag")
        d.check(
            not site or (site, tag) in locations or (site, None) in locations,
            "known trace location",
        )
        d.check(
            all(type(v) in (float, int) and math.isfinite(v) and abs(v) <= 1024 for v in values),
            "finite trace values",
        )


def validate(stream, result, returns, sites):
    """Also reproduce all last writes where the original diagnostic was action-matched."""
    n = len(result["episode"]["actions"])
    d.check(type(stream) is list and len(stream) == n > 0, "one replay frame per command")
    locations = set(sites)
    final = []
    for i, frame in enumerate(stream):
        check_frame(frame, returns, locations)
        if frame[3]:
            final.append([i, *frame[3][-1][1:]])
    notes = result.get("notes")
    if notes and notes["status"] == "matched":
        d.check(final == notes["events"], "replayed final trace packets")
    return [t[0] for t in stream]


class Observer:
    """Read the fixed-size replies under the worker's existing timeout and CPU limits."""

    def __init__(self, worker, result, returns, sites):
        self.worker = worker
        self.result = result
        self.returns = set(returns)
        self.sites = set(sites)
        self.expected = result["episode"]["actions"]
        self.frames = []
        self.remaining = sandbox.POLICY_SECONDS
        self.status = "matched"

    def observe(self, obs):
        step = len(self.frames)
        if self.status != "matched" or step >= len(self.expected):
            return
        started = time.monotonic()
        try:
            if self.remaining <= 0:
                raise TimeoutError
            with rollout._deadline(min(sensors.LIMIT, self.remaining)):
                encoded = rollout.sensor_frame(obs, False)

                def receive():
                    w = self.worker
                    data = w.header + encoded
                    w.header = b""
                    return probes.packet(w.reader, w.writer, memoryview(data))

                if receive() != self.expected[step]:
                    self.status = "diverged"
                    return
                line, camera, count, places = unpack(probes.note(receive()))
                writes = []
                for place in places:
                    event = probes.note(receive())
                    if event is None:
                        raise ValueError("Missing signal")
                    writes.append([place, *event])
                if len(places) % 2 and probes.note(receive()) is not None:
                    raise ValueError("Nonempty padding")
                frame = [line, camera, count, writes]
                check_frame(frame, self.returns, self.sites)
                self.frames.append(frame)
        except (OSError, EOFError, ValueError, rollout._Deadline):
            self.status = "unavailable"
        finally:
            self.remaining -= time.monotonic() - started

    def finish(self):
        if self.status == "matched":
            try:
                validate(self.frames, self.result, self.returns, self.sites)
            except ValueError:
                self.status = "unverified"
        return {"status": self.status, "stream": self.frames if self.status == "matched" else []}


def measure(frames, task, result, source, allowed, text):
    sites = telemetry.sites(text)
    if sites is None:
        return {"status": "unavailable", "stream": []}
    with probes.worker(d.TASKS[task], source) as worker:
        observer = Observer(worker, result, allowed, sites)
        env = movies.Instrumented(collect._env, frames, observer)
        ep = Episode(**result["episode"])
        recording.replay(env, ep, result["simulator"])
        return observer.finish()


def verify(item, result, marked, text):
    """Revalidate the whole observed episode before computing a public summary."""
    status = item["status"]
    if status != "matched":
        d.check(
            status in ("unavailable", "diverged", "unverified") and item["stream"] == [],
            "discard all unmatched measurements",
        )
        return None
    sites = telemetry.sites(text)
    d.check(marked is not None and sites is not None, "instrumentable program")
    return validate(item["stream"], result, marked[1], sites)


def calls(stream):
    for i, (_, camera, _, _) in enumerate(stream):
        for api in movies.APIS:
            camera, flag = divmod(camera, 3)
            if flag:
                yield [i, api, flag == 1]


def public(stream):
    """Positive projection of validated sensor packets only. No raw trial dictionary."""
    vision = {}
    for step, api, ok in calls(stream):
        seen = vision.setdefault(api, [0, 0, step, step, None])
        seen[0] += 1
        seen[3] = step
        if ok:
            seen[1] += 1
            seen[4] = step
    groups = {}
    for step, (_, _, _, events) in enumerate(stream):
        for i, (line, tag, *values) in enumerate(events):
            sampled = sensors._events([[step, tag, *values]])[0][2:]
            row = groups.setdefault((line, tag), [line, tag, 0, 0, step, step, sampled, sampled])
            row[2] += 1
            row[3] += i == len(events) - 1
            row[5] = step
            row[7] = sampled
    # Cover overwritten sites first, then stable source order.
    entries = sorted(groups.values(), key=lambda g: (g[3] - g[2], g[0], g[1]))
    return {
        "vision": vision,
        "writes": entries[:12],
        "clipped_steps": sum(t[2] > 4 for t in stream),
        "omitted_groups": max(0, len(entries) - 12),
    }
