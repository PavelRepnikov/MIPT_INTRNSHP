"""Choose a frozen controller once using ordinary camera measurements."""

import inspect
from functools import lru_cache

import numpy as np

from evaluator import protocol, robot
from search import program

from .. import policy
from ..policy import Recipe, require

# Values are quantized to tenths of a millimeter or degree.
FEATURES = (
    ("length", "Peg length", "mm"),
    ("width", "Peg width", "mm"),
    ("pickup", "Pickup heading", "degrees"),
    ("fixture", "Fixture heading", "degrees"),
    ("turn", "Required turn", "degrees"),
    ("travel", "Planar travel", "mm"),
    ("height", "Opening height", "mm"),
    ("side", "Opening offset along the face", "mm"),
)


def geometry(obs):
    """The exact same function measures initial frames in fitting and deployment."""
    lm = robot.landmarks(obs, "peg")
    missing = [0] * 8
    if lm is None or lm["face"] is None:
        return missing
    face = lm["face"]
    target = lm["target"]
    if target is None:
        target = robot.peg_opening(obs, face, lm["half"], square=True)
    if target is None:
        return missing
    start = lm["pose"]
    peg = np.degrees(np.arctan2(start[1, 0], start[0, 0]))
    fixture = np.degrees(np.arctan2(face[1, 0], face[0, 0]))
    turn = (fixture - peg + 180) % 360 - 180
    values = [
        2000 * lm["half"][0],
        2000 * lm["half"][1],
        peg,
        fixture,
        turn,
        1000 * np.linalg.norm(target[:2, 3] - start[:2, 3]),
        1000 * target[2, 3],
        1000 * (face[:3, 1] @ (target[:3, 3] - face[:3, 3])),
    ]
    if not np.all(np.isfinite(values)):
        return missing
    return [int(np.rint(v * 10)) for v in values]


def route(tree, x):
    """Internal nodes store a feature index, an inclusive cutoff and two children."""
    while isinstance(tree, list):
        feature, cut, left, right = tree
        tree = left if x[feature] <= cut else right
    return tree


def leaves(tree, size, depth=0):
    if type(tree) is int:
        require(0 <= tree < size, "leaf")
        return {tree}
    require(type(tree) is list and len(tree) == 4 and depth < 2, "depth")
    k, cut, a, b = tree
    require(
        type(k) is int and 0 <= k < len(FEATURES) and type(cut) is int and abs(cut) < 100_000,
        "camera threshold",
    )
    return leaves(a, size, depth + 1) | leaves(b, size, depth + 1)


def frame(folder, scene):
    raw = (folder / "starts" / f"{scene}.bin").read_bytes()
    return geometry(protocol.decode(raw[96:], False))


@lru_cache(maxsize=32)
def _body(index, recipe):
    channels = ("perceive", "grasp", "transport", "place")
    core = program.definitions(policy.core(recipe)).decode()
    for name in channels:
        anchor = f"def {name}("
        require(core.count(anchor) == 1, "single phase")
        core = core.replace(anchor, f"def {name}_{index}(")
    definition = ", ".join(f"{n}_{index}" for n in channels)
    return core, f"    {index}: ({definition}),"


def deploy(tree, recipes):
    """Compile the tree into a single isolated Python program with one recovery rule."""
    entries, functions = [], []
    for i in sorted(leaves(tree, len(recipes))):
        source, entry = _body(i, Recipe(**recipes[i]))
        functions.append(source)
        entries.append(entry)
    before = "_phases = (perceive, grasp, transport, place)"
    start = "    global _phase, _tick, _cycle\n"
    require(program.DRIVER.count(before) == program.DRIVER.count(start) == 1, "phase driver")
    main = program.DRIVER.replace(before, "_phases = None").replace(
        start,
        start + "    global _phases\n"
        "    if _phases is None:\n"
        "        _phases = _library[route(_tree, geometry(obs))]\n",
    )
    text = "\n".join(
        [
            inspect.getsource(geometry),
            inspect.getsource(route),
            *functions,
            f"_tree = {tree!r}",
            "_library = {",
            *entries,
            "}",
            main,
        ]
    )
    return policy.wrap(text.encode())
