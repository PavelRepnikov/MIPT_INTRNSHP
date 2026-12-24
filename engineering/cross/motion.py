"""One relative motion program. The sandbox gets this code, geometry and numbers."""

import numpy as np

from .geometry import assembled, interface, inverse, pose, see, shift, turn

UP = np.array([0.0, 0.0, 1.0])
DOWN = np.diag([1.0, -1.0, -1.0])
STEPS = (
    "observe",
    "approach",
    "reach",
    "close",
    "lift",
    "carry",
    "align",
    "insert",
    "rest",
    "open",
    "retreat",
    "park",
)
# Command counts differ by actuator. Every task using an actuator shares its limits.
DURATIONS = {
    "panda": (7, 21, 15, 10, 14, 39, 14, 17, 7, 12, 16, 28),
    "osc": (7, 49, 33, 18, 51, 58, 27, 42, 12, 19, 32, 60),
}


def angle(r):
    return float(np.arccos(np.clip((np.trace(r) - 1) * 0.5, -1.0, 1.0)))


def rotpath(r0, r1, portion):
    if portion >= 1:
        return r1
    delta = r1 @ r0.T
    phi = angle(delta)
    if phi < 1e-7:
        return r1
    if np.pi - phi < 1e-5:
        axis = np.linalg.eigh(delta + delta.T)[1][:, -1]
    else:
        k = delta - delta.T
        axis = k[[2, 0, 1], [1, 2, 0]] / (2 * np.sin(phi))
    x, y, z = axis
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    t = phi * portion
    return (np.eye(3) + np.sin(t) * skew + (1.0 - np.cos(t)) * (skew @ skew)) @ r0


def choose(robot, obs, mode, description, gene, calibration):
    """Match the pad frame, then compare the permitted symmetries at both ends."""
    if description is None or not description["pads"]:
        return None
    d = description
    item = d["object"]
    center, order, width, span = d["pads"][gene["contact"] % len(d["pads"])]
    along = turn(order * np.pi / 2)[:, 0]
    offset = center + along * span * gene["along"] / 100
    offset[2] += 0.001 * gene["height"]
    if mode == "osc":
        offset[2] -= 0.0036
    # In the robosuite EEF frame the pad separation is along X.
    axis = 1 if mode == "osc" and calibration else 0
    neutral = turn(np.pi / 2) @ DOWN
    hand = robot.fk(obs.qpos)
    choices = []
    for side in range(2):
        rot = turn((order + 2 * side) * np.pi / 2) @ DOWN @ turn(axis * np.pi / 2)
        grip = pose(offset, rot)
        start = item @ grip
        for index, goal in enumerate(d["goals"]):
            end = goal @ grip
            sweep = angle(end[:3, :3] @ start[:3, :3].T)
            first = angle(start[:3, :3] @ hand[:3, :3].T)
            last = angle(end[:3, :3] @ neutral.T)
            # Favor little rotation in hand and avoid large wrist turns at either end.
            cost = sweep + 0.77 * first + 0.52 * last
            if gene["turn"] == 1:
                cost = 2 * first + sweep + 0.25 * last
            if gene["turn"] == 2:
                cost = 0.2 * first + sweep + 2 * last
            choices.append((round(cost, 7), index, side, grip))
    choices.sort(key=lambda c: c[:3])
    _, index, side, grip = choices[gene["alternate"] % len(choices)]
    return dict(
        d,
        index=index,
        side=side,
        target=grip.copy(),
        grip=grip,
        pick=item @ grip,
        goal=d["goals"][index],
        width=width,
    )


def axes(normal):
    # Coordinates of the insertion cross section are meaningful on a horizontal
    # hook and a vertical opening alike.
    side = np.array([1.0, 0.0, 0.0]) if abs(normal[2]) > 0.9 else np.cross(UP, normal)
    across = np.cross(normal, side)
    return np.column_stack((side, across, normal))


def target(plan, gene):
    goal = plan["goal"].copy()
    normal = plan["normal"]
    frame = axes(normal)
    side, across = frame[:, 0], frame[:, 1]
    if gene["yaw"]:
        delta = turn(np.deg2rad(gene["yaw"] / 10))
        goal[:3, :3] = frame @ delta @ frame.T @ goal[:3, :3]
    err = 0.001 * (side * gene["x"] + across * gene["y"] + normal * gene["release"])
    return shift(goal, err) @ plan["target"]


def ready(plan, gene):
    high = target(plan, gene)
    delta = (plan["depth"] + 0.001 * gene["clear"]) * plan["normal"]
    return shift(high, delta + 0.001 * gene["lead"] * axes(plan["normal"])[:, 1])


def height(mode, plan, gene):
    # Move a held part clear of the tallest mating surface before turning it.
    return (
        max(
            0.12 if mode == "panda" else 0.226,
            plan["pick"][2, 3] + 0.070,
            ready(plan, gene)[2, 3] + 0.010,
        )
        + 0.001 * gene["rise"]
    )


def change(robot, obs, mode, part, state, gene, stage, hand):
    plan = state["plan"]
    pick = plan["pick"]
    start = hand.copy()
    if stage == "approach":
        clearance = 0.105 if mode == "panda" else 0.210
        end = shift(pick, UP * max(0.065, clearance - pick[2, 3]))
    elif stage in ("reach", "close"):
        end = pick
    elif stage == "lift":
        if gene["refit"]:
            actual = inverse(plan["object"]) @ hand
            plan["target"] = actual
        end = shift(hand, UP * (height(mode, plan, gene) - hand[2, 3]))
    elif stage == "carry":
        end = ready(plan, gene)
        if abs(plan["normal"][2]) < 0.9:
            end = shift(end, UP * (height(mode, plan, gene) - end[2, 3]))
    elif stage == "align":
        if gene["refit"] == 2:
            held = hand @ inverse(plan["target"])
            grid = state["view"][part].get("grid")
            if grid is not None:
                actual = robot.track_piece(obs, held, grid)
                if actual is not None:
                    plan["target"] = inverse(actual) @ hand
        end = ready(plan, gene)
    elif stage in ("insert", "rest", "open"):
        end = target(plan, gene)
    elif stage == "retreat":
        end = shift(hand, -0.001 * gene["back"] * hand[:3, 2])
    elif stage == "park" and gene["bridge"]:
        waypoint = (hand, state["home"], pick)[gene["bridge"] - 1]
        end = shift(
            waypoint, UP * (max(0.15 if mode == "panda" else 0.31, hand[2, 3]) - waypoint[2, 3])
        )
        end[:3, :3] = state["home"][:3, :3] if gene["bridge"] != 3 else pick[:3, :3]
    else:
        end = state["end"]
    state["start"], state["end"] = start, end


def waypoint(state, stage, gene, t, count):
    a, b = state["start"], state["end"]
    speed = gene["stroke"] if stage == "insert" else gene["tempo"]
    if stage in ("close", "rest", "open", "align") or (stage == "park" and not gene["bridge"]):
        speed = 0
    f = min(1.0, (t + 1) / max(1, count * speed / 100))
    if gene["ease"]:
        f = f * f * (3 - 2 * f)
    p = a[:3, 3] + f * (b[:3, 3] - a[:3, 3])
    orient = f
    if stage in ("carry", "park"):
        if gene["path"] == 1:
            orient = min(1.0, f * 2)
        if gene["path"] == 2:
            orient = max(0.0, 2 * f - 1)
        if gene["path"] == 3:
            p[2] += 0.070 * np.sin(np.pi * f)
    r = rotpath(a[:3, :3], b[:3, :3], orient)
    if stage == "insert" and gene["lead"]:
        # Stay offset through the entrance, then arrive at the release pose.
        blend = f - max(0.0, 2 * f - 1)
        p += 0.001 * gene["lead"] * blend * axes(state["plan"]["normal"])[:, 1]
    if stage == "insert" and gene["sweep"] and f < 1.0:
        n = state["plan"]["normal"]
        axis = np.array([1.0, 0.0, 0.0]) if abs(n[2]) > 0.9 else np.cross(UP, n)
        alpha = f * 2 * np.pi
        p += (
            0.001
            * gene["sweep"]
            * np.sin(np.pi * f)
            * (np.cos(alpha) * axis + np.sin(alpha) * np.cross(n, axis))
        )
    return p, r


def motion(robot, obs, state, parts, mode, genes, calibration=True):
    tick = state.get("time", 0)
    state["time"] = tick + 1
    lengths = DURATIONS[mode]
    idx, t = divmod(tick, sum(lengths))
    if idx >= len(parts):
        return robot.gripper(robot.OPEN)
    part = parts[idx]
    gene = genes[idx]
    for step, count in enumerate(lengths):
        stage = STEPS[step]
        if t < count:
            break
        t -= count
    state.update(index=idx, stage=stage, within=t)
    if stage == "observe":
        if tick == 0:
            state["home"] = robot.fk(obs.qpos)
            state["view"] = see(robot, obs, parts)
        if t == count - 1:
            if idx == 0 and gene["look"]:
                state["view"] = see(robot, obs, parts, state["view"])
            if idx and state.get("plan") is not None:
                assembled(
                    robot, obs, parts[idx - 1], state["view"], state["plan"], gene["look"] == 2
                )
            scene = interface(part, state["view"])
            state["plan"] = choose(robot, obs, mode, scene, gene, calibration)
        return robot.gripper(robot.OPEN)
    if state["plan"] is None:
        return robot.gripper(robot.OPEN)
    if t == 0:
        change(robot, obs, mode, part, state, gene, stage, robot.fk(obs.qpos))
    p, r = waypoint(state, stage, gene, t, count)
    closed = stage in ("close", "lift", "carry", "align", "insert", "rest")
    return robot.move(obs.qpos, p, r, grip=robot.CLOSE if closed else robot.OPEN)
