"""Public observations and CAD relations. Coordinates are in meters.

The geometry adapter describes what joins what. It contains no trajectories,
controller gains, layout IDs, evaluator observations or search decisions.
"""

import numpy as np


def turn(theta, axis=2):
    a, b = (axis + 1) % 3, (axis + 2) % 3
    c, s = np.cos(theta), np.sin(theta)
    out = np.eye(3)
    out[a, a] = out[b, b] = c
    out[a, b], out[b, a] = -s, s
    return out


def pose(p, r=None):
    out = np.eye(4)
    if r is not None:
        out[:3, :3] = r
    out[:3, 3] = p
    return out


def shift(frame, delta):
    out = frame.copy()
    out[:3, 3] += delta
    return out


def inverse(frame):
    r = frame[:3, :3].T
    return pose(-r @ frame[:3, 3], r)


def symmetry(anchor, period):
    return [anchor @ pose([0, 0, 0], turn(i * np.pi / 2)) for i in range(0, 4, period)]


def kit_pads(grid):
    """Enumerate pairs of accessible parallel faces on the measured grid."""
    patches = []
    center = (np.array(grid.shape) - 1) / 2
    mass = np.argwhere(grid).mean(axis=0)
    for axis, mask in enumerate((grid, grid.T)):
        for i, line in enumerate(mask):
            filled = np.flatnonzero(line)
            if not filled.size:
                continue
            ends = filled[[0, -1]]
            mid = np.array([i, ends.mean()])[:: 1 - 2 * axis]
            span = (1 + ends[1] - ends[0]) * 0.016 - 0.003
            support = sum(
                np.array_equal(np.flatnonzero(adjacent)[[0, -1]], ends)
                for k, adjacent in enumerate(mask)
                if abs(k - i) == 1 and adjacent.any()
            )
            # Width, contact length and distance to the material centroid.
            rank = (
                abs(i - mass[axis]) + 0.32 * np.linalg.norm(mid - mass) - 0.24 * support + 7 * span
            )
            loc = np.r_[(mid - center) * 0.016, 0.0]
            patches.append((float(rank), (loc, axis, float(span), 0.006)))
    return [p for _, p in sorted(patches, key=lambda x: x[0])]


def see(robot, obs, parts, old=None):
    """An unobserved landmark can only fall back to a real earlier reading."""
    scene = {} if old is None else old.copy()
    for part in parts:
        fit = robot.landmarks(obs, part)
        if fit is None:
            continue
        if part == "piece" and fit["target"] is None:
            continue
        if fit["target"] is not None:
            scene["base"] = fit["target"]
        scene[part] = fit
    return scene


def interface(part, scene):
    """Describe pickup surfaces, goal poses, outward normal and mating travel."""
    if part not in scene or "base" not in scene:
        return None
    fit = scene[part]
    base = scene["base"]
    z = np.array([0.0, 0.0, 1.0])
    if part == "piece":
        pads = kit_pads(fit["grid"])
        target = symmetry(shift(base, 0.010 * z), fit["period"])
        normal, depth = z, 0.015
    elif part == "insert":
        pads = [(np.array([0.0, 0.0, 0.017]), 1, 0.034, 0.038)]
        target = symmetry(shift(base, 0.032 * z), 1)
        normal, depth = z, 0.038
    elif part == "cap":
        if "mounted" not in scene:
            return None
        pads = [(np.array([0.0, 0.0, 0.060]), k, 0.040, 0.011) for k in (0, 1)]
        target = symmetry(shift(scene["mounted"], 0.063 * z), 2)
        normal, depth = z, 0.068
    elif part == "frame":
        pads = [(np.zeros(3), 0, 0.0254, 0.021)]
        normal, depth = z, 0.148
        # The shaft tip lies 186.95 mm down the local X axis from the grip.
        target = [
            pose(base[:3, 3] + (0.18695 - depth) * z, turn(k * np.pi / 2) @ turn(np.pi / 2, 1))
            for k in range(4)
        ]
    elif part == "wrench":
        if "arm" not in scene:
            return None
        pads = [(np.zeros(3), 0, 0.030, 0.028)]
        root, end = scene["arm"]
        normal = end - root
        normal = normal / np.linalg.norm(normal)
        r = np.column_stack((z, np.cross(normal, z), normal))
        depth = 0.040
        # The eye must go over the raised hook end before the wrench can hang.
        center = end - depth * normal - 0.09353 * z
        target = [pose(center, r @ turn(i * np.pi, 0)) for i in range(2)]
    else:
        raise ValueError("Missing part description")
    return {"object": fit["pose"], "pads": pads, "goals": target, "normal": normal, "depth": depth}


def assembled(robot, obs, part, scene, plan, measure):
    """Pass the expected mating frame on, optionally remeasuring the first part."""
    if part == "insert":
        goal = plan["goal"]
        observed = robot.landmarks(obs, "insert") if measure else None
        if observed is not None and np.linalg.norm(observed["pose"][:3, 3] - goal[:3, 3]) < 0.025:
            goal = observed["pose"]
        scene["mounted"] = goal
    if part == "frame":
        arm = robot.hook(obs, scene["base"][:3, 3]) if measure else None
        if arm is None:
            goal = plan["goal"]
            root = goal[:3, 3] - 0.03375 * goal[:3, 0]
            arm = np.stack((root, root - 0.091 * goal[:3, 1]))
        scene["arm"] = arm
