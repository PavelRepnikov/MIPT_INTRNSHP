"""Fixed tie-breaker. This module receives observations only, never a simulator."""

import numpy as np

from evaluator import robot
from evaluator import simulator as sim

# Approximate visible surfaces at reset. Each range is in the public table frame.
# Held evidence may be farther from the jaws for a long peg or tool.
_GEOMETRY = {
    "StackCube-v1": (0.025, 0.046, 0.045),
    "StackPyramid-v1": (0.025, 0.046, 0.045),
    sim.PEG: (0.018, 0.054, 0.14),
    sim.PROCEDURAL: (0.031, 0.045, 0.06),
    sim.TOOLHANG: (0.008, 0.12, 0.08),
    sim.ASSEMBLY: (0.055, 0.165, 0.06),
}


def _points(task, camera, *, lifted):
    red, green, blue = camera.rgb.astype(np.int16).transpose(2, 0, 1)
    if task == sim.TOOLHANG:
        mask = camera.rgb.max(axis=2) < 70
    elif task == sim.ASSEMBLY:
        mask = (red > 20) & (red > green * 1.4) & (red > blue * 1.4)
    elif task in (sim.PROCEDURAL, "StackPyramid-v1"):
        mask = np.ptp(camera.rgb, axis=2) > 65
    else:
        mask = (red > 80) & (red > green * 1.4) & (red > blue * 1.4)
        if task == sim.PEG and not lifted:
            mask |= (camera.rgb.min(axis=2) > 115) & (np.ptp(camera.rgb, axis=2) < 36)
    return robot.point_cloud(camera, mask)


def pickup_points(task, obs, part="insert"):
    low, high, _ = _GEOMETRY[task]
    if task == sim.ASSEMBLY:
        fit = robot.landmarks(obs, part)
        if fit is None:
            return np.empty((0, 3))
        if part == "insert":
            high = 0.107
        else:
            low = 0.110
    views = []
    for camera in obs.cameras.values():
        points = _points(task, camera, lifted=False)
        x, y, z = points.T
        mask = (abs(x) < 0.32) & (abs(y) < 0.45) & (z > low) & (z < high)
        if task == sim.PEG:
            mask &= y < 0.08
        if task == sim.ASSEMBLY:
            mask &= np.linalg.norm(points[:, :2] - fit["pose"][:2, 3], axis=1) < 0.09
        views.append(points[mask])
    points = np.vstack(views)
    # A few isolated depth pixels are insufficient evidence of an object.
    if len(points) < 6:
        return np.empty((0, 3))
    return points[:: 1 + len(points) // 1024]


def _held(task, obs, pose, width):
    _, _, radius = _GEOMETRY[task]
    tool = pose[:3, 3]
    for camera in obs.cameras.values():
        points = _points(task, camera, lifted=True)
        # Exclude table-level objects remaining at the pickup site.
        raised = points[points[:, 2] > max(0.055, tool[2] - 0.03)]
        if task == sim.TOOLHANG:
            # The fingers are also dark. Only count material visible in the
            # gap between their inner faces, expressed in the wrist frame.
            x, y, z = ((raised - tool) @ pose[:3, :3]).T
            inside = (abs(y) < width / 2 - 0.003) & (abs(z) < 0.035) & (abs(x) < 0.03)
            if np.count_nonzero(inside) >= 5:
                return True
            continue
        if np.count_nonzero(((raised - tool) ** 2).sum(axis=1) < radius**2) >= 5:
            return True
    return False


class Monitor:
    """Track approach, sustained finger contact and motion with visible material.

    The signals are proxies for progress. A controller's transition requests
    and the evaluator's private object poses cannot advance this monitor.
    """

    def __init__(self, task, *, part="insert"):
        self.task = task
        self.part = part
        self.profile = robot.OSC if task in sim.OSC_TASKS else robot.MANISKILL
        self.tick = -1
        self.events = {}
        self.distance = None
        self.minimum_z = self.minimum_width = float("inf")
        self.opening = self.previous = self.stable = self.rise = 0
        self.grip = None
        self.lifted = False
        self.checks = 0

    def __call__(self, obs):
        self.tick += 1
        if self.tick == 0:
            self.points = pickup_points(self.task, obs, self.part)
        pose = self.profile.fk(obs.qpos)
        tool = pose[:3, 3]
        width = float(sum(obs.qpos[-2:]))
        self.minimum_z = min(self.minimum_z, tool[2])
        self.minimum_width = min(self.minimum_width, width)
        self.opening = max(self.opening, width)
        steady = abs(width - self.previous) < 0.002
        self.previous = width
        if not len(self.points) or "carry" in self.events:
            return
        distance = float(np.sqrt(((self.points - tool) ** 2).sum(axis=1).min()))
        self.distance = distance if self.distance is None else min(self.distance, distance)
        if distance < 0.045:
            self.events.setdefault("approach", self.tick)

        if self.grip is not None and abs(width - self.grip[0]) > 0.006:
            self.grip = None
            self.lifted = False
            self.stable = 0

        if self.grip is None:
            contact = 0.007 <= width < self.opening - 0.007 and distance < 0.045
            if self.task in sim.OSC_TASKS:
                # OSC gripper commands integrate over many ticks. Brief
                # plateaus are common even during random opening and closing.
                contact &= 0.015 < width < 0.05 and max(abs(obs.qvel[-2:])) < 0.012
            self.stable = self.stable + 1 if steady and contact else 0
            if self.stable >= (6 if self.task in sim.OSC_TASKS else 2):
                self.grip = (width, tool)
                self.events.setdefault("pinch", self.tick)
            return

        delta = tool - self.grip[1]
        self.rise = max(self.rise, delta[2])
        if delta[2] < 0.03 or self.checks >= 12:
            return
        if self.lifted and np.linalg.norm(delta[:2]) < 0.055:
            return
        self.checks += 1
        if _held(self.task, obs, pose, width):
            if self.lifted:
                self.events.setdefault("carry", self.tick)
            self.lifted = True
            self.events.setdefault("lift", self.tick)

    def report(self):
        def mm(value):
            return max(-1000, min(1000, round(1000 * value)))

        return {
            "events": self.events.copy(),
            "closest_mm": None if self.distance is None else mm(self.distance),
            "minimum_width_mm": mm(self.minimum_width),
            "lowest_tool_mm": mm(self.minimum_z),
            "rise_mm": mm(self.rise),
        }


def progress(report):
    """Integer in [0, 900] for a valid failure. Native successes rank separately."""
    for name, points in (("carry", 900), ("lift", 700), ("pinch", 400)):
        if name in report["events"]:
            return points
    d = report["closest_mm"]
    return 0 if d is None else max(0, 200 - d)
