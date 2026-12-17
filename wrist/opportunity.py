"""Could the public motion signal reach a placement edit on its original eight starts?"""

import argparse
import hashlib
import json
import lzma
import math
import multiprocessing as mp
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from evaluator import recording
from evaluator import simulator as sim
from report import diagnostics
from search import logs
from search.resets import MatchedStarts

from . import advance_signal as signal
from . import capture, check, protocol, retries
from .check import require

HERE = check.HERE / "opportunity"
SEARCH = protocol.ROOT / "search"
_raw = None
ABSENT = {"no_place", "short", "no_tip", "no_attempt", "no_flag"}


@dataclass(frozen=True)
class Reading:
    reason: str
    end: int | None = None
    excursion: float | None = None

    def display(self):
        require(type(self.reason) is str, "public label")
        if self.reason in ABSENT:
            require(self.end is None and self.excursion is None, "missing window")
            return self.reason
        require(
            self.reason in ("wrist", "fallback")
            and type(self.end) is int
            and signal.WINDOW <= self.end <= 100
            and type(self.excursion) in (float, int)
            and math.isfinite(self.excursion)
            and 0 <= self.excursion <= 5,
            "motion reading",
        )
        return f"{self.end} {self.reason} {self.excursion:.1f}"


def observe(public, driver, actions):
    """Distinguish a flag after placement begins from one wholly inside placement."""
    require(len(driver) == len(actions), "one phase per command")
    alarms = signal.alerts(public, actions)
    flags = alarms["camera"]
    first = driver.index(capture.PLACE) if capture.PLACE in driver else len(driver)
    windows = [
        i
        for i in range(first, len(driver) - signal.WINDOW + 1)
        if all(v == capture.PLACE for v in driver[i : i + signal.WINDOW])
    ]
    after = min((i for i in flags if i >= first), default=None)
    editable = next((i for i in windows if i in flags), None)
    if editable is not None:
        source, mm = flags[editable]
        reading = Reading(source, editable + signal.WINDOW, mm)
    elif first == len(driver):
        reading = Reading("no_place")
    elif not windows:
        reading = Reading("short")
    elif not any((f := public["frames"][i]) is not None and f[1] is not None for i in windows):
        reading = Reading("no_tip")
    elif not any(i in alarms["without_progress"] for i in windows):
        reading = Reading("no_attempt")
    else:
        reading = Reading("no_flag")
    return min(flags, default=None), after, reading


def message(readings):
    """Only these eight public summaries can enter the proposed text."""
    require(len(readings) == 8 and all(type(r) is Reading for r in readings), "public panel")
    items = [f"[{r.display()}]" for r in readings]
    if all(r.end is None for r in readings):
        return ""
    return (
        "These five-command placement windows began near the estimated opening, with "
        "at least three forward requests of 10 mm or more and at most 5 mm of forward tool "
        "travel. First such window per trial in the same order [elapsed commands at end, "
        "initial tip estimate from wrist or rigid fallback, maximum forward tool travel in mm]. "
        "no_place or short means no placement or fewer than five consecutive placement commands. "
        "no_tip means no usable estimate, no_attempt means no qualifying forward requests near "
        "the opening, no_flag means the travel check never triggered. These observations "
        "cannot establish contact or insertion. " + " ".join(items)
    )


def panels(root):
    requests = [r for r in retries.records(root) if r["allowed"] == "place"]
    parents = {}
    for r in requests:
        key = r["job"], int(r["anchor"])
        require(0 < key[1] < int(r["slot"]) and r["parent_policy"], "request anchor")
        require(parents.setdefault(key, r["parent_policy"]) == r["parent_policy"], "same anchor")
    require(len(requests) == 153 and len(parents) == 66, "placement requests")
    return requests, parents


def records(parents, scenes):
    materials = (HERE / "PLAN.md", Path(__file__), Path(signal.__file__))
    version = logs.digest([hashlib.sha256(p.read_bytes()).hexdigest() for p in materials])
    for (job, anchor), policy in parents.items():
        folder = logs.folder(SEARCH / job, anchor)
        for scene in scenes:
            path = folder / f"{scene}.json"
            record = logs.read(path)
            require(
                record["policy"] == policy and record["episode"]["seed"] == scene, "search source"
            )
            capture.verify_entry(record)
            yield (
                logs.digest([version, job, anchor, scene, record]),
                job,
                anchor,
                scene,
                path,
                record,
            )


class PublicReplay(MatchedStarts):
    def reset(self, **args):
        frame, info = super().reset(**args)
        self.observer = signal.Observer()
        self.observer.observe(frame)
        return frame, info

    def step(self, action):
        result = self.env.step(action)
        self.observer.observe(sim.observe(result[0], False))
        return result


def prepare():
    global _raw
    _raw = sim.make_env(sim.PEG, False)


def execute(item):
    key, path, policy, out = item
    episode, metadata = recording.read(path, expected_policy=policy)
    env = PublicReplay(_raw, SEARCH / sim.PEG, replay=True)
    recording.replay(env, episode, metadata)
    logs.write(out, {"key": key, "public": env.observer.readings()})


def collect(cache, workers):
    protocol.verify(runtime=True)
    _, parents = panels(check.HERE)
    scenes = logs.read(protocol.LOCK)["plan"]["panels"][sim.PEG]["search"]
    cache.mkdir(parents=True, exist_ok=True)
    with logs.locked(cache):
        todo = []
        for key, _, _, _, path, r in records(parents, scenes):
            out = cache / (key + ".json")
            if not out.exists():
                todo.append((key, path, r["policy"], out))
        print(len(todo), "search recordings to replay", flush=True)
        if todo:
            with ProcessPoolExecutor(
                max_workers=workers, mp_context=mp.get_context("spawn"), initializer=prepare
            ) as pool:
                for i, _ in enumerate(pool.map(execute, todo), 1):
                    if i % 64 == 0 or i == len(todo):
                        print(i, "of", len(todo), flush=True)


def summarize(rows):
    return {
        "n": len(rows),
        "anywhere": sum(r["anywhere"] > 0 for r in rows),
        "after": sum(r["after"] > 0 for r in rows),
        "editable": sum(r["editable"] > 0 for r in rows),
        "recurring": sum(r["editable"] >= 2 for r in rows),
        "searches_with_an_edit": len({r["job"] for r in rows}),
        "searches_with_warning": len({r["job"] for r in rows if r["editable"]}),
        "searches_with_recurrence": len({r["job"] for r in rows if r["editable"] >= 2}),
    }


def proposal(row, panel, cap, first):
    job, slot, anchor = row["job"], int(row["slot"]), int(row["anchor"])
    req = logs.read(logs.folder(SEARCH / job, slot) / "request.json")
    require(
        logs.digest(req) == row["request"] and req["edit"]["anchor"] == anchor, "request identity"
    )
    text = message([r for _, _, r in panel])
    body = req["body"]
    original = len(json.dumps(body).encode())
    require(original == int(row["request_bytes"]), "serialized size")
    size = len(json.dumps(retries.prototype(body, text)).encode()) if text else original
    return {
        "job": job,
        "arm": row["arm"],
        "rep": row["rep"],
        "slot": slot,
        "anchor": anchor,
        "first": first,
        "anywhere": sum(i is not None for i, _, _ in panel),
        "after": sum(i is not None for _, i, _ in panel),
        "editable": sum(r.end is not None for _, _, r in panel),
        "extra": size - original,
        "bytes": size,
        "fits": size <= cap,
        "message": text,
    }


def export(folder, cache=None):
    lock = logs.read(protocol.LOCK)
    requests, parents = panels(check.HERE)
    scenes = lock["plan"]["panels"][sim.PEG]["search"]
    panels_by_key = {key: [] for key in parents}
    measured = []
    commands = 0
    digest = hashlib.sha256()
    if cache:
        folder.mkdir(parents=True)
    with lzma.open(folder / "readings.jsonl.xz", "xt" if cache else "rt") as f:
        for key, job, anchor, scene, _, record in records(parents, scenes):
            if cache:
                data = logs.read(cache / (key + ".json"))
                f.write(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
            else:
                data = json.loads(f.readline())
            require(key == data["key"], "public replay reference")
            digest.update(logs.digest(data).encode())
            actions = record["episode"]["actions"]
            commands += len(actions)
            first, after, item = observe(data["public"], record["driver"], actions)
            panels_by_key[job, anchor].append((first, after, item))
            measured.append(
                {
                    "job": job,
                    "anchor": anchor,
                    "scene": scene,
                    "first_start": first,
                    "after_start": after,
                    "estimate": item.reason,
                    "placement_end": item.end,
                    "tool_mm": item.excursion,
                }
            )
        if not cache:
            require(not f.read(), "extra public measurements")
    items = []
    seen = set()
    for r in requests:
        job = r["job"]
        items.append(
            proposal(
                r, panels_by_key[job, int(r["anchor"])], lock["max_body_bytes"], job not in seen
            )
        )
        seen.add(job)
    return statistics(measured, items, commands, digest.hexdigest()), measured, items


def statistics(measured, items, commands, digest):
    results = {
        "episodes": len(measured),
        "commands": commands,
        "digest": digest,
        "max_extra": max(r["extra"] for r in items),
        "max_bytes": max(r["bytes"] for r in items),
        "fit": sum(r["fits"] for r in items),
        "methods": {},
    }
    for arm in ("phase", "wrist"):
        cases = [r for r in items if r["arm"] == arm]
        earliest = [r for r in cases if r["first"]]
        anchors = {(r["job"], r["anchor"]): r for r in cases}
        require(len(earliest) == 17, "first placement opportunities")
        results["methods"][arm] = {
            "first": summarize(earliest),
            "all": summarize(cases),
            "parents": summarize(anchors.values()),
            "readings": dict(
                Counter(r["estimate"] for r in measured if (r["job"], r["anchor"]) in anchors)
            ),
        }
    return results


def portable(root):
    """Check all counts and prompt sizes from public panels without the raw search journal."""
    folder = root / "opportunity/results"
    recorded = json.loads((folder / "summary.json").read_text())
    lock = check.load(root / "registration.json")[0]
    requests, anchors = panels(root)
    scenes = lock["plan"]["panels"][sim.PEG]["search"]
    signals = {key: [] for key in anchors}
    measured = check.read(folder / "windows.csv")
    order = [(*key, s) for key in anchors for s in scenes]
    for x, (job, anchor, scene) in zip(measured, order, strict=True):
        x["anchor"] = int(x["anchor"])
        require((x["job"], x["anchor"], int(x["scene"])) == (job, anchor, scene), "anchor order")
        start, after, end = (
            check.optional(x[k]) for k in ("first_start", "after_start", "placement_end")
        )
        if after is not None:
            require(start is not None and 0 <= start <= after <= 95, "window order")
        if end is not None:
            require(after is not None and after + signal.WINDOW <= end, "placement window")
        r = Reading(x["estimate"], end, float(x["tool_mm"]) if x["tool_mm"] else None)
        signals[job, anchor].append((start, after, r))

    items = check.read(folder / "requests.csv")
    jobs = set()
    for r, original in zip(items, requests, strict=True):
        require(
            all(r[k] == original[k] for k in ("job", "slot", "anchor", "arm", "rep")),
            "edit reference",
        )
        r["anchor"] = int(r["anchor"])
        q = signals[r["job"], r["anchor"]]
        text = message([v[-1] for v in q])
        size = int(original["request_bytes"])
        extra = len(json.dumps(text + "\n\n").encode()) - 2 if text else 0
        for k, expected in (
            ("anywhere", sum(t[0] is not None for t in q)),
            ("after", sum(t[1] is not None for t in q)),
            ("editable", sum(t[2].end is not None for t in q)),
            ("bytes", size + extra),
            ("extra", extra),
            ("first", r["job"] not in jobs),
            ("message", text),
            ("fits", size + extra <= lock["max_body_bytes"]),
        ):
            require(str(expected) == r[k], "window summary or request text")
            r[k] = expected
        jobs.add(r["job"])
    digest = hashlib.sha256()
    commands = 0
    with lzma.open(root / "opportunity/readings.jsonl.xz", "rt") as f:
        for line, _ in zip(f, measured, strict=True):
            packet = json.loads(line)
            digest.update(logs.digest(packet).encode())
            commands += len(packet["public"]["frames"]) - 1
    require(
        recorded == statistics(measured, items, commands, digest.hexdigest()),
        "opportunity counts",
    )
    return {"placement_requests": len(items), "anchor_trials": len(measured)}


def tables(out, content):
    summary, readings, requests = content
    out.mkdir(parents=True)
    diagnostics._json(out / "summary.json", summary)
    diagnostics._csv(out / "windows.csv", readings)
    diagnostics._csv(out / "requests.csv", requests)


def verify(folder):
    from report.release import same_directory

    with tempfile.TemporaryDirectory() as work:
        tables(Path(work) / "tables", export(folder))
        same_directory(folder / "results", Path(work) / "tables")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--replay", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    if args.replay:
        if args.out == HERE or args.out.exists():
            parser.error("Provide an unused output path")
        collect(args.replay, args.workers)
        tables(args.out / "results", export(args.out, args.replay))
    verify(args.out)
    print("Verified 528 search recordings and 153 placement requests.")


if __name__ == "__main__":
    main()
