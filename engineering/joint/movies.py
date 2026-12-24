"""Matched examples chosen in panel order. Replay every state before accepting a clip."""

import argparse
import csv
import tempfile
from contextlib import closing
from hashlib import sha256
from pathlib import Path

import imageio_ffmpeg

from evaluator import recording, rollout
from evaluator import simulator as sim
from report.approach import gap_mm
from search import logs
from search.resets import MatchedStarts

from . import design as d
from . import diagnose, summary
from .aperture import design as aperture
from .pace import design as pace
from .pace.publish import LABELS as TIMING_LABELS
from .pace.publish import MILESTONE
from .policy import require

OUT = d.HERE / "videos"


def examples(plan, final):
    """Show counterexamples as well as improvements whenever they exist."""
    policies = final["policies"]
    pairs = [
        ("gain", "A new insertion", "incumbent", "selected", "-W"),
        ("loss", "An insertion lost", "incumbent", "selected", "W-"),
        ("grasp", "Changing where the fingers close", "start_grasp", "selected", "-W"),
        ("refit", "Measuring the peg again", "no_refit", "selected", "-W"),
        ("recovery", "A recovery that helped", "no_rescue", "selected", "-W"),
        ("setback", "A recovery that hurt", "no_rescue", "selected", "W-"),
        ("miss", "Both controllers miss", "incumbent", "selected", "--"),
        ("agree", "Both controllers succeed", "incumbent", "selected", "WW"),
    ]
    for tag, title, left, right, pattern in pairs:
        outcomes = zip(policies[left]["outcomes"], policies[right]["outcomes"], strict=True)
        for i, (a, b) in enumerate(outcomes):
            if ("W" if a == "W" else "-") + ("W" if b == "W" else "-") == pattern:
                yield tag, title, i, left, right
                break
    selected = final["groups"]
    for tag, title, goal in (
        ("together", "Joint search gains a win", "-W"),
        ("staged", "One stage at a time gains a win", "W-"),
    ):
        for index, group in enumerate(plan["groups"], 1):
            left, right = (f"{group['seed']}/{m}" for m in ("staged", "joint"))
            hit = next(
                (
                    k
                    for k, (a, b) in enumerate(
                        zip(selected[left]["outcomes"], selected[right]["outcomes"], strict=True)
                    )
                    if ("W" if a == "W" else "-") + ("W" if b == "W" else "-") == goal
                ),
                None,
            )
            if hit is not None:
                yield tag, f"{title} in group {index}", hit, left, right
                break


def ablation_examples(final, existing):
    """Illustrate all four settings on the first layout solved only in combination."""
    policies = final["policies"]
    variants = {
        "start_grasp_no_refit": "Initial grip without wrist update",
        "start_grasp": "Initial grip with wrist update",
        "no_refit": "Selected grip without wrist update",
    }
    marks = [policies[k]["outcomes"] for k in ("selected", *variants)]
    available = {(i, left, right) for _, _, i, left, right in existing}
    for i, outcomes in enumerate(zip(*marks, strict=True)):
        if outcomes[0] == "W" and "W" not in outcomes[1:]:
            for name, title in variants.items():
                if (i, name, "selected") not in available:
                    yield f"ablation-{name}", title, i, name, "selected"
            break


def group_examples(plan, final):
    """Post hoc illustrations of the two largest gains and the largest reversal."""
    outcomes = final["groups"]
    groups = []
    for i, g in enumerate(plan["groups"], 1):
        left, right = (f"{g['seed']}/{m}" for m in ("staged", "joint"))
        changes = [
            int(b == "W") - int(a == "W")
            for a, b in zip(outcomes[left]["outcomes"], outcomes[right]["outcomes"], strict=True)
        ]
        groups.append((sum(changes), i, changes, left, right))
    for direction, limit in ((1, 2), (-1, 1)):
        candidates = [r for r in groups if direction * r[0] > 0]
        for delta, i, changes, left, right in sorted(candidates, key=lambda x: -direction * x[0])[
            :limit
        ]:
            title = f"Group {i} · joint search {delta:+d} on balance"
            yield f"group-{i}", title, changes.index(direction), left, right


def repairs(plan, final, patched):
    """Keep opening examples distinct from the original motion comparisons."""
    eligible = set(patched["eligible"])
    for parent, suffix in (("selected", "challenger"), ("incumbent", "prior")):
        remaining = {"-W": "gain", "W-": "loss"}
        if parent == "selected":
            remaining["--"] = "miss"
        for i, seed in enumerate(plan["assessment"]):
            if seed not in eligible:
                continue
            pattern = "".join(
                "W" if data["policies"][parent]["outcomes"][i] == "W" else "-"
                for data in (final, patched)
            )
            if pattern in remaining:
                match = remaining.pop(pattern)
                title = {"gain": "New insertion", "loss": "Lost insertion", "miss": "Both miss"}[
                    match
                ]
                yield (
                    "opening-" + suffix + "-" + match,
                    f"Opening repair · {suffix} · {title}",
                    i,
                    parent,
                    "patched_" + parent,
                )


def center_examples(plan, data):
    """Compare two estimates on the first shared start that separates them in each direction."""
    if not data["eligible"]:
        return
    layouts = {s: i for i, s in enumerate(plan["assessment"])}
    remaining = {"-W": "gain", "W-": "loss"}
    for seed, first in zip(data["eligible"], data["controls"]["center"]["outcomes"], strict=True):
        i = layouts[seed]
        second = data["policies"]["selected"]["outcomes"][i]
        change = "".join("W" if x == "W" else "-" for x in (first, second))
        if change in remaining:
            sign = remaining.pop(change)
            yield (
                f"opening-center-{sign}",
                f"Opening repair vs visible center · {sign}",
                i,
                "patched_center",
                "patched_selected",
            )


def timing_examples(data):
    """Keep the independent layout numbers and comparison directions explicit."""
    for tag, label, left, right in (
        ("drive", "Learned timing vs parent", "parent", "learned"),
        ("deadline", "Learned timing vs simple feedback", "feedback", "learned"),
        ("deploy", "Validation choice vs prior", "prior", data["preferred"]),
    ):
        missing = {"-W": "gain", "W-": "loss"}
        policies = data["policies"]
        rows = [policies[k]["outcomes"] for k in (left, right)]
        for i, marks in enumerate(zip(*rows, strict=True)):
            change = "".join("W" if status == "W" else "-" for status in marks)
            if change in missing:
                sign = missing.pop(change)
                yield (
                    f"pace-{tag}-{sign}",
                    f"{label} · {sign}",
                    i,
                    f"pace_{left}",
                    f"pace_{right}",
                )


def remaining_misses(data, seeds, rows):
    """First shared miss per observed failure type, in independent layout order."""
    seen = set()
    methods = data["policies"]
    for i, (seed, row) in enumerate(zip(seeds, rows, strict=True)):
        stage = row["learned_category"]
        require(
            seed == int(row["seed"])
            and i + 1 == int(row["layout"])
            and all(row[k] == methods[k]["outcomes"][i] for k in ("parent", "learned"))
            and stage in MILESTONE
            and (stage == "success") == (row["learned"] == "W"),
            "independent failure example",
        )
        if stage not in seen and row["learned"] == row["parent"] == "-":
            seen.add(stage)
            yield (
                "pace-drive-miss-" + stage,
                "Both miss · " + MILESTONE[stage],
                i,
                "pace_parent",
                "pace_learned",
            )


def label(name):
    if name == "patched_center":
        return "Visible center"
    if name.startswith("pace_"):
        return TIMING_LABELS[name.removeprefix("pace_")]
    if name.startswith("patched_"):
        return summary.LABEL[name.removeprefix("patched_")] + " + opening repair"
    if name in summary.LABEL:
        return summary.LABEL[name]
    return summary.METHOD[name.split("/")[1]]


def clip(folder, env, position, name, result, *, display=None):
    path = folder / f"layout-{position:03}-{name.replace('/', '-')}.mp4"
    episode = rollout.Episode(**result["episode"])
    settings = result["simulator"]
    if env is not None:
        print("Rendering", path.name, flush=True)
        recording.replay(env, episode, settings, path)
    count, seconds = imageio_ffmpeg.count_frames_and_secs(str(path))
    require(
        count == len(episode.actions) + 1 and abs(count / settings["control_hz"] - seconds) < 0.02,
        "frame count and clock",
    )
    return {
        "name": name,
        "label": label(name) if display is None else display,
        "file": path.name,
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "program": result["policy"],
        "episode": logs.digest(result["episode"]),
        "outcome": episode.outcome,
        "steps": len(episode.actions),
        "milestones": episode.milestones,
        "eligible_after": result["end"],
        "gap_mm": [round(gap_mm(x, result["radius"]), 3) for x in result["tip"]],
        "camera_n": [round(float(x[0]), 2) for x in result["contact"]],
        "peg_n": [round(float(x[1]), 2) for x in result["contact"]],
    }


def describe(root, folder, env=None, *, aperture_root=aperture.ROOT, pace_root=pace.ROOT):
    plan = logs.read(d.LOCK)["plan"]
    receipt = logs.read(d.RECEIPTS["assessment"])
    final = receipt["data"]
    extra = logs.read(aperture.RECEIPTS["assessment"])
    require(extra["layouts"] == receipt["layouts"], "matched aperture replays")
    new = logs.read(pace.RECEIPTS["assessment"])
    timing_seeds = logs.read(pace.LOCK)["plan"]["assessment"]
    require(set(timing_seeds).isdisjoint(plan["assessment"]), "fresh timing replays")
    timing_env = MatchedStarts(env.env, pace_root / "assessment", replay=True) if env else None
    policies = {
        **final["policies"],
        **final["groups"],
        **{"patched_" + k: v for k, v in extra["data"]["policies"].items()},
        **{"patched_" + k: v for k, v in extra["data"]["controls"].items()},
        **{"pace_" + k: v for k, v in new["data"]["policies"].items()},
    }
    clips = {}
    cases = []
    original = list(examples(plan, final))
    with (pace.HERE / "results/test.csv").open(newline="") as stream:
        failures = list(remaining_misses(new["data"], timing_seeds, csv.DictReader(stream)))
    selected = [
        *original,
        *ablation_examples(final, original),
        *group_examples(plan, final),
        *repairs(plan, final, extra["data"]),
        *center_examples(plan, extra["data"]),
        *timing_examples(new["data"]),
        *failures,
    ]
    for tag, title, i, left, right in selected:
        timing = tag.startswith("pace-")
        seed = timing_seeds[i] if timing else plan["assessment"][i]
        trials = []
        files = []
        for name in (left, right):
            program = policies[name]["policy"]
            base = pace_root if timing else aperture_root if name.startswith("patched_") else root
            r = diagnose.trajectory(base / "assessment", seed, program)
            trials.append(r)
            if (i, name) not in clips:
                clips[i, name] = clip(folder, timing_env if timing else env, i + 1, name, r)
            files.append(clips[i, name]["file"])
        change, matched = diagnose.divergence(*trials)
        require(matched, "matched video prefix")
        cases.append(
            {
                "tag": tag,
                "panel": "timing" if timing else "original",
                "title": title,
                "seed": seed,
                "layout": i + 1,
                "first_change": change,
                "fps": trials[0]["simulator"]["control_hz"],
                "files": files,
            }
        )
    require({c["file"] for c in clips.values()} == {p.name for p in folder.glob("*.mp4")}, "clips")
    return {
        "assessment": logs.digest(receipt),
        "aperture": logs.digest(extra),
        "pace": logs.digest(new),
        "pairs": cases,
        "videos": {c["file"]: c for c in clips.values()},
    }


def build(root, folder, *, aperture_root=aperture.ROOT, pace_root=pace.ROOT):
    require(not folder.exists(), "new video directory")
    folder.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        path = Path(tmp) / "videos"
        path.mkdir()
        with closing(sim.make_env(sim.PEG, False)) as raw:
            env = MatchedStarts(raw, root / "assessment", replay=True)
            data = describe(root, path, env, aperture_root=aperture_root, pace_root=pace_root)
        logs.write(path / "index.json", data)
        path.rename(folder)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--aperture-root", type=Path, default=aperture.ROOT)
    parser.add_argument("--pace-root", type=Path, default=pace.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    roots = {"aperture_root": args.aperture_root, "pace_root": args.pace_root}
    if args.verify:
        data = describe(args.root, args.out, **roots)
        require(data == logs.read(args.out / "index.json"), "video manifest")
    else:
        data = build(args.root, args.out, **roots)
    print(f"{len(data['videos'])} clips in {len(data['pairs'])} comparisons")


if __name__ == "__main__":
    main()
