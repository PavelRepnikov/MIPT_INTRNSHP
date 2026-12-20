"""Matched examples chosen in panel order. Replay every state before accepting a clip."""

import argparse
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


def label(name):
    if name.startswith("patched_"):
        return summary.LABEL[name.removeprefix("patched_")] + " + opening repair"
    if name in summary.LABEL:
        return summary.LABEL[name]
    return summary.METHOD[name.split("/")[1]]


def clip(folder, env, position, name, result):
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
        "label": label(name),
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


def describe(root, folder, env=None, *, aperture_root=aperture.ROOT):
    plan = logs.read(d.LOCK)["plan"]
    receipt = logs.read(d.RECEIPTS["assessment"])
    final = receipt["data"]
    extra = logs.read(aperture.RECEIPTS["assessment"])
    require(extra["layouts"] == receipt["layouts"], "matched aperture replays")
    policies = {
        **final["policies"],
        **final["groups"],
        **{"patched_" + k: v for k, v in extra["data"]["policies"].items()},
    }
    clips = {}
    cases = []
    selected = [
        *examples(plan, final),
        *group_examples(plan, final),
        *repairs(plan, final, extra["data"]),
    ]
    for tag, title, i, left, right in selected:
        seed = plan["assessment"][i]
        trials = []
        files = []
        for name in (left, right):
            program = policies[name]["policy"]
            base = aperture_root if name.startswith("patched_") else root
            r = diagnose.trajectory(base / "assessment", seed, program)
            trials.append(r)
            if (i, name) not in clips:
                clips[i, name] = clip(folder, env, i + 1, name, r)
            files.append(clips[i, name]["file"])
        change, matched = diagnose.divergence(*trials)
        require(matched, "matched video prefix")
        cases.append(
            {
                "tag": tag,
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
        "pairs": cases,
        "videos": {c["file"]: c for c in clips.values()},
    }


def build(root, folder, *, aperture_root=aperture.ROOT):
    require(not folder.exists(), "new video directory")
    folder.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        path = Path(tmp) / "videos"
        path.mkdir()
        with closing(sim.make_env(sim.PEG, False)) as raw:
            env = MatchedStarts(raw, root / "assessment", replay=True)
            data = describe(root, path, env, aperture_root=aperture_root)
        logs.write(path / "index.json", data)
        path.rename(folder)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--aperture-root", type=Path, default=aperture.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        data = describe(args.root, args.out, aperture_root=args.aperture_root)
        require(data == logs.read(args.out / "index.json"), "video manifest")
    else:
        data = build(args.root, args.out, aperture_root=args.aperture_root)
    print(f"{len(data['videos'])} clips in {len(data['pairs'])} comparisons")


if __name__ == "__main__":
    main()
