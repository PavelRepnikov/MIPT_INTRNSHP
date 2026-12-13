"""Fixed-size, little-endian sensor and action messages. No object deserialization."""

import struct

import numpy as np

from .policy import Camera, Observation

CAMERAS = ("base_camera", "hand_camera")
RESOLUTION = 256
MAX_SOURCE = 64 * 1024
LENGTH = struct.Struct("<I")
READY = b"R"
RESPONSE = struct.Struct("<B7f")
OK, INVALID, BAD_SOURCE, EXCEPTION, MEMORY = range(5)
# For a four-phase program the status byte can also be one of these four
# successful action tags. The sensor payload and reply size are unchanged.
PHASE_OK = range(8, 12)
# On EXCEPTION only, the first two unused action fields may carry a type
# index and a line number. No user-controlled text crosses the boundary.
EXCEPTIONS = (
    "Exception",
    "NameError",
    "UnboundLocalError",
    "AttributeError",
    "KeyError",
    "IndexError",
    "TypeError",
    "ValueError",
    "ZeroDivisionError",
    "OverflowError",
    "RuntimeError",
    "AssertionError",
    "LinAlgError",
)

# Order is part of the wire format. Never iterate over arbitrary observation keys.
_JOINTS = np.dtype([("qpos", "<f4", 9), ("qvel", "<f4", 9)])
_IMAGE = np.dtype(
    [
        ("rgb", "u1", (RESOLUTION, RESOLUTION, 3)),
        ("depth_m", "<f4", (RESOLUTION, RESOLUTION)),
        ("intrinsic_cv", "<f4", (3, 3)),
        ("extrinsic_cv", "<f4", (3, 4)),
    ]
)
_RGBD = np.dtype([("joints", _JOINTS), *[(name, _IMAGE) for name in CAMERAS]])


def frame_size(physics_only: bool) -> int:
    return _JOINTS.itemsize if physics_only else _RGBD.itemsize


def encode(obs: Observation, physics_only: bool) -> bytes:
    """Copy only approved numeric fields into a packed, padding-free buffer."""
    data = np.empty((), dtype=_JOINTS if physics_only else _RGBD)
    joints = data if physics_only else data["joints"]
    joints["qpos"], joints["qvel"] = obs.qpos, obs.qvel
    if not physics_only:
        for name in CAMERAS:
            camera = obs.cameras[name]
            for field in _IMAGE.names:
                data[name][field] = getattr(camera, field)
    return data.tobytes()


def decode(payload: bytes, physics_only: bool) -> Observation:
    if len(payload) != frame_size(physics_only):
        raise ValueError("Unexpected sensor frame length")
    data = np.frombuffer(payload, dtype=_JOINTS if physics_only else _RGBD)[0]
    joints = data if physics_only else data["joints"]
    cameras = {}
    if not physics_only:
        for name in CAMERAS:
            cameras[name] = Camera(**{field: data[name][field] for field in _IMAGE.names})
    return Observation(joints["qpos"], joints["qvel"], cameras)
