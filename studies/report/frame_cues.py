"""Observations only. Identify plausible frame motion without granting a clearance vote."""

import numpy as np

from evaluator import simulator as sim
from evaluator.vision.geometry import local, point_cloud
from search.monitor import Monitor
from search.repair.tracking import Diagnosis

NAMES = ("lift", "carry", "strict", "tentative", "shaft")


def shaft_support(points):
    """The shaft component alone of search.repair.tools.supported, in the frame coordinates."""
    x, y, z = points.T
    region = (x > 0.043) & (x < 0.14) & (np.hypot(y, z) < 0.020)
    return bool(region.sum() >= 12 and ((abs(y) < 0.007) & (abs(z) < 0.007))[region].mean() >= 0.85)


def visible_shaft(obs, expected):
    views = []
    for camera in obs.cameras.values():
        r, g, b = camera.rgb.transpose(2, 0, 1)
        points = point_cloud(camera, (r > 1.15 * g) & (g > 1.3 * b))
        views.append(local(points[points[:, 2] > 0.036], expected))
    return shaft_support(np.vstack(views))


def events(monitor, strict, checks):
    """Only evidence up to the second tick of a qualifying pair may trigger a signal."""
    result = {k: monitor["events"].get(k) for k in ("lift", "carry")}
    result.update(strict=strict, tentative=None, shaft=None)
    previous = None
    for tick, serial, visible in checks:
        if previous is not None and tick == previous[0] + 5 and serial == previous[1]:
            if result["tentative"] is None:
                result["tentative"] = tick
            if (previous[2] or visible) and result["shaft"] is None:
                result["shaft"] = tick
        previous = tick, serial, visible
    return result


class Signals:
    """Track the original public observer, independent of all evaluator measurements."""

    def __init__(self):
        self.monitor = Monitor(sim.TOOLHANG)
        self.observer = Diagnosis(sim.TOOLHANG)
        self.current = self.strict = None
        self.serial = 0
        self.checks = []

    def __call__(self, obs):
        self.monitor(obs)
        self.observer(obs)
        tick, track = self.observer.tick, self.observer.track
        if track.scene is None or track.scene.name != "frame":
            return
        if track.lifted and self.strict is None:
            self.strict = tick
        if track.grip is not self.current:
            self.current = track.grip
            self.serial += 1
        if track.last_tick == tick:
            expected = self.observer.profile.fk(obs.qpos) @ np.linalg.inv(track.grip)
            if expected[2, 3] >= track.scene.pickup[2, 3] + 0.025:
                self.checks.append([tick, self.serial, visible_shaft(obs, expected)])

    def report(self, outcome, driver=None):
        monitor = self.monitor.report()
        diagnosis = None
        if driver is not None:
            self.observer.phases = driver
            diagnosis, _ = self.observer.finish(outcome, monitor)
        return {
            "monitor": monitor,
            "diagnosis": diagnosis,
            "strict": self.strict,
            "checks": self.checks,
        }
