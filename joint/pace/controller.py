"""Bounded alignment and push strategies for the frozen trial 14 motor program."""

import inspect
from dataclasses import astuple, dataclass

import numpy as np

from evaluator import protocol

from ..policy import require

BOUNDS = {
    "trigger": (0, 32),
    "tolerance10": (5, 110),
    "wait": (2, 11),
    "ramp": (7, 14),
    "travel": (-20, 32),
    "gain10": (7, 24),
    "side10": (-16, 16),
    "up10": (-16, 16),
    "looks": (0, 2),
}


@dataclass(frozen=True)
class Pace:
    trigger: int
    tolerance10: int
    wait: int
    ramp: int
    travel: int = 0
    gain10: int = 10
    side10: int = 0
    up10: int = 0
    looks: int = 0

    def __post_init__(self):
        for k, (lo, hi) in BOUNDS.items():
            n = getattr(self, k)
            require(type(n) is int, k)
            if k == "tolerance10" and n == -1:
                require(astuple(self) == (0, -1, 5, 13, 0, 10, 0, 0, 0), "fixed wait")
            else:
                require(lo <= n <= hi, k)
        require(self.wait + self.ramp <= 19, "full target by command 100")


WAIT = Pace(0, -1, 5, 13)
FEEDBACK = Pace(3, 30, 5, 13)


def offset_mm(tool, relative, half, target):
    """Predicted tip relative to the desired axis using only public observations."""
    tip = tool @ relative @ np.array([half[0], 0.0, 0.0, 1.0])
    return 1000 * (target[:3, 1:3].T @ (tip[:3] - target[:3, 3]))


def timed(original, settings, helpers):
    """Replace only the placement phase. The first call is command 82."""
    trigger, tolerance, wait, ramp, travel, gain, side, up, looks = settings
    active = False
    start = None
    relative = None
    rotation = None
    hand_target = None
    ready = None

    def place(obs, mem, tick, cycle):
        nonlocal active, start, relative, rotation, hand_target, ready
        if cycle or mem.get("tool_pre") is None or mem.get("target") is None:
            return original(obs, mem, tick, cycle)
        q = np.array(obs.qpos, dtype=float)
        fixture = mem["target"]
        half = mem["peg_half"]
        hand = helpers.fk(q)
        if tick == 0:
            relative = np.eye(4)
            relative[:3, :3] = mem["rel_R"]
            relative[:3, 3] = mem["rel_t"]
            active = np.max(abs(offset_mm(hand, relative, half, fixture))) >= trigger
            if active:
                rotation = mem["R_tool_trans"]
        if not active:
            return original(obs, mem, tick, cycle)

        forward = fixture[:3, 0]
        cross = fixture[:3, 1:3]
        bias = cross @ np.array([side, up]) / 10000
        if start is None:
            if (tick == 0 and looks) or (looks == 2 and tick == wait // 2):
                updated = helpers.track_peg(obs, hand @ relative, half)
                if updated is not None:
                    relative = np.linalg.inv(hand) @ updated
                    rotation = mem["pre_R"] @ relative[:3, :3].T
            error = offset_mm(hand, relative, half, fixture) - np.array([side, up]) / 10
            behind = mem["pre_pos"] - rotation @ relative[:3, 3] + bias
            if tick < wait and np.max(abs(error)) > tolerance / 10:
                advance = travel * (tick + 1) / (1000 * wait)
                extra = np.clip((gain / 10 - 1) * error, -30, 30)
                waypoint = behind + forward * advance - cross @ extra / 1000
                return helpers.move(q, waypoint, rotation, grip=helpers.CLOSE), False
            start = tick
            ready = behind + forward * (travel * start / (1000 * wait))
            final = fixture[:3, 3] + forward * 0.004
            final[2] = fixture[2, 3]
            hand_target = final - rotation @ relative[:3, 3] + bias

        step = tick - start
        if step >= 17:
            return helpers.gripper(helpers.OPEN), False
        alpha = min(1.0, (step + 1) / ramp)
        waypoint = (1 - alpha) * ready + alpha * hand_target
        return helpers.move(q, waypoint, rotation, grip=helpers.CLOSE), False

    return place


def compile_policy(parent, pace):
    """Keep opening inference, pickup, transport and recovery byte for byte."""
    require(isinstance(pace, Pace), "bounded timing")
    require(b"_phases = (perceive, grasp, transport, place)" in parent, "four phases")
    require(b"(tick + 1) / 13.0" in parent and b"(0.004)" in parent, "trial 14 drive")
    source = "\n\n".join(inspect.getsource(f) for f in (offset_mm, timed))
    activation = f"_phases = _phases[:3] + (timed(place, {astuple(pace)!r}, robot),)"
    result = parent + f"\n\n{source}\n\n{activation}\n".encode()
    require(len(result) <= protocol.MAX_SOURCE, "sandbox program size")
    return result
