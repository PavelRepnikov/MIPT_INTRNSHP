"""Separate a nonempty landmarks reply from availability of each public pose.

For future lab runs only. Share the signals replay, with one additional
isolated observer and a host cross-check on identical public input bytes.
"""

import time
from contextlib import ExitStack

from evaluator import protocol, recording, sandbox, vision
from evaluator.rollout import Episode
from search import logs

from . import collect, execution, instruments, movies, probes, program, readings, telemetry
from . import design as d

NAMES = ("peg", "piece", "insert", "cap", "frame", "wrench")
# The tag identifies the last name used on this step. Tag 7 means no call.
# Each slot is the last result for that name. A call on a different observation
# cannot be checked against the public frame, so discard that episode's fields.
OBSERVE = (
    f"\n_field_names = {NAMES!r}\n".encode()
    + b"""
_field_act = act
_field_base = robot
_field_flags = [0]*6
class _Measured:
    def __getattr__(self, name):
        return getattr(_field_base, name)
    def landmarks(self, obs, name):
        global _field_last, _field_invalid
        value = _field_base.landmarks(obs, name)
        if obs is not _field_obs or name not in _field_names:
            _field_invalid = True
        else:
            index = _field_names.index(name)
            _field_last = index + 1
            _field_flags[index] = (-1 if value is None else
                1 + (value.get("pose") is not None) + 2*(value.get("target") is not None))
        return value
robot = _Measured()
def act(obs):
    global __note, _field_obs, _field_last, _field_invalid
    _field_obs, _field_last, _field_invalid = obs, 7, False
    _field_flags[:] = [0]*6
    command = _field_act(obs)
    __note = (8 if _field_invalid else _field_last, *_field_flags)
    return command
"""
)


def flag(observation, name):
    result = vision.landmarks(observation, name)
    if result is None:
        return -1
    return 1 + (result.get("pose") is not None) + 2 * (result.get("target") is not None)


def valid(event, i):
    if len(event) != 8 or event[0] != i:
        return False
    _, last, *values = event
    return (
        type(last) is int
        and all(type(v) in (float, int) and v in (-1, 0, 1, 2, 3, 4) for v in values)
        and ((last == 7 and not any(values)) or (1 <= last <= 6 and values[last - 1] != 0))
    )


def agree(events, stream):
    """Match the independent signals worker's last completed API call per step."""
    if len(events) != len(stream):
        return False
    actual = []
    for i, event in enumerate(events):
        if not valid(event, i):
            return False
        if (last := event[1]) != 7:
            actual.append((i, event[1 + last] > 0))
    return actual == [(i, ok) for i, name, ok in instruments.calls(stream) if name == "landmarks"]


class Witness:
    def __init__(self, shadow):
        self.shadow = shadow
        self.complete = True

    def observe(self, obs):
        prior = self.shadow.pending
        self.shadow.observe(obs)
        if prior is None or self.shadow.failed or not self.complete:
            return
        i = len(self.shadow.predicted) - 1
        events = self.shadow.events
        if len(events) != i + 1 or not valid(events[i], i):
            self.complete = False
            return
        if events[i][1] == 7:
            return
        frame = protocol.decode(prior, False)
        for name, value in zip(NAMES, events[i][2:], strict=True):
            if value and flag(frame, name) != value:
                self.complete = False
                return

    def finish(self, actions, signals):
        report = self.shadow.finish(actions)
        status = report["status"]
        if status != "matched":
            return {"status": status, "events": []}
        if (
            not self.complete
            or signals["status"] != "matched"
            or not agree(report["events"], signals["stream"])
        ):
            return {"status": "unverified", "events": []}
        return {"status": status, "events": report["events"]}


def public(item):
    """No seeds, simulator fields, user-supplied text or unchecked measurement values."""
    fields = item["fields"]
    if fields["status"] != "matched":
        d.check(
            fields["status"] in ("unavailable", "unverified", "diverged") and not fields["events"],
            "discard unconfirmed fields",
        )
        return None
    events = fields["events"]
    d.check(
        item["status"] == "matched" and agree(events, item["stream"]), "two measurement streams"
    )
    observed = {}
    for j, name in enumerate(NAMES):
        calls = [(i, e[j + 2]) for i, e in enumerate(events) if e[j + 2]]
        if not calls:
            continue
        data = {
            "called_steps": len(calls),
            "first_call_at": calls[0][0],
            "last_call_at": calls[-1][0],
        }
        for key, bit in (("pose", 1), ("target", 2)):
            at = [i for i, v in calls if v > 0 and (int(v) - 1) & bit]
            data[key + "_steps"] = len(at)
            data["first_" + key + "_at"] = at[0] if at else None
            data["last_" + key + "_at"] = at[-1] if at else None
        observed[name] = data
    return observed


def measure(frames, task, result, text, v):
    marked = execution.instrument(text, v, signals=True)
    sites = telemetry.sites(text)
    if not marked or sites is None:
        return {
            "status": "unavailable",
            "stream": [],
            "fields": {"status": "unavailable", "events": []},
        }
    original = program.bind(text, v)
    d.check(sandbox.identifier(original) == result["policy"], "field observer input")
    with ExitStack() as stack:
        first = stack.enter_context(probes.worker(d.TASKS[task], marked[0]))
        second = stack.enter_context(probes.worker(d.TASKS[task], original + OBSERVE))
        baseline = instruments.Observer(first, result, marked[1], sites)
        witness = Witness(second)
        env = movies.Instrumented(collect._env, frames, baseline, witness)
        ep = Episode(**result["episode"])
        recording.replay(env, ep, result["simulator"])
        standard = baseline.finish()
        return {**standard, "fields": witness.finish(ep.actions, standard)}


def record(dest, path, text, version, frames, task, binding):
    start = time.monotonic()
    packet = logs.read(path)
    d.check(logs.digest(packet) == binding["trial"], "recorded field input")
    observed = measure(frames, task, packet["result"], text, version["v"])
    logs.write(dest, {**binding, **observed, "seconds": time.monotonic() - start})


def attach(book, row, live):
    """Use precisely the signals layout and one simulator replay per measured version."""
    folder = book.root / "returns"
    if live and row["versions"]:
        folder.mkdir(exist_ok=True, parents=True)
        index = readings.choose(row)
        pending = []
        for v in row["versions"]:
            dest = folder / (v["name"] + ".json")
            if dest.exists():
                continue
            path = collect.path_for(book.folder, v["policy"], book.seeds[index])
            packet = logs.read(path)
            if not packet["result"] or not packet["result"]["episode"]["actions"]:
                continue
            if (book.root / "PAUSE").exists():
                raise collect.Paused("Paused before public field replay")
            binding = {"version": v["name"], "index": index, "trial": logs.digest(packet)}
            pending.append(
                book.pool.submit(record, dest, path, row["text"], v, book.frames, book.key, binding)
            )
        for future in pending:
            future.result()
    # Read and validate all ordinary metadata through the original audit path.
    execution.attach(book, row, False, signals=True)
    for v in row["versions"]:
        audit = row.get("diagnostics", {}).get(v["name"])
        if not audit:
            continue
        item = logs.read(folder / (v["name"] + ".json"))
        d.check(audit["record"] == logs.digest(item), "bound field measurements")
        values = public(item)
        audit["fields_status"] = item["fields"]["status"]
        if values:
            row.setdefault("fields", {})[str(v["v"])] = values


def context(slot, rows):
    """Enrich only the history of the requested arm. The prompt still filters on shown IDs."""
    if not slot.show_fields:
        return rows
    enriched = dict(rows)
    for name in slot.history():
        row = rows[name]
        if row.get("fields"):
            signals = dict(row["signals"])
            for v, measurements in row["fields"].items():
                signals[v] = {**signals[v], "landmarks_by_name": measurements}
            enriched[name] = {**row, "signals": signals}
    return enriched
