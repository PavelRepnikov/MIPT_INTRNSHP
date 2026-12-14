"""Measure the two-tone peg and the four walls around its square opening."""

import numpy as np

from .geometry import point_cloud, pose, turn


def colors(camera):
    r, g, b = camera.rgb.astype(np.int16).transpose(2, 0, 1)
    orange = (r > 1.65 * g) & (g > 0.9 * b) & (b > 0.55 * g) & (r > 80)
    white = (camera.rgb.min(2) > 105) & (np.ptp(camera.rgb, axis=2) < 33)
    return orange, white


def pickup(camera):
    orange, white = colors(camera)
    mask = orange | white
    points = point_cloud(camera, mask)
    head = orange[mask & (camera.depth_m > 0)]
    x, y, z = points.T
    valid = (abs(x) < 0.235) & (y < 0.124) & (y > -0.45) & (z > 0.025) & (z < 0.053)
    if valid.sum() < 40:
        return None
    h = np.percentile(z[valid], 85)
    top = valid & (abs(z - h) < 0.0017)
    if min(head[top].sum(), (~head[top]).sum()) < 12:
        return None
    xy = points[top, :2]
    centered = xy - xy.mean(0)
    axis = np.linalg.eigh(centered.T @ centered)[1][:, 1]
    if axis @ centered[head[top]].mean(0) < 0:
        axis = -axis
    # Perspective biases the principal axis. Refine it by minimizing the
    # cross-section of the top face, whose true dimensions are unknown.
    angles = np.arctan2(axis[1], axis[0]) + np.deg2rad(np.arange(-6.0, 6.1, 0.2))
    dirs = np.stack((-np.sin(angles), np.cos(angles)))
    rotation = turn(angles[np.argmin(np.ptp(xy @ dirs, axis=0))])
    aligned = xy @ rotation[:2, :2]
    center = rotation[:2, :2] @ ((aligned.max(0) + aligned.min(0)) / 2)
    length, radius = np.ptp(aligned, axis=0) / 2
    height = np.median(z[top]) / 2
    if not (0.081 < length < 0.128 and 0.014 < height < 0.026 and abs(radius - height) < 0.003):
        return None
    return pose([*center, height], rotation), float(length), float(height)


def _face(camera):
    r, g, b = camera.rgb.astype(np.int16).transpose(2, 0, 1)
    points = point_cloud(
        camera, (r > 95) & (g > 0.74 * r) & (g < 0.91 * r) & (b > 0.55 * g) & (b < 0.76 * g)
    )
    x, y, z = points.T
    points = points[(y > 0.055) & (abs(x) < 0.22) & (z > 0.008) & (z < 0.254)]
    if len(points) < 150:
        return None
    # Find a vertical plane with strong depth support. The narrow side face,
    # visible top and finger occlusions should not pull the fit off the mouth.
    angles = np.deg2rad(np.arange(64, 117))
    samples = points[:: 1 + len(points) // 1500, :2]
    depths = samples @ np.stack((np.cos(angles), np.sin(angles)))
    indices = np.clip((depths / 0.003).astype(int), 0, 219)
    counts = np.bincount(
        (indices + 220 * np.arange(len(angles))).ravel(), minlength=220 * len(angles)
    )
    i, k = divmod(counts.argmax(), 220)
    axis = turn(angles[i])[:, 0]
    offset = (k + 0.5) * 0.003
    for tolerance in (0.005, 0.0015):
        face = points[abs(points @ axis - offset) < tolerance]
        if len(face) < 150 or np.ptp(face[:, 0]) < 0.125:
            return None
        a, b = np.linalg.lstsq(
            np.column_stack((face[:, 0], np.ones(len(face)))), face[:, 1], rcond=None
        )[0]
        axis = np.array([-a, 1.0, 0.0]) / np.hypot(a, 1.0)
        offset = b * axis[1]
    sideways = np.array([-axis[1], axis[0], 0.0])
    edge = face @ sideways
    center = axis * offset + sideways * ((edge.max() + edge.min()) / 2)
    return center, np.column_stack((axis, sideways, [0, 0, 1]))


def _opening_points(camera, center, rotation, length):
    # Intersect valid camera rays with the fitted front plane. A ray that
    # passes through it has positive depth residual along the insertion axis.
    ext = camera.extrinsic_cv
    eye = -ext[:, :3].T @ ext[:, 3]
    cloud = point_cloud(camera)
    coords = (cloud - center) @ rotation
    eye = (eye - center) @ rotation
    mask = (coords[:, 0] > -0.003) & (abs(coords[:, 1]) < 0.25) & (coords[:, 2] < 0.29)
    pts = coords[mask]
    cross = eye[1:] + (pts[:, 1:] - eye[1:]) * (eye[0] / (eye[0] - pts[:, :1]))
    crop = (abs(cross[:, 0]) < length * 0.82) & (abs(cross[:, 1] - length) < length * 0.82)
    hole = cross[crop & (pts[:, 0] > 0.005)]
    return hole, cross[abs(pts[:, 0]) < 0.002]


def _opening(camera, center, rotation, length, radius):
    hole, face = _opening_points(camera, center, rotation, length)
    if len(hole) < 32:
        return None
    mid = (hole.min(0) + hole.max(0)) / 2
    side = radius + 0.003
    if np.max(abs(np.ptp(hole, axis=0) - 2 * side)) > 0.007:
        return None
    surface = face - mid
    for d in (0, 1):
        for sign in (-1, 1):
            support = (abs(surface[:, d] * sign - side) < 0.006) & (abs(surface[:, 1 - d]) < side)
            if support.sum() < 3:
                return None
    return mid


def _square(hole, surface, radius):
    """Bound a square from rays through it and rays ending on its lower lip and sides."""
    side = radius + 0.003
    band = 0.006
    if len(hole) < 32 or side <= band:
        return None
    width, height = np.ptp(hole, axis=0)
    if not (2 * side - 0.007 <= width <= 2 * side and band <= height <= 2 * side):
        return None
    # All through-rays must lie within the estimated square. Stay inside the
    # visible width so rays landing on a side cannot be mistaken for the lip.
    x0, bottom = hole.min(0)
    x1, top = hole.max(0)
    x, z = surface.T
    middle = (x > x0 + band / 2) & (x < x1 - band / 2)
    lip = middle & (z < bottom) & (z >= bottom - band)
    if lip.sum() < 3 or np.ptp(x[lip]) < side:
        return None
    floor = (z[lip].max() + bottom) / 2
    if top > floor + 2 * side or (middle & (z > floor) & (z < floor + 2 * side)).any():
        return None
    # A left face hit gives a lower bound on the center. A right hit gives
    # an upper bound. One upright can be hidden along with the top edge.
    low, high = x1 - side, x0 + side
    upright = (z > floor + band) & (z < floor + 2 * side - band)
    left = x[upright & (x <= x0) & (x > x0 - band)]
    right = x[upright & (x >= x1) & (x < x1 + band)]
    if max(len(left), len(right)) < 3 or (upright & (x > x0) & (x < x1)).any():
        return None
    if len(left):
        low = max(low, left.max() + side)
    if len(right):
        high = min(high, right.min() - side)
    if not 0 <= high - low <= 0.004:
        return None
    return np.array([(low + high) / 2, floor + side])


def opening(obs, face, half, *, square=False):
    """Measure the opening in this view using an earlier estimate of the fixed face."""
    if face is None or half is None:
        return None
    face = np.asarray(face, dtype=float)
    half = np.asarray(half, dtype=float)
    if (
        face.shape != (4, 4)
        or half.shape != (3,)
        or not np.isfinite(face).all()
        or not np.isfinite(half).all()
        or min(half) <= 0
    ):
        raise ValueError("Expected a finite 4x4 face pose and three positive peg half sizes")
    center, rotation = face[:3, 3], face[:3, :3]
    camera = obs.cameras["base_camera"]
    if square:
        offset = _square(*_opening_points(camera, center, rotation, half[0]), half[1])
    else:
        offset = _opening(camera, center, rotation, half[0], half[1])
    if offset is None:
        return None
    return pose(center + rotation[:, 1:] @ offset, rotation)


def measure(obs):
    camera = obs.cameras["base_camera"]
    fit = pickup(camera)
    if fit is None:
        return None
    start, length, radius = fit
    result = {
        "pose": start,
        "half": np.array([length, radius, radius]),
        "face": None,
        "target": None,
    }
    face = _face(camera)
    if face is not None:
        center, rotation = face
        result["face"] = pose(center, rotation)
        result["target"] = opening(obs, result["face"], result["half"])
    return result


def held(obs, expected, half):
    """Refit the top plane and either the tip or the color seam in the wrist view.

    The predicted rigid pose supplies only a crop and a choice of axes. Refuse
    a sliver of the face or an unseen longitudinal reference.
    """
    camera = obs.cameras["hand_camera"]
    orange, white = colors(camera)
    mask = orange | (
        white
        & (camera.rgb.min(2) > 150)
        & (camera.rgb[:, :, 1].astype(int) > camera.rgb[:, :, 0].astype(int) + 5)
    )
    mask &= camera.depth_m > 0
    points = point_cloud(camera, mask)
    rough = (points - expected[:3, 3]) @ expected[:3, :3]
    x, y, z = rough.T
    length, radius, _ = half
    keep = (
        (abs(x) < length + 0.018) & (abs(y) < radius + 0.019) & (z > 0.002) & (z < radius + 0.026)
    )
    if keep.sum() < 100:
        return None
    # Subsample before the line search. Keep the corresponding color labels.
    ids = np.flatnonzero(keep)[:: 1 + int(keep.sum()) // 2600]
    rough = rough[ids]
    head = orange[mask][ids]
    inliers = np.ones(len(rough), bool)
    for tolerance in (0.003, 0.0015, 0.0012):
        top = rough[inliers]
        if len(top) < 90 or np.ptp(top[:, 0]) < 0.032 or np.ptp(top[:, 1]) < radius * 1.65:
            return None
        a, b, c = np.linalg.lstsq(
            np.column_stack((top[:, :2], np.ones(len(top)))), top[:, 2], rcond=None
        )[0]
        normal = np.array([-a, -b, 1.0])
        normal /= np.linalg.norm(normal)
        inliers = abs(rough @ normal - c * normal[2]) < tolerance
    if inliers.sum() < 90 or normal[2] < 0.965:
        return None
    side = np.cross(normal, [1, 0, 0])
    side /= np.linalg.norm(side)
    axes = np.stack((np.cross(side, normal), side, normal), axis=1)
    top = rough[inliers] @ axes
    angles = np.deg2rad(np.arange(-16.0, 16.1, 0.2))
    directions = np.stack((-np.sin(angles), np.cos(angles)))
    spans = np.ptp(top[:, :2] @ directions, axis=0)
    angle = angles[np.argmin(spans)]
    if not abs(spans.min() - 2 * radius) < 0.003:
        return None
    rot = turn(angle)
    x, y, z = (top @ rot).T
    red = head[inliers]
    if red.sum() >= 12 and (~red).sum() >= 12 and abs(x[red].min() - x[~red].max()) < 0.005:
        offset = (x[red].min() + x[~red].max()) / 2
    elif red.sum() >= 30 and abs(x.max() - length) < 0.012:
        offset = x.max() - length
    else:
        return None
    center = np.array([offset, (y.min() + y.max()) / 2, np.median(z) - radius])
    fitted = axes @ rot
    return expected @ pose(fitted @ center, fitted)


def rear(obs, expected, half):
    """As the orange tip enters the block, refit the white rear face instead.

    The wrist estimate provides the roll branch. The base camera must still
    see a complete square at the other end. A missing tip alone cannot
    distinguish insertion from loss of the peg.
    """
    camera = obs.cameras["base_camera"]
    _, white = colors(camera)
    mask = white & (camera.rgb[:, :, 1].astype(int) > camera.rgb[:, :, 0].astype(int) + 3)
    cloud = point_cloud(camera, mask)
    q = (cloud - expected[:3, 3]) @ expected[:3, :3]
    length, radius, _ = half
    near = q[(abs(q[:, 0] + length) < 0.014) & (abs(q[:, 1:]) < radius + 0.016).all(1)]
    if len(near) < 48:
        return None
    depth = np.median(near[:, 0])
    face = near[abs(near[:, 0] - depth) < 0.004]
    for eps in (0.002, 0.0012):
        if len(face) < 45:
            return None
        a, b, d = np.linalg.lstsq(
            np.column_stack((face[:, 1:], np.ones(len(face)))), face[:, 0], rcond=None
        )[0]
        normal = np.array([1.0, -a, -b])
        face = near[abs(near @ normal - d) < eps]
    normal /= np.linalg.norm(normal)
    if len(face) < 45 or normal[0] < 0.985:
        return None
    y = np.cross([0, 0, 1], normal)
    y /= np.linalg.norm(y)
    rot = np.column_stack((normal, y, np.cross(normal, y)))
    measured = face @ rot
    if np.max(abs(np.ptp(measured[:, 1:], axis=0) - 2 * radius)) > 0.005:
        return None
    mid = (measured.min(0) + measured.max(0)) / 2
    mid[0] = measured[:, 0].mean() + length
    return expected @ pose(rot @ mid, rot)
