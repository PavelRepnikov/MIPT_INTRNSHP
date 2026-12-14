"""Replay each native insertion from the collection and its available search parent."""

import argparse
import csv
import tempfile
from contextlib import closing
from pathlib import Path

from evaluator import recording, sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs

from . import approach, discovery, evidence, mechanism, paired_view


class _Trace(approach.PegReplay):
    """Measure native position only on replay. The controller never gets these values."""

    def reset(self, **kwargs):
        self.trace = []
        return super().reset(**kwargs)

    def step(self, action):
        result = super().step(action)
        info = result[-1]
        radius = self.unwrapped.box_hole_radii.item()
        head = sim.array(info["peg_head_pos_at_hole"])[0]
        self.trace.append(
            {
                "action": self.tick,
                **{f"{k}_mm": round(1000 * float(v), 4) for k, v in zip("xyz", head, strict=True)},
                "radius_mm": round(1000 * radius, 4),
                "gap_mm": round(approach.gap_mm(head, radius), 4),
                "native_success": int(info["success"].item()),
            }
        )
        return result


def _cases(root):
    """Deduplicate identical episodes at multiple checkpoints, retaining all credits."""
    manifest, result = records.results(root)
    if set(manifest["spec"]["tasks"]) != {sim.PEG} or manifest["spec"]["methods"] != ["phase"]:
        raise ValueError("Expected a phase-only peg collection")
    sources, cases, files = {}, {}, {}
    for job in result["jobs"]:
        folder = root / "searches" / job["key"]
        history = logs.read(folder / "checkpoint.json")["history"]

        def include(row, scene, path, panel, seed=job["seed"], folder=folder):
            slot = row["slot"]
            name = f"{seed}-{slot}"
            source = sandbox.load_source(logs.folder(folder, slot) / "program.py")
            if sandbox.identifier(source) != row["policy"]:
                raise ValueError("Program differs from the original proposal")
            sources[name + ".py.txt"] = source
            stem = f"{name}-{scene}"
            episode, _ = recording.read(path, expected_policy=row["policy"])
            item = {
                "policy": row["policy"],
                "operation": row["operation"],
                "changed": row.get("changed", []),
                "outcome": episode.outcome,
                "milestones": episode.milestones,
                "actions": len(episode.actions),
                "state_sha256": logs.digest(episode.state_hashes),
            }
            previous = cases.setdefault(stem, {**item, "panels": []})
            if any(previous[k] != v for k, v in item.items()):
                raise ValueError("Repeated checkpoint produced a different trajectory")
            if panel:
                previous["panels"].append(panel)
            files[stem] = path
            return stem, episode

        for panel, at, batch, path in discovery._batches(root, job):
            if batch["status"] != "evaluated" or not batch["successes"]:
                continue
            row = history[batch["slot"] - 1]
            for t in batch["trials"]:
                scene = t["seed"]
                file = path / f"{scene}.json"
                if not logs.read(file)["success"]:
                    continue
                label = f"{panel}-{at}" if panel == "validation" else panel
                name, child = include(row, scene, file, label)
                anchor = row.get("edit", {}).get("anchor")
                if panel != "search" or not anchor:
                    continue
                original = logs.folder(folder, anchor) / f"{scene}.json"
                parent_id, parent = include(history[anchor - 1], scene, original, None)
                same, first = mechanism._action_change(vars(parent), vars(child))
                if first and parent.state_hashes[:first] != child.state_hashes[:first]:
                    raise ValueError("State diverged before the first changed command")
                if same and parent.state_hashes != child.state_hashes:
                    raise ValueError("Identical commands produced different states")
                cases[name].update(
                    parent=parent_id, identical_actions=same, first_changed_action=first
                )
    if not cases:
        raise ValueError("No insertion in this collection")
    return cases, sources, files


def _view(root, cases, traces):
    manifest, result = records.results(root)
    panels = manifest["spec"]["tasks"][sim.PEG]
    sizes = {k: len(panels[k]) for k in ("search", "validation", "research")}
    runs = {}
    for job in result["jobs"]:
        seed = str(job["seed"])
        if not any(k.startswith(seed + "-") for k in cases):
            continue
        rows = logs.read(root / "searches" / job["key"] / "checkpoint.json")["history"]
        runs[seed] = {
            "proposals": [
                {
                    "id": r["slot"],
                    "parent": r["parent"],
                    "status": r["status"],
                    "change": ", ".join(r.get("changed", [])) or r["operation"],
                    "wins": r["successes"],
                }
                for r in rows
            ],
            "validation": [
                [item["checkpoint"], item["validation"]["slot"], item["validation"]["successes"]]
                for item in job["curve"]
            ],
            "selected": job["research"]["slot"],
            "research": job["research"]["successes"],
        }
    data = {
        "runs": runs,
        "total": len(result["jobs"]),
        "sizes": sizes,
        "clips": cases,
        "gap": {name: [r["gap_mm"] for r in traces if r["clip"] == name] for name in cases},
    }
    return paired_view.static_page(Path(__file__).with_suffix(".html"), "__INSERTIONS__", data)


def _index(directory, cases, traces):
    return {
        "clips": cases,
        "video_sha256": {k: records.file_hash(directory / f"{k}.mp4") for k in cases},
        "trace_sha256": logs.digest(traces),
    }


def export(root, directory, *, reference=False):
    """Use the archived commands for the clips. Whole-program checks run separately."""
    cases, sources, files = _cases(root)
    if not reference:
        directory.mkdir(parents=True)
        for path, data in sources.items():
            (directory / path).write_bytes(data)

    with closing(
        _Trace(sim.make_env(sim.PEG, False), root / "panels" / sim.PEG, replay=True)
    ) as env:
        traces = []
        for name, file in files.items():
            episode, meta = recording.read(file, expected_policy=cases[name]["policy"])
            video = None if reference else directory / f"{name}.mp4"
            recording.replay(env, episode, meta, video)
            traces.extend({"clip": name, **r} for r in env.trace)
    if reference:
        if traces != _read(directory):
            raise ValueError("Replayed peg trajectory changed")
    else:
        with (directory / "trajectory.csv").open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=traces[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(traces)
        logs.write(directory / "index.json", _index(directory, cases, traces))
        (directory / "index.html").write_text(_view(root, cases, traces))
    return verify(root, directory)


def _read(directory):
    with (directory / "trajectory.csv").open(newline="") as stream:
        return [
            {
                "clip": r["clip"],
                "action": int(r["action"]),
                **{k: float(r[k]) for k in ("x_mm", "y_mm", "z_mm", "radius_mm", "gap_mm")},
                "native_success": int(r["native_success"]),
            }
            for r in csv.DictReader(stream)
        ]


def verify(root, directory):
    """Check original sources, milestone and success times, and one row per command."""
    cases, sources, _ = _cases(root)
    traces = _read(directory)
    if logs.read(directory / "index.json") != _index(directory, cases, traces):
        raise ValueError("Insertion clips disagree with archived trajectories")
    if set(cases) != {r["clip"] for r in traces}:
        raise ValueError("Unexpected trajectory in clip table")
    if (directory / "index.html").read_text() != _view(root, cases, traces):
        raise ValueError("The insertion viewer differs from the original records")
    for path, data in sources.items():
        if (directory / path).read_bytes() != data:
            raise ValueError("Displayed code differs from executed program")
    import imageio_ffmpeg

    for name, case in cases.items():
        steps = case["actions"]
        rows = [r for r in traces if r["clip"] == name]
        success = case["outcome"] == "success"
        frames, _ = imageio_ffmpeg.count_frames_and_secs(str(directory / f"{name}.mp4"))
        if (
            frames != steps + 1
            or [r["action"] for r in rows] != list(range(1, steps + 1))
            or [r["action"] for r in rows if r["native_success"]] != ([steps] if success else [])
        ):
            raise ValueError(f"Actions, frames or native success disagree for {name}")
    return {
        "successes": sum(len(r["panels"]) for r in cases.values()),
        "clips": len(cases),
        "programs": len(sources),
        "actions": len(traces),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    folder = parser.add_mutually_exclusive_group(required=True)
    folder.add_argument("--output", type=Path)
    folder.add_argument("--reference", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "study"
        evidence.unpack(args.archive, root)
        print(export(root, args.output or args.reference, reference=bool(args.reference)))


if __name__ == "__main__":
    main()
