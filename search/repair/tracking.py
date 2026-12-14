"""One-way sensor observer. The search never queries simulator properties here."""

import time
from collections import deque

import numpy as np

from evaluator import robot, vision
from evaluator import simulator as sim
from evaluator.vision.geometry import local
from search._check import PHASES as STAGES
from search.monitor import Monitor

from . import clearance, kits, peg, tools


def _stage(scene, held):
    """Displacement of the leading feature relative to the measured entrance."""
    if scene.staging is None:
        return None, False
    point = held[:3, 3].copy()
    if scene.name == "peg":
        point += scene.parts[0].half[0] * held[:3, 0]
        delta = point - scene.staging
        if scene.goals:
            delta = scene.goals[0][:3, :3].T @ delta
            return delta, bool(-0.065 <= delta[0] < 0.16 and np.linalg.norm(delta[1:]) < 0.075)
        return delta, bool(np.linalg.norm(delta) < 0.11)
    if scene.name == "frame":
        point += tools.TIP * held[:3, 0]
    elif scene.name == "wrench":
        point += tools.RING * held[:3, 0]
    delta = point - scene.staging
    return delta, bool(np.linalg.norm(delta) < 0.070)


def _moved(reference, current):
    angle = np.trace(reference[:3, :3].T @ current[:3, :3])
    return np.linalg.norm(reference[:3, 3] - current[:3, 3]) > 0.006 or angle < 1 + 2 * np.cos(
        np.deg2rad(5)
    )


def _mm(position):
    return [int(np.clip(round(1000 * v), -1000, 1000)) for v in position]


def _limit_to_execution(report, phases):
    """Physical arrival can precede the corresponding code."""
    first = report["first"]
    if phases and first and STAGES.index(first) > max(phases):
        # A change in an uncalled function cannot alter any of these actions.
        last = max(phases)
        report.update(
            first=STAGES[last],
            reason="phase_budget_exhausted",
            reached=report["reached"][: last + 1],
        )


class PlacementEntry:
    """Freeze a peg measurement before the first executed placement action."""

    def __init__(self):
        self.frames = deque(maxlen=3)
        self.tick = None
        self.reason = "entry_unobserved"
        self.grasp = None

    def observe(self, obs, phases, track, profile):
        # A phase tag arrives with the action. Its effect is already visible
        # in obs. Only the preceding transport frames may inform this fit.
        if self.tick is not None or not phases:
            return
        phase = STAGES[phases[-1]]
        if phase == "transport":
            self.frames.append(obs)
            return
        if phase == "place":
            self.tick = len(phases) - 1
            self.reason = self._measure(track, profile)
        self.frames.clear()

    def _measure(self, track, profile):
        if len(self.frames) != 3:
            return "short_transport"
        scene = track.scene
        if scene is None or not scene.goals or scene.staging is None:
            return "missing_geometry"
        if not track.lifted or track.accepted < 2 or track.travel < 0.045:
            return "unverified_transport"
        if track.finished or track.lost:
            return "lost_hold"
        grasps = []
        for frame in (self.frames[0], self.frames[-1]):
            if abs(float(sum(frame.qpos[-2:])) - track.width) > 0.007:
                return "width_changed"
            hand = profile.fk(frame.qpos)
            expected = hand @ np.linalg.inv(track.grip)
            held = vision.track_peg(frame, expected, scene.parts[0].half)
            if held is None:
                return "entry_occluded"
            delta, near = _stage(scene, held)
            if not near or delta[0] >= 0:
                return "outside_approach"
            grasps.append(np.linalg.inv(held) @ hand)
        if _moved(*grasps):
            return "entry_slip"
        self.grasp = grasps[-1]
        self.qpos = self.frames[-1].qpos.copy()
        return None

    def result(self, report, track, profile):
        report.update(measurement="placement_entry", entry_tick=self.tick, stable=False)
        report.pop("grasp_mm", None)
        if self.grasp is None:
            report["clearance"] = {"result": self.reason}
            return report, 0
        report.update(stable=True, grasp_mm=_mm(self.grasp[:3, 3]))
        report["clearance"], calls = clearance.assess(
            track.scene, self.grasp, track.width, profile, track.pickup_q, self.qpos, camera=True
        )
        return report, calls


class Track:
    """Track one object, starting with a fit made before closing the fingers."""

    def __init__(self, scene):
        self.scene = scene
        self.approached = self.lifted = self.placed = False
        self.lost = self.slip = self.occluded = False
        self.tip_seen = self.partial_arrival = False
        self.previous = self.maximum = self.steady = 0
        self.grip = None
        self.accepted = 0
        self.reference = self.last = None
        self.last_tick = -1
        self.error = None
        self.finished = False
        self.travel = 0.0
        self.nearest = None

    def observe(self, tick, obs, hand):
        scene = self.scene
        if scene is None or self.finished:
            return
        width = float(sum(obs.qpos[-2:]))
        self.maximum = max(width, self.maximum)
        still = abs(self.previous - width) < 0.0025
        self.previous = width
        tool = hand[:3, 3]
        offset = local(tool, scene.pickup)
        relative = offset.copy()
        if scene.name == "peg":
            offset[0] -= np.clip(offset[0], -scene.parts[0].half[0], scene.parts[0].half[0])
        distance = np.linalg.norm(offset)
        if self.nearest is None or distance < self.nearest[0]:
            alignment = abs(hand[:3, 1] @ scene.pickup[:3, 1])
            self.nearest = (distance, relative, round(np.degrees(np.arccos(min(1.0, alignment)))))
        self.approached |= bool(distance < 0.060)
        if self.grip is None:
            near = distance < 0.046 and 0.007 < width < self.maximum - 0.007
            if scene.name == "peg":
                near &= abs(width - 2 * scene.parts[0].half[1]) < 0.007
            osc = scene.name in ("frame", "wrench")
            if osc:
                near &= 0.015 < width < 0.05 and max(abs(obs.qvel[-2:])) < 0.012
            self.steady = self.steady + 1 if still and near else 0
            if self.steady >= (6 if osc else 2):
                self.grip = np.linalg.inv(scene.pickup) @ hand
                self.width = width
                self.pickup_q = obs.qpos.copy()
            return
        if abs(width - self.width) > 0.007:
            # Opening at the goal ends the hold. A collapse or a release on
            # the way there gives no basis for a counterfactual rigid grasp.
            if self.lifted:
                # The full face can leave the wrist view when the peg tips.
                # Require visible orange material at the lip both immediately
                # before opening and on release. This never grants a vote.
                if width > self.width and not self.placed and self.occluded and self.tip_seen:
                    self.partial_arrival = self.placed = peg.tip_visible(obs, scene)
                self.lost = bool(not self.placed or width < self.width)
                self.finished = True
            else:
                self.grip = None
                self.steady = 0
            return
        expected = hand @ np.linalg.inv(self.grip)
        if not self.lifted and expected[2, 3] < scene.pickup[2, 3] + 0.025:
            return
        # A few measurements per second suffice for checking retention.
        if self.last_tick >= 0 and tick - self.last_tick < 5:
            return
        self.last_tick = tick
        if scene.name == "peg":
            held = vision.track_peg(obs, expected, scene.parts[0].half)
            if held is None and self.reference is not None:
                held = vision.peg.rear(
                    obs, hand @ np.linalg.inv(self.reference), scene.parts[0].half
                )
        elif scene.name == "piece":
            held = vision.track_piece(obs, expected, scene.grid)
        else:
            held = expected if tools.supported(scene, obs, expected) else None
        self.occluded = held is None
        if held is None:
            self.tip_seen = (
                scene.name == "peg"
                and self.accepted >= 2
                and self.travel >= 0.045
                and not self.placed
                and peg.tip_visible(obs, scene)
            )
            return
        grasp = np.linalg.inv(held) @ hand
        if not self.lifted:
            if held[2, 3] < scene.pickup[2, 3] + 0.025:
                return
            self.lifted = True
            self.reference = grasp
            self.width = width
        self.slip |= bool(_moved(self.reference, grasp))
        self.accepted += 1
        self.last = grasp
        self.current_q = obs.qpos.copy()
        self.travel = max(self.travel, float(np.linalg.norm(held[:3, 3] - scene.pickup[:3, 3])))
        delta, near = _stage(scene, held)
        if delta is not None:
            if self.error is None or np.linalg.norm(delta) < np.linalg.norm(self.error):
                self.error = delta
            self.placed |= near and self.accepted >= 2 and self.travel >= 0.045

    def conclusion(self):
        if self.scene is None:
            return None, "unseen_pickup"
        if not self.approached:
            return "perceive", "missed_pickup_region"
        if not self.lifted:
            if self.occluded and self.grip is not None:
                return None, "unverified_lift"
            return "grasp", "no_retained_lift"
        if self.placed:
            return (
                "place",
                "tip_visible_at_release" if self.partial_arrival else "reached_target_region",
            )
        if self.lost:
            if self.occluded:
                return None, "release_after_occlusion"
            return "transport", "lost_hold"
        if self.scene.staging is None or self.occluded or self.accepted < 2:
            return None, "uncertain_transport"
        return "transport", "short_of_target"

    def result(self, profile, phases=(), *, camera=False, entry=None):
        first, reason = self.conclusion()
        reached = ["perceive"]
        for flag, phase in (
            (self.approached, "grasp"),
            (self.lifted, "transport"),
            (self.placed, "place"),
        ):
            if flag:
                reached.append(phase)
        scene = self.scene
        report = {
            "object": scene.name if scene is not None else "unknown",
            "first": first,
            "reason": reason,
            "reached": reached,
        }
        if scene and scene.uncertainty:
            report["uncertainty"] = scene.uncertainty
        if self.last is not None:
            report["grasp_mm"] = _mm(self.last[:3, 3])
            report["travel_mm"] = round(1000 * self.travel)
        elif self.nearest is not None:
            report["nearest_tool_mm"] = _mm(self.nearest[1])
            if scene.name == "peg":
                report["jaw_angle_deg"] = self.nearest[2]
        if self.error is not None and not self.partial_arrival:
            report["target_delta_mm"] = _mm(self.error)
        _limit_to_execution(report, phases)
        if report["first"] != "place":
            return report, 0
        stable = not (self.slip or self.lost or self.occluded)
        if entry is not None:
            report["terminal_hold"] = (
                "stable" if stable else "occluded" if self.occluded else "slip"
            )
            return entry.result(report, self, profile)
        report["stable"] = stable
        if not stable:
            report["clearance"] = {"result": "occluded" if self.occluded else "slip"}
            return report, 0
        evidence, calls = clearance.assess(
            scene, self.last, self.width, profile, self.pickup_q, self.current_q, camera=camera
        )
        report["clearance"] = evidence
        return report, calls


def _fallback(monitor, name="cube"):
    events = monitor["events"]
    count = 1 + int("approach" in events) + int("lift" in events) + int("carry" in events)
    return {
        "object": name,
        "first": STAGES[count - 1] if monitor["closest_mm"] is not None else None,
        "reason": "warmup_progress" if name == "cube" else "assembly_progress",
        "reached": list(STAGES[:count]),
    }


class Diagnosis:
    """Observe public frames in parallel with the original progress monitor."""

    def __init__(self, task, *, camera=False, entry=False):
        if entry and (task != sim.PEG or not camera):
            raise ValueError("Placement entry requires camera-aware peg clearance")
        self.task = task
        self.camera = camera
        self.entry = PlacementEntry() if entry else None
        self.profile = robot.OSC if task in sim.OSC_TASKS else robot.MANISKILL
        self.tick = -1
        self.phases = []
        self.seconds = 0.0
        self.arm = None
        self.confirmations = 0
        self.frame_history = None
        self.cap_monitor = None

    def _assembly(self, obs):
        if self.cap_monitor:
            self.cap_monitor(obs)
            return
        if self.tick % 20:
            return
        # Two separated observations of a released insert near the ring.
        # This is public progress evidence only. The native score is private.
        fit = vision.landmarks(obs, "insert")
        if fit is None or fit["target"] is None or sum(obs.qpos[-2:]) < 0.058:
            self.confirmations = 0
            return
        insert = fit["pose"][:3, 3]
        near = np.linalg.norm(insert[:2] - fit["target"][:2, 3]) < 0.018
        away = np.linalg.norm(insert - self.profile.fk(obs.qpos)[:3, 3]) > 0.12
        self.confirmations = self.confirmations + 1 if near and away else 0
        if self.confirmations >= 2:
            self.frame_history = {
                "object": "insert",
                "reached": list(STAGES),
                "reason": "visible_insert_at_base",
            }
            self.cap_monitor = Monitor(self.task, part="cap")
            self.cap_monitor(obs)

    def _frame(self, obs, hand):
        scene = self.track.scene
        if not scene or self.tick % 6:
            return
        if scene.name == "frame":
            if not self.track.placed or scene.staging is None:
                return
            self.rim = scene.staging
        arm = vision.hook(obs, self.rim)
        if scene.name == "wrench":
            if arm is None or np.linalg.norm(arm - self.arm) > 0.008:
                scene.uncertainty = "hook_unverified" if arm is None else "frame_shifted"
            return
        if arm is None or np.linalg.norm(hand[:3, 3] - arm.mean(0)) < 0.080:
            self.confirmations = 0
            return
        consistent = self.arm is not None and np.linalg.norm(arm - self.arm) < 0.006
        self.confirmations = self.confirmations + 1 if consistent else 1
        self.arm = arm
        if self.confirmations >= 3:
            wrench = tools.wrench(obs, arm)
            if wrench:
                self.frame_history = {
                    "object": "frame",
                    "reached": list(STAGES),
                    "reason": "visible_hook",
                }
                self.track = Track(wrench)

    def __call__(self, obs):
        self.tick += 1
        if self.task in sim.WARMUPS:
            return
        start = time.perf_counter()
        if self.task == sim.ASSEMBLY:
            self._assembly(obs)
            self.seconds += time.perf_counter() - start
            return
        if self.tick == 0:
            fit = {sim.PEG: peg.estimate, sim.PROCEDURAL: kits.estimate, sim.TOOLHANG: tools.frame}
            self.track = Track(fit[self.task](obs))
        if self.task == sim.TOOLHANG and self.tick == 10 and self.track.grip is None:
            # The two pieces settle under gravity at the start of the episode.
            refreshed = tools.frame(obs)
            if refreshed is not None:
                self.track = Track(refreshed)
        hand = self.profile.fk(obs.qpos)
        if self.entry is not None:
            self.entry.observe(obs, self.phases, self.track, self.profile)
        self.track.observe(self.tick, obs, hand)
        if self.task == sim.TOOLHANG:
            self._frame(obs, hand)
        self.seconds += time.perf_counter() - start

    def finish(self, outcome, monitor):
        start = time.perf_counter()
        calls = 0
        if outcome == "success":
            name = {
                sim.PEG: "peg",
                sim.PROCEDURAL: "piece",
                sim.TOOLHANG: "wrench",
                sim.ASSEMBLY: "cap",
            }.get(self.task, "cube")
            report = {"object": name, "first": None, "reason": "success", "reached": list(STAGES)}
        elif outcome in ("policy_timeout", "policy_error", "invalid_action"):
            report = {"object": "unknown", "first": None, "reason": outcome, "reached": []}
        elif self.task in sim.WARMUPS:
            report = _fallback(monitor)
            _limit_to_execution(report, self.phases)
        elif self.task == sim.ASSEMBLY:
            report = (
                _fallback(self.cap_monitor.report(), "cap")
                if self.cap_monitor
                else _fallback(monitor, "insert")
            )
            _limit_to_execution(report, self.phases)
        else:
            report, calls = self.track.result(
                self.profile, self.phases, camera=self.camera, entry=self.entry
            )
        if self.phases:
            report["driver_steps"] = {p: self.phases.count(i) for i, p in enumerate(STAGES)}
        if self.frame_history:
            report["previous"] = self.frame_history
        elif outcome == "success" and self.task in sim.OSC_TASKS:
            # Joint success entails both operations, even when occlusion
            # prevented the observer from recording the transition.
            first = "insert" if self.task == sim.ASSEMBLY else "frame"
            report["previous"] = {"object": first, "reached": list(STAGES), "reason": "success"}
        self.seconds += time.perf_counter() - start
        return report, {"geometry_s": self.seconds, "ik_calls": calls}
