"""Prototype a placement note from public observations only. Never send a request."""

import argparse
import json
import lzma
import math
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from report import diagnostics
from search import logs

from . import advance_signal, capture, check, opportunity, protocol, retries, tip_motion
from .check import require

FILE = "trajectory/placements.csv"


@dataclass(frozen=True)
class Window:
    source: str
    end: int | None = None
    mm: float | None = None

    def display(self):
        require(type(self.source) is str, "movement source")
        if self.source in opportunity.ABSENT:
            require(self.end is None and self.mm is None, "absent movement")
            return self.source
        require(
            self.source in ("tip", "tool/wrist", "tool/grip")
            and type(self.end) is int
            and advance_signal.WINDOW <= self.end <= 100
            and type(self.mm) in (float, int)
            and math.isfinite(self.mm)
            and 0 <= self.mm <= 5,
            "measured movement",
        )
        return f"{self.end} {self.source} {self.mm:.1f}"


def observe(public, driver, actions):
    """Report the first qualifying window entirely inside the editable function."""
    require(len(driver) == len(actions), "one phase per action")
    _, flags = tip_motion.excursions(public, actions)
    width = advance_signal.WINDOW
    for start in sorted(flags):
        if all(v == capture.PLACE for v in driver[start : start + width]):
            source, mm = flags[start]
            if source == "tool":
                wrist = public["frames"][start][2]
                source = "tool/wrist" if wrist is not None else "tool/grip"
            return Window(source, start + width, mm)

    # All conditions before the excursion test are unchanged. A tool-only
    # warning can disappear if the tip advances while the tool stays still.
    previous = opportunity.observe(public, driver, actions)[2]
    return Window(previous.reason if previous.end is None else "no_flag")


def message(panel):
    """No identifiers, private poses, outcomes or generated text can enter this projection."""
    require(len(panel) == 8 and all(type(r) is Window for r in panel), "movement panel")
    entries = [f"[{r.display()}]" for r in panel]
    if all(r.end is None for r in panel):
        return ""
    return (
        "During placement near the estimated opening, at least three of five commands "
        "requested >=10 mm forward but measured advance stayed <=5 mm. First such interval "
        "per trial in order [elapsed commands at end, source, maximum advance in mm]. "
        "tip tracks the peg in all six wrist frames. tool/wrist and tool/grip measure tool "
        "motion only, with the initial tip from the wrist or pickup grip. Tool and peg can "
        "move differently. no_place or short means no placement or fewer than five consecutive "
        "placement commands. no_tip means no usable estimate, no_attempt means no qualifying "
        "attempt near the opening, no_flag means no such interval. A warning cannot establish "
        "contact or failure. " + " ".join(entries)
    )


def readings():
    _, parents = opportunity.panels(check.HERE)
    scenes = logs.read(protocol.LOCK)["plan"]["panels"][check.TASK]["search"]
    with lzma.open(opportunity.HERE / "readings.jsonl.xz", "rt") as stream:
        for line, (key, job, anchor, scene, _, record) in zip(
            stream, opportunity.records(parents, scenes), strict=True
        ):
            data = json.loads(line)
            require(data["key"] == key, "public readings")
            item = observe(data["public"], record["driver"], record["episode"]["actions"])
            yield {"job": job, "anchor": anchor, "scene": scene, **asdict(item)}


def proposals(here, *, check_bodies=False):
    """Join measurements to immutable edit anchors. Reuse panels for repeated edits."""
    requests, parents = opportunity.panels(here)
    lock = check.load(here / "registration.json")[0]
    scenes = lock["plan"]["panels"][check.TASK]["search"]
    panels = {k: [] for k in parents}
    expected = ((*key, s) for key in parents for s in scenes)
    for row, (job, anchor, scene) in zip(check.read(here / FILE), expected, strict=True):
        require(
            (row["job"], int(row["anchor"]), int(row["scene"])) == (job, anchor, scene),
            "placement order",
        )
        panels[job, anchor].append(
            Window(
                row["source"], check.optional(row["end"]), float(row["mm"]) if row["mm"] else None
            )
        )
    notes = {}
    counts = check.read(here / "trajectory/results/requests.csv")
    for item, original in zip(counts, requests, strict=True):
        require(
            all(item[k] == original[k] for k in ("job", "arm", "anchor", "slot")),
            "tip note reference",
        )
        job = item["job"]
        panel = panels[job, int(item["anchor"])]
        text = message(panel)
        require(sum(p.end is not None for p in panel) == int(item["updated"]), "tip note count")
        extra = len(json.dumps(text + "\n\n").encode()) - 2 if text else 0
        size = int(original["request_bytes"]) + extra
        require(size <= lock["max_body_bytes"], "tip note budget")
        if check_bodies:
            folder = logs.folder(opportunity.SEARCH / job, int(item["slot"]))
            req = logs.read(folder / "request.json")
            require(
                logs.digest(req) == original["request"]
                and req["edit"]["anchor"] == int(item["anchor"]),
                "recorded tip note request",
            )
            copy = retries.prototype(req["body"], text) if text else req["body"]
            require(len(json.dumps(copy).encode()) == size, "tip note serialization")
        key = job + "/" + item["slot"]
        require(key not in notes, "unique edit")
        notes[key] = {"note": text, "extra": extra, "bytes": size}
    return notes


def verify():
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "placements.csv"
        diagnostics._csv(path, list(readings()))
        require(path.read_bytes() == (check.HERE / FILE).read_bytes(), "public measurements")
    return proposals(check.HERE, check_bodies=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write measurements to a new CSV")
    args = parser.parse_args()
    if args.out:
        diagnostics._csv(args.out, list(readings()))
        return
    notes = [v for v in verify().values() if v["note"]]
    print(
        f"{len(notes)} unsent notes, at most {max(v['extra'] for v in notes)} extra bytes, "
        f"{max(v['bytes'] for v in notes)} bytes in the largest proposed request."
    )


if __name__ == "__main__":
    main()
