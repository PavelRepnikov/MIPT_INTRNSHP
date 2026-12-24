"""Pair policies on a real public reset frame without resampling any scene."""

import hashlib
from dataclasses import replace

import numpy as np

from evaluator import protocol
from evaluator import simulator as sim

from . import logs

MAX_ROUNDED_CHANNELS = 8


def compare_frames(reference, captured):
    """Allow sparse RGB rounding only. No tolerance for depth or proprioception."""
    if reference == captured:
        return 0
    before = protocol.decode(reference, False)
    now = protocol.decode(captured, False)
    count = 0
    for name in protocol.CAMERAS:
        rgb = before.cameras[name].rgb
        current = now.cameras[name].rgb
        delta = np.abs(rgb.astype(np.int16) - current)
        count += int(np.count_nonzero(delta))
        if count > MAX_ROUNDED_CHANNELS or delta.max() > 1:
            raise ValueError("RGB reset difference exceeds the rounding allowance")
        # Replace just the RGB array in the comparison copy. Checking the
        # remaining bytes catches even a signed zero or one depth bit.
        now.cameras[name] = replace(now.cameras[name], rgb=rgb)
    if protocol.encode(now, False) != reference:
        raise ValueError("Reset joints, depth or camera calibration changed")
    return count


class MatchedStarts:
    """Verify physical state first, then deliver byte-identical public inputs."""

    def __init__(self, env, root, *, replay=False):
        self.env = env
        self.path = root / "starts"
        self.replay = replay
        self.capture = {}

    def __getattr__(self, name):
        return getattr(self.env, name)

    def reset(self, *, seed, options):
        raw, info = self.env.reset(seed=seed, options=options)
        frame = protocol.encode(sim.observe(raw, False), False)
        reset = logs.digest(
            [sim.metadata(self.env, False), sim.layout_hash(self.env), sim.state_hash(self.env)]
        )
        path = self.path / f"{seed}.bin"
        if not path.exists():
            if self.replay:
                raise ValueError(f"Missing reference frame for scene {seed}")
            self.path.mkdir(exist_ok=True)
            data = reset.encode("ascii") + frame
            pending = path.with_suffix(".tmp")
            pending.write_bytes(hashlib.sha256(data).digest() + data)
            pending.replace(path)
        data = path.read_bytes()
        if hashlib.sha256(data[32:]).digest() != data[:32] or data[32:96] != reset.encode("ascii"):
            raise ValueError(f"Corrupt frame or unmatched physical reset for scene {seed}")
        reference = data[96:]
        self.capture = {
            "raw_sensor_sha256": hashlib.sha256(frame).hexdigest(),
            "rounded_channels": compare_frames(reference, frame),
        }
        return protocol.decode(reference, False), info
