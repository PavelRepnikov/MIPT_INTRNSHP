"""Counterfactual grasp test. No environment calls and no alternative rollouts."""

import numpy as np

from evaluator.vision.geometry import pose, turn

from .geometry import box

# Development errors and decision thresholds are documented in REPAIR.md.
MARGIN = 0.003
TRANSLATION = 0.005
ANGLE = np.deg2rad(4)


def camera_housing():
    """ManiSkill Panda wrist camera collision box in TCP coordinates, from panda_v3.urdf."""
    rotation = turn(3.1415, 2) @ turn(-1.5707, 1)
    mount = np.array([0.035, 0.0, 0.036 - 0.1034])
    center = mount + rotation @ np.array([-0.0125, 0.0, 0.0115])
    return box(center, [0.010025, 0.0495, 0.0115], rotation)


def camera_offset():
    """Nominal forward tool extent plus the translation and clearance allowances."""
    housing = camera_housing()
    extent = housing.transform[0, 3] + abs(housing.transform[0, :3]) @ housing.half
    return round(float(extent + TRANSLATION + MARGIN), 3)


def fingers(gap, *, osc=False):
    """Collision boxes in tool coordinates from the Panda URDF or OSC finger pads."""
    result = []
    for sign in (-1, 1):
        if osc:
            result.append(box([0, sign * (gap / 2 + 0.0035), -0.0036], [0.008, 0.004, 0.008]))
            continue
        for y, z, hx, hy, hz, angle in (
            (7.58, 0.25, 8.75, 7.6, 9.25, 0),
            (15.9, -16.65, 8.75, 3.5, 11.75, np.pi / 6),
            (18.5, -34, 11, 7.5, 10, 0),
            (6.8, -42.8, 11, 4.4, 1.9, 0),
        ):
            result.append(
                box(
                    [0, sign * (gap / 2 + y / 1000), z / 1000],
                    np.array([hx, hy, hz]) / 1000,
                    turn(sign * angle, 0),
                )
            )
    return result


def separation(poses, moving, obstacles):
    """Signed separating-axis margin for a union of boxes at each tool pose.

    Positive is a lower bound on distance. Negative means intersection. Test
    both sets of face normals and every nondegenerate edge cross product.
    """
    shape = poses.shape[:-2]
    world = poses.reshape(-1, 1, 1, 4, 4) @ np.stack([b.transform for b in moving])[:, None]
    fixed = np.stack([b.transform for b in obstacles])
    a, b = np.broadcast_arrays(
        world[..., :3, :3].swapaxes(-1, -2), fixed[:, :3, :3].transpose(0, 2, 1)
    )
    crosses = np.cross(a[..., :, None, :], b[..., None, :, :]).reshape(*a.shape[:-2], 9, 3)
    axes = np.concatenate((a, b, crosses), axis=-2)
    lengths = np.linalg.norm(axes, axis=-1)
    valid = lengths > 1.0e-8
    axes /= np.where(valid, lengths, 1.0)[..., None]
    centers = world[..., :3, 3] - fixed[:, :3, 3]
    ap = np.abs(axes @ a.swapaxes(-1, -2))
    bp = np.abs(axes @ b.swapaxes(-1, -2))
    ra = ap @ np.stack([part.half for part in moving])[:, None, :, None]
    rb = bp @ np.stack([part.half for part in obstacles])[:, :, None]
    gap = np.abs(axes @ centers[..., None]) - ra - rb
    pair = np.where(valid, gap[..., 0], -np.inf).max(axis=-1)
    return pair.min(axis=(-1, -2)).reshape(shape)


def perturb(goals):
    # Rows are uncertainty cases, columns are interchangeable object orientations.
    base = np.stack(goals)
    samples = [base]
    for axis in range(3):
        for sign in (-1, 1):
            shifted = base.copy()
            shifted[:, :3, 3] += np.eye(3)[axis] * TRANSLATION * sign
            samples.append(shifted)
            rotated = base.copy()
            rotated[:, :3, :3] = turn(ANGLE * sign, axis) @ base[:, :3, :3]
            samples.append(rotated)
    return np.stack(samples)


def _reachable(profile, pickup_q, placement_q, pickup, targets, clear):
    q = profile.ik(pickup_q, pickup[:3, 3], pickup[:3, :3])
    calls = 1
    if q is None:
        return False, calls
    for row, possible in zip(targets, clear, strict=True):
        for target in row[possible]:
            calls += 1
            if profile.ik(placement_q, target[:3, 3], target[:3, :3]) is not None:
                break
        else:
            return False, calls
    return True, calls


def _pinch(scene, other, width, pads):
    """Check that the measured object spans both jaw centers at this offset.

    Intersect the closure line with the solid parts. A shift to another cell
    of a polyomino need not preserve jaw spacing or even touch both sides.
    """
    lo, hi = np.inf, -np.inf
    for part in scene.parts:
        rotation = part.transform[:3, :3].T
        point = rotation @ (other[:3, 3] - part.transform[:3, 3])
        axis = rotation @ other[:3, 1]
        active = abs(axis) > 1e-8
        if np.any(abs(point[~active]) > part.half[~active]):
            continue
        bounds = (np.array([-part.half, part.half]) - point)[:, active] / axis[active]
        left, right = bounds.min(0).max(), bounds.max(0).min()
        if left <= right:
            lo, hi = min(lo, left), max(hi, right)
    if max(abs(lo + width / 2), abs(hi - width / 2)) > 0.004:
        return False
    # Reject alternatives that already intersect the support at pickup.
    start = scene.pickup @ other
    support_z = 0.020 if scene.name == "piece" else 0.0
    for pad in pads:
        world = start @ pad.transform
        if world[2, 3] - abs(world[2, :3]) @ pad.half < support_z - 0.001:
            return False
    return True


def assess(scene, grasp, width, profile, pickup_q, placement_q, *, camera=False):
    """Test table_from_object @ object_from_tool against the fixed fixture."""
    if scene.uncertainty or not scene.fixture or not scene.goals:
        return {"result": scene.uncertainty or "missing_geometry"}, 0
    goals = perturb(scene.goals)
    pads = fingers(width, osc=scene.name in ("frame", "wrench"))
    if camera and scene.name != "peg":
        raise ValueError("The camera clearance model is registered for peg insertion only")
    moving = [*pads, camera_housing()] if camera else pads
    margins = separation(goals @ grasp, moving, scene.fixture)
    blocked = bool(margins.max() < -MARGIN)
    evidence = {
        "result": "no_clear_alternative" if blocked else "not_blocked",
        "observed_max_mm": round(float(margins.max()) * 1000, 2),
        "alternatives": [],
    }
    calls = 0
    for offset in scene.alternatives:
        other = pose(offset, grasp[:3, :3])
        targets = goals @ other
        gap = separation(targets, moving, scene.fixture)
        worst = float(gap.max(axis=1).min())
        alt = {"offset_mm": [round(v * 1000) for v in offset], "worst_mm": round(1000 * worst, 2)}
        evidence["alternatives"].append(alt)
        alt["pinch"] = _pinch(scene, other, width, pads)
        if not alt["pinch"] or not blocked or worst <= MARGIN or evidence["result"] == "redirect":
            continue
        valid, n = _reachable(
            profile, pickup_q, placement_q, scene.pickup @ other, targets, gap > MARGIN
        )
        calls += n
        alt["reachable"] = valid
        evidence["result"] = "redirect" if valid else "ik_inconclusive"
    return evidence, calls
