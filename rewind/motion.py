"""Public observations and bounded actions only. No scene IDs or simulator state."""

import math
import random
from dataclasses import dataclass

import numpy as np

from evaluator import robot
from wrist import advance_signal, tip_motion

LAST_TRIGGER = 80
MENU_SEED = 2026121903


def warning(readings, actions):
    """The first updated wrist warning is known at the END of its five commands."""
    _, flags = tip_motion.excursions(readings, actions)
    if not flags:
        return None
    start = min(flags)
    end = start + advance_signal.WINDOW
    if end > LAST_TRIGGER or flags[start][0] != "tip":
        return None
    return end


@dataclass(frozen=True)
class Move:
    # Linear distances in mm, angles in degrees, time in control ticks.
    ticks: int
    shift: float
    drive: float
    center: float
    align: float
    side: float
    height: float
    pitch: float
    yaw: float
    refit: bool


def menu():
    """Two fixed references and 30 stratified draws, shared across every stall."""
    moves = [
        Move(0, 0, 18, 0, 0, 0, 0, 0, 0, False),
        Move(0, 0, 18, 1, 1, 0, 0, 0, 0, False),
    ]
    rng = random.Random(MENU_SEED)
    for broad in (True, False):
        # Latin hypercube in each box. The two boxes explore different scales.
        def axis(low, high):
            values = [round(low + (high - low) * (i + rng.random()) / 15, 5) for i in range(15)]
            rng.shuffle(values)
            return values

        offset, angle = (6, 3) if broad else (3, 1.2)
        refit = [True, False] * 7 + [broad]
        rng.shuffle(refit)
        columns = (
            [int(v) for v in axis(1, 10)],
            axis(-35, 15),
            axis(7, 30),
            axis(-0.25, 1.75) if broad else axis(0.8, 1.2),
            axis(-0.35, 1.45) if broad else axis(0.6, 1.25),
            axis(-offset, offset),
            axis(-offset, offset),
            axis(-angle, angle),
            axis(-angle, angle),
            refit,
        )
        moves.extend(Move(*values) for values in zip(*columns, strict=True))
    return moves


def rotation(vector):
    """Axis-angle increment in table coordinates, capped at ten degrees."""
    vector = np.asarray(vector, dtype=float)
    norm = float(np.linalg.norm(vector))
    if norm < 1e-12:
        return np.eye(3)
    angle = min(norm, math.radians(10))
    x, y, z = vector / norm
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * skew + (1 - math.cos(angle)) * (skew @ skew)


def target(move, hand, peg, half, opening):
    """Turn a sampled correction about the measured peg tip into a tool target."""
    axes = opening[:3, :3]
    point = peg[:3, 3] + half[0] * peg[:3, 0]
    offset = axes[:, 1:].T @ (point - opening[:3, 3])
    shift = np.array([move.side, move.height]) * 0.001 - move.center * offset
    turn = move.align * np.cross(peg[:3, 0], axes[:, 0])
    turn += axes[:, 1:] @ np.radians([move.pitch, move.yaw])
    delta = rotation(turn)
    # Compensate for rotation of the lever between the tool and the tip.
    pivot = point + delta @ (hand[:3, 3] - point)
    result = np.eye(4)
    result[:3, 3] = pivot + axes[:, 1:] @ np.clip(shift, -0.04, 0.04)
    result[:3, :3] = delta @ hand[:3, :3]
    return result


class Continuation:
    """One sensor-based movement, fixed before the first alternative command."""

    def __init__(self, move, observer, obs):
        self.move = move
        self.opening = observer.goal
        self.axis = self.opening[:3, 0]
        self.half = observer.track.scene.parts[0].half
        hand = robot.fk(obs.qpos)
        expected = hand @ np.linalg.inv(observer.track.grip)
        fit = robot.track_peg(obs, expected, self.half)
        if fit is None:
            raise ValueError("A continuous wrist measurement is required")
        self.relative = np.linalg.inv(hand) @ fit
        self.goal = target(move, hand, fit, self.half, self.opening)
        self.tick = 0
        self.refitted = None

    def __call__(self, obs):
        hand = robot.fk(obs.qpos)
        move = self.move
        if self.tick == move.ticks and move.refit:
            fit = robot.track_peg(obs, hand @ self.relative, self.half)
            self.refitted = fit is not None
            if self.refitted:
                self.goal = target(move, hand, fit, self.half, self.opening)
        point = self.goal[:3, 3]
        if self.tick < move.ticks:
            forward = move.shift / 1000
        else:
            forward = self.axis @ (hand[:3, 3] - point) + move.drive / 1000
        self.tick += 1
        return robot.move(
            obs.qpos, point + self.axis * forward, self.goal[:3, :3], grip=robot.CLOSE
        )
