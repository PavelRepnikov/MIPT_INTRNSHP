"""A single, explicitly post-hoc illustration of the simultaneous goal requirements."""

import argparse
import tempfile
import time
from pathlib import Path

from . import check, goals

HERE = goals.HERE
MP4, PNG, META = "cap/episode.mp4", "cap/episode.png", "cap/manifest.json"


def binding(home):
    row = goals.selected(home)
    return {
        "record": row["record"],
        "still": int(row[goals.SPECIAL]),
        "steps": int(row["steps"]),
        "result": check.digest(check.read(home / "receipts/result.json")),
    }


def read(home=HERE, *, dest=None):
    dest = home / "cap" if dest is None else dest
    clip = check.read(dest / "manifest.json")
    check.require(
        all(clip[k] == v for k, v in binding(home).items())
        and clip["hz"] > 0
        and len(clip["hand"]) == clip["steps"] + 1
        and check.sha((dest / "episode.mp4").read_bytes()) == clip["sha256"]
        and check.sha((dest / "episode.png").read_bytes()) == clip["poster"],
        "post-hoc assembly illustration",
    )
    return clip


def tape(root):
    from discovery import closed_loop
    from retention.replay import jobs_from

    from . import dataset, replay

    info = binding(HERE)
    check.require(dataset.chain(root) == info["result"], "matching result")
    (job,) = (j for j in jobs_from(replay.trials()) if j["record"] == info["record"])
    result = closed_loop.original(root / job["unit"], job)
    info.update(hz=result["simulator"]["control_hz"], hand=result["hand"])
    check.require(goals.audit()[job["record"]] == goals.controls(result), "same gripper trace")
    return info, job, result


def verify(root, dest=HERE / "cap"):
    import imageio_ffmpeg

    from lessons import films

    expected, _, _ = tape(root)
    clip = read(dest=dest)
    check.require(all(clip[k] == v for k, v in expected.items()), "episode metadata")
    check.require(
        imageio_ffmpeg.count_frames_and_secs(str(dest / "episode.mp4"))[0] == clip["steps"] + 1
        and films.poster(dest / "episode.mp4", clip["still"])
        == (dest / "episode.png").read_bytes(),
        "synchronized frames",
    )
    return clip


def create(root, dest):
    from discovery import design
    from evaluator import recording, simulator
    from evaluator.rollout import Episode
    from lessons import films
    from search import logs
    from search.resets import MatchedStarts

    dest.parent.mkdir(parents=True, exist_ok=True)
    check.require(not dest.exists() and not dest.is_symlink(), "unused destination")
    info, job, result = tape(root)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=dest.parent) as name:
        tmp = Path(name)
        (tmp / "cap").mkdir()
        env = simulator.make_env(design.TASKS["assembly"], False)
        try:
            recording.replay(
                MatchedStarts(env, root / job["unit"] / "frames/assembly", replay=True),
                Episode(**result["episode"]),
                result["simulator"],
                tmp / MP4,
            )
        finally:
            env.close()
        (tmp / PNG).write_bytes(films.poster(tmp / MP4, info["still"]))
        logs.write(
            tmp / META,
            {
                **info,
                "sha256": check.sha((tmp / MP4).read_bytes()),
                "poster": check.sha((tmp / PNG).read_bytes()),
                "seconds": time.monotonic() - start,
            },
        )
        (tmp / "cap").rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--dest", type=Path, default=HERE / "cap")
    args = parser.parse_args()
    if args.save:
        create(args.root, args.dest)
    clip = verify(args.root, args.dest)
    print("Cap", clip["record"], clip["steps"], clip["still"])


if __name__ == "__main__":
    main()
