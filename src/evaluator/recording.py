"""Portable action logs and verification by a fresh simulator run."""

import json
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

import numpy as np

from . import simulator as sim
from .rollout import Episode, run_episode


@contextmanager
def video(env, path: Path | None):
    """Stream reset + every step. Only the recorder sees the spectator view."""
    if path is None:
        yield None
        return
    import imageio_ffmpeg

    if path.suffix.lower() != ".mp4":
        raise ValueError("Video path must end in .mp4")
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    # A stopped renderer or encoder must not leave a finished-looking MP4.
    pending = path.with_suffix(".partial.mp4")
    if pending.exists():
        raise FileExistsError(f"Refusing to overwrite {pending}")
    frames = 0
    size = sim.RESOLUTION
    writer = imageio_ffmpeg.write_frames(
        str(pending),
        (size * 3, size * 2),
        fps=env.unwrapped.control_freq,
        codec="libx264",
        output_params=["-movflags", "+faststart"],
        ffmpeg_log_level="error",
    )
    writer.send(None)

    def capture(obs):
        nonlocal frames
        main = sim.array(env.unwrapped.render_rgb_array())[0]
        sensors = np.vstack([obs.cameras[name].rgb for name in sim.CAMERAS])
        writer.send(np.hstack([main, sensors]))
        frames += 1

    try:
        yield capture
    finally:
        writer.close()
    if not pending.is_file() or not frames:
        raise RuntimeError(f"No video produced at {pending}")
    encoded, _ = imageio_ffmpeg.count_frames_and_secs(str(pending))
    if encoded != frames:
        raise RuntimeError(f"Expected {frames} frames in {pending}, encoded {encoded}")
    pending.rename(path)


def write_json(path: Path, data: dict):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=2, allow_nan=False)
        file.write("\n")


def record(episode: Episode, metadata: dict, policy: str, timeout: float) -> dict:
    return {
        "schema": 2,
        "simulator": metadata,
        "policy": policy,
        "policy_timeout_s": timeout,
        "success": episode.success,
        "episode": asdict(episode),
    }


def save(path: Path, episode: Episode, metadata: dict, policy: str, timeout: float):
    write_json(path, record(episode, metadata, policy, timeout))


def read(path: Path, *, expected_policy: str | None = None) -> tuple[Episode, dict]:
    data = json.loads(path.read_text())
    if data["schema"] not in (1, 2):
        raise ValueError(f"Unknown log format in {path}")
    if expected_policy is not None and data["policy"] != expected_policy:
        raise ValueError(f"Policy mismatch in {path}")
    episode = Episode(**data["episode"])
    if data["schema"] == 2 and not episode.reset_sensor_hash:
        raise ValueError(f"Missing reset sensor digest in {path}")
    if episode.success is not data["success"]:
        raise ValueError(f"Inconsistent success and outcome in {path}")
    return episode, data["simulator"]


def replay(env, saved: Episode, metadata: dict, video_path: Path | None = None):
    """Verify an action stream, including the prefix before a policy failure."""
    physics_only = metadata["settings"]["render_backend"] == "none"
    if env.spec.id != saved.task or sim.metadata(env, physics_only) != metadata:
        raise ValueError("Replay requires the recorded task, simulator versions and settings")
    if physics_only and video_path:
        raise ValueError("Physics-only recordings have no cameras")
    if len(saved.state_hashes) != len(saved.actions) + 1:
        raise ValueError("Expected one reset digest and one digest per action")

    stream = iter(saved.actions)
    with video(env, video_path) as capture:
        actual = run_episode(
            env,
            lambda obs: next(stream, None),
            seed=saved.seed,
            max_steps=saved.limit,
            physics_only=physics_only,
            on_frame=capture,
        )
    if saved.layout_hash != actual.layout_hash:
        raise ValueError("Initial object layout changed on replay")
    if saved.reset_sensor_hash is not None and saved.reset_sensor_hash != actual.reset_sensor_hash:
        raise ValueError("Initial public sensor frame changed on replay")
    if saved.milestones != actual.milestones:
        raise ValueError("Private progress milestones changed on replay")
    for step, (expected, observed) in enumerate(
        zip(saved.state_hashes, actual.state_hashes, strict=True)
    ):
        if expected != observed:
            raise ValueError(f"Simulator state diverged at step {step}")
    if actual.actions != saved.actions:
        raise ValueError("Action sequence or episode length changed on replay")
    # Only executed actions are saved. A failed callback has no action to replay,
    # so exhausting the stream returns None, which the validator rejects.
    expected = saved.outcome
    if expected in {"policy_timeout", "policy_error"}:
        expected = "invalid_action"
    if (expected, saved.terminated, saved.truncated) != (
        actual.outcome,
        actual.terminated,
        actual.truncated,
    ):
        raise ValueError("Native termination or outcome changed on replay")
