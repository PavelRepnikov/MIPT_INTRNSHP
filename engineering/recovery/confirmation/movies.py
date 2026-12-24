"""Show the same recorded start under all four fixed programs with synchronized clocks."""

import argparse
import tempfile
from contextlib import closing, nullcontext
from pathlib import Path
from types import SimpleNamespace

from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts

from .. import movies
from ..protocol import require
from ..subsets.observations import Study as PhaseStudy
from . import design as d
from . import example
from .observations import Study

HEADINGS = (
    ("Original program", "Draft 170"),
    ("Perception only", "Subset"),
    ("Full revision", "All four functions"),
    ("Except transport", "Other"),
)
DIRECTORY = d.HERE / "videos"


def series_view(panels):
    def series(stage, slot, role):
        require((stage, slot) == ("test", d.SLOT), "case movie source")
        return panels[role]

    return SimpleNamespace(series=series)


def plan():
    return (("discovery", PhaseStudy()), ("replication", Study()))


def describe(folder, render):
    rows = []
    for panel, study in plan():
        panels = example.programs(study) if panel == "discovery" else study.panels
        view = series_view(panels)
        picks = example.pick({k: v.outcomes for k, v in panels.items()})
        playback = (
            closing(
                MatchedStarts(
                    sim.make_env(sim.PEG, False), study.root / "test" / sim.PEG, replay=True
                )
            )
            if render and picks
            else nullcontext()
        )
        with playback as env:
            for choice in picks:
                i = choice["index"] - 1
                scene = panels["parent"].scenes[i]
                base = f"{panel}-{i + 1:04d}"
                record = {
                    "panel": panel,
                    "slot": d.SLOT,
                    **choice,
                    "scene": scene,
                    "receipt": study.receipts["test"],
                    "before": panels["parent"].outcomes[i],
                }
                items = {}
                for role in d.ROLES:
                    pick = {**record, "proposed": panels[role].outcomes[i]}
                    items[role] = movies.clip(
                        view,
                        pick,
                        role,
                        base + "-" + role,
                        env,
                        folder,
                        source_file=d.source_path(role),
                    )
                grid = movies.align(
                    folder, base + ".mp4", record, list(items.values()), render, headings=HEADINGS
                )
                rows.append({**record, "programs": items, "grid": grid})
    return {"clips": rows}


def verify(directory=DIRECTORY):
    report = logs.read(directory / "index.json")
    require(report == describe(directory, False), "fixed-program video metadata")
    files = {"index.json"}
    for row in report["clips"]:
        files.add(row["grid"]["file"])
        files.update(v["file"] for v in row["programs"].values())
    require(files == {p.name for p in directory.iterdir()}, "video set")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        require(not DIRECTORY.exists(), "new case recordings")
        with tempfile.TemporaryDirectory(dir=DIRECTORY.parent) as tmp:
            out = Path(tmp) / "videos"
            out.mkdir()
            logs.write(out / "index.json", describe(out, True))
            verify(out)
            out.rename(DIRECTORY)
    for row in verify()["clips"]:
        print(row["panel"], row["index"], row["reasons"])
