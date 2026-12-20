"""Compile a first-match rule into the grasp phase of the timing winner."""

import inspect
from dataclasses import astuple, dataclass

import numpy as np

from evaluator import protocol, robot

from .. import measure
from ..policy import require

BOUNDS = {"rear_mm": (18, 70), "height10": (-45, 40), "rise_mm": (70, 120), "ramp": (1, 10)}


@dataclass(frozen=True)
class Grasp:
    rear_mm: int
    height10: int
    rise_mm: int
    ramp: int

    def __post_init__(self):
        for name, (lo, hi) in BOUNDS.items():
            value = getattr(self, name)
            require(type(value) is int and lo <= value <= hi, name)


ORIGINAL = Grasp(58, 8, 100, 1)


def dimensions(pose, half):
    """Measure volume in cubic centimeters and original planar reach in millimeters."""
    volume = 8_000_000.0 * float(half[0]) * float(half[1]) * float(half[2])
    nominal = pose[:2, 3] - 0.058 * pose[:2, 0]
    reach = np.linalg.norm(nominal - np.array([-0.615, 0.0])) * 1000
    return (int(np.rint(volume)), int(np.rint(reach)))


def pickup_choice(pose, half, tests, fallback):
    values = dimensions(pose, half)
    for feature, cut, settings in tests:
        if values[feature] > cut:
            return settings
    return fallback


def frame(folder, scene):
    measure.reset(folder, scene)
    raw = (folder / "starts" / f"{scene}.bin").read_bytes()
    lm = robot.landmarks(protocol.decode(raw[96:], False), "peg")
    return [0, 0] if lm is None else list(dimensions(lm["pose"], lm["half"]))


def edit(parent, tests, fallback):
    """Unselected steps use the original expressions, including the original grasp."""
    if not tests and fallback is None:
        return parent
    checked = []
    for feature, cut, values in tests:
        require(type(feature) is int and feature in (0, 1) and type(cut) is int, "grasp test")
        checked.append((feature, cut, astuple(Grasp(**values))))
    require(len({t[0] for t in checked}) == len(checked) <= 2, "one test per measurement")
    default = None if fallback is None else astuple(Grasp(**fallback))
    require(default is None or not tests, "conditional default")
    text = parent.decode()

    def insert(marker, after):
        nonlocal text
        require(text.count(marker) == 1, "grasp source")
        text = text.replace(marker, marker + after)

    insert(
        "    grasp_x = -min(0.8 * hl, max(hl * 0.29, 0.058))",
        f"""
    if tick == 0:
        mem['pickup'] = pickup_choice(pose0, half, {tuple(checked)!r}, {default!r})
    pickup = mem.get('pickup')
    if pickup is not None:
        grasp_x = -min(0.8 * hl, pickup[0] / 1000.0)""",
    )
    insert(
        "    grasp_pos[2] = pose0[2, 3] + (0.0008)",
        """
    if pickup is not None:
        grasp_pos[2] = pose0[2, 3] + pickup[1] / 10000.0""",
    )
    insert(
        "    if state == 'lift':",
        """
        if pickup is not None:
            phase = min(1.0, (tick - mem['grasp_t0']) / pickup[3])
            lift_pos[2] = grasp_pos[2] + phase * (pickup[2] / 1000.0)""",
    )
    source = "\n\n".join([text, inspect.getsource(dimensions), inspect.getsource(pickup_choice)])
    raw = source.encode()
    require(len(raw) <= protocol.MAX_SOURCE, "sandbox program size")
    return raw


def compile_policy(parent, roster, rule):
    default = rule["default"]
    require(type(default) is int and default in roster, "fixed pickup")
    tests = []
    for k, cut, slot in rule["tests"]:
        require(type(slot) is int and slot in roster and slot != 0, "pickup branch")
        tests.append((k, cut, roster[slot]))
    return edit(parent, tests, roster[default])
