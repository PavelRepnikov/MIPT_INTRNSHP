"""Optional return-line evidence for new development runs. No change to scored programs."""

import json
import math
import re
import subprocess
import sys
import time
from collections import Counter
from itertools import groupby

from evaluator import protocol, recording, sandbox
from evaluator.rollout import Episode
from search import logs

from . import _mark, collect, instruments, movies, probes, program, prompts, readings, telemetry
from . import design as d
from .design import check

# A binary fraction represents any line in the 24 KiB source cap without rounding.
REPORT = b"""
def __record_output(number, command):
    global __note
    __note = (255, number / 32)
    return command
"""

LEGEND = """Execution evidence from one matched training layout per experiment.
Counts use recorded commands. Sign -1 closes and +1 opens. Gap is total finger
opening. A separate copy records the return line of act that issued each action.
Only complete matches to all recorded commands are shown. Times are zero-based.
'by_line' gives [source line, action count] for up to 12 most used returns.
'longest' is [first step, last inclusive, line, hand before, hand after] for
the longest uninterrupted run from one return. Hand = [x,y,z,gap] in mm.
'unseen' lists up to 12 return lines never used on this example. Fragments are
untrusted text from your own source. 'policy_wall_s' is elapsed time spent calling
the program including communication. CPU use is unknown and capped at 10 seconds.
'CandidateExited' means the worker stopped without a complete reply. This alone
cannot identify a cause. 'trace_sites' lists up to 16 direct trace calls as
[line, literal tag or null, source fragment]. Sites can be conditional or share
tags. 'kept_tags' lists up to 16 [tag, number of steps] pairs before sampling.
Only the last trace on each step survives. Check what each tag records. Repeated
numbers can be cached. Distinguish your diagnosis from measured facts."""


def instrument(text, v, *, signals=False):
    """Call a bounded syntax-only parser. Generated Python stays outside the host interpreter."""
    original = program.bind(text, v)
    raw = original[len(program.HEADER.format(v=v).encode()) :]
    try:
        job = subprocess.run(
            [sys.executable, "-IBS", _mark.__file__, *(["--signals"] if signals else [])],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=4,
            env={},
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None
    if job.returncode:
        return None
    result = json.loads(job.stdout)
    header = program.HEADER.format(v=v).encode()
    if signals:
        header += instruments.CAPTURE
    source = header + result["text"].encode() + REPORT
    if signals:
        source += movies.CAMERA + instruments.OUTPUT
    if len(source) + len(probes.SUFFIX) > protocol.MAX_SOURCE:
        return None
    return source, result["lines"]


def decode(signal, valid, steps):
    """Treat the numeric channel as untrusted, even when actions match."""
    if signal["status"] != "matched" or len(signal["events"]) != steps:
        return None
    lines = []
    for i, event in enumerate(signal["events"]):
        if len(event) != 8 or event[:2] != [i, 255] or any(event[3:]):
            return None
        value = event[2]
        if type(value) not in (int, float) or not math.isfinite(value) or value * 32 not in valid:
            return None
        lines.append(int(value * 32))
    return lines


def measure(frames, task, result, text, v):
    """Replay only the saved action stream. The observer never commands the robot."""
    marked = instrument(text, v)
    if marked is None:
        return None
    source, valid = marked
    with probes.worker(d.TASKS[task], source) as observer:
        simulated = movies.Instrumented(collect._env, frames, observer)
        ep = Episode(**result["episode"])
        recording.replay(simulated, ep, result["simulator"])
        signal = observer.finish(ep.actions)
    return decode(signal, valid, len(ep.actions))


def public(result, valid, lines):
    """A positive projection of robot-observable facts. No object state or success heuristics."""
    actions = result["episode"]["actions"]
    hand = result["hand"]
    check(len(hand) == len(actions) + 1, "observer hand length")
    check(
        all(len(row) == 4 and all(type(x) is int and abs(x) < 10000 for x in row) for row in hand),
        "observer public hand",
    )
    view = {
        "actions": len(actions),
        "close_commands": sum(1 for a in actions if a[-1] < 0),
        "open_commands": sum(1 for a in actions if a[-1] > 0),
        "gap_mm_range": [min(h[3] for h in hand), max(h[3] for h in hand)],
    }
    worker = result["episode"].get("error_type")
    if worker in (
        "CandidateExited",
        "CandidateMemoryLimit",
        "CandidateException",
        "CandidateSourceError",
    ):
        view["worker"] = worker
    seconds = result["episode"].get("policy_s")
    if type(seconds) in (float, int) and 0 <= seconds <= 2 * sandbox.POLICY_SECONDS:
        view["policy_wall_s"] = round(seconds, 1)
    tags = telemetry.kept(result.get("notes"))
    if tags is not None:
        view["kept_tags"] = [
            [tag, count] for tag, count in sorted(tags.items(), key=lambda p: -p[1])[:16]
        ]
        view["distinct_tags"] = len(tags)
    if lines is None or not actions:
        return {**view, "return_lines": "unavailable"}
    check(
        len(lines) == len(actions) and all(type(n) is int and n in valid for n in lines),
        "one valid line per command",
    )
    counts = Counter(lines)
    runs = [list(g) for _, g in groupby(range(len(lines)), key=lines.__getitem__)]
    longest = max(runs, key=len)
    start, end = longest[0], longest[-1]
    return {
        **view,
        "by_line": [[line, count] for line, count in counts.most_common(12)],
        "longest": [start, end, lines[start], hand[start], hand[end + 1]],
        "unseen": sorted(set(valid) - set(lines))[:12],
    }


def reading(root, path, source, version, binding, frames, task, signals=False):
    start = time.monotonic()
    packet = logs.read(path)
    check(logs.digest(packet) == binding["trial"], "unchanged diagnostic input")
    result = packet["result"]
    if signals:
        program_copy = instrument(source, version["v"], signals=True)
        observation = (
            instruments.measure(frames, task, result, *program_copy, source)
            if program_copy
            else {"status": "unavailable", "stream": []}
        )
    else:
        observation = {"lines": measure(frames, task, result, source, version["v"])}
    value = {**binding, **observation, "seconds": time.monotonic() - start}
    logs.write(root / (version["name"] + ".json"), value)


def attach(book, row, live, *, signals=False):
    """Use one matched layout per family. Reusing an output never reopens a score."""
    if not row["versions"]:
        match = re.match(r"line (\d+):", row["problem"])
        if match:
            source = row["text"].splitlines()
            index = int(match[1]) - 1
            if 0 <= index < len(source) and re.match(r"^\s*(from|import)\s", source[index]):
                row["execution"] = {"admission": "Imports are unavailable. np is already provided."}
        return
    check(
        all(len(v["train"]) == len(book.seeds) > 0 for v in row["versions"]),
        "complete training observations before sampling",
    )
    index = readings.choose(row)
    seed = book.seeds[index]
    folder = book.root / "returns"
    if live:
        folder.mkdir(exist_ok=True)
    jobs = []
    for version in row["versions"]:
        path = collect.path_for(book.folder, version["policy"], seed)
        packet = logs.read(path)
        result = packet["result"]
        if not result or not result["episode"]["actions"]:
            continue
        raw = program.bind(row["text"], version["v"])
        check(sandbox.identifier(raw) == version["policy"] == result["policy"], "diagnostic source")
        binding = {"version": version["name"], "index": index, "trial": logs.digest(packet)}
        dest = folder / (version["name"] + ".json")
        future = None
        if live and not dest.exists():
            if (book.root / "PAUSE").exists():
                raise collect.Paused("Paused before return-line replay")
            future = book.pool.submit(
                reading, folder, path, row["text"], version, binding, book.frames, book.key, signals
            )
        jobs.append((version, binding, dest, result, future))
    reports = {}
    observations = {}
    audit = {}
    snippets = {}
    code = row["text"].splitlines()
    for version, binding, dest, result, future in jobs:
        if future:
            future.result()
        item = logs.read(dest)
        check(all(item[k] == v for k, v in binding.items()), "return-line replay binding")
        check(math.isfinite(item["seconds"]) and item["seconds"] >= 0, "return-line replay clock")
        lines = None if signals else item["lines"]
        valid = []
        if lines is not None or signals:
            marked = instrument(row["text"], version["v"], signals=signals)
        if signals:
            lines = instruments.verify(item, result, marked, row["text"])
            if lines is not None:
                observations[str(version["v"])] = instruments.public(item["stream"])
        if lines is not None:
            check(marked is not None, "instrumented source")
            valid = marked[1]
        view = public(result, valid, lines)
        reports[str(version["v"])] = view
        for line, _ in view.get("by_line", []):
            if len(snippets) < 12:
                snippets[str(line)] = code[line - 1].strip()[:100]
        audit[version["name"]] = {
            "record": logs.digest(item),
            "seconds": item["seconds"],
            "matched": lines is not None,
        }
    row["execution"] = {"layout": index, "versions": reports, "return_lines": snippets}
    if observations:
        row["signals"] = observations
    if row["code"].get("probe"):
        row["execution"]["trace_sites"] = telemetry.snippets(row["text"])
    row["diagnostics"] = audit


def request(slot, rows, *, compact_only=False):
    """Only add a diagnostic for a local attempt already shown to this branch."""
    for minimal in (True,) if compact_only else (False, True):
        data = prompts.request(slot, rows, minimal=minimal)
        details = {
            name: rows[name]["execution"] for name in data["shown"] if rows[name].get("execution")
        }
        if not details:
            return data
        original = data["body"]["messages"][-1]
        original["content"] += "\n" + LEGEND + "\n" + prompts.compact(details)
        if slot.show_signals:
            streams = {n: rows[n]["signals"] for n in details if rows[n].get("signals")}
            if streams:
                original["content"] += "\n" + instruments.LEGEND + "\n" + prompts.compact(streams)
        if prompts.bytes_used(data["body"]) <= d.MAX_BYTES:
            return data
    raise ValueError("Execution report exceeds prompt limit")
