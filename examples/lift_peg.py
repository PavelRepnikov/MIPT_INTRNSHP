"""Sensor-only lift check. This intentionally stops before insertion."""
# ruff: noqa: F821 -- np and robot are injected by the worker.

step = 0
target = None


def measure(obs):
    cloud = robot.point_cloud(obs.cameras["base_camera"])
    x, y, z = cloud.T
    # Points just above the table in the loose peg region.
    # Fit the top face, then align the open jaws across its short axis.
    peg = cloud[(abs(x) < 0.22) & (y < 0.09) & (y > -0.44) & (z > 0.012) & (z < 0.053)]
    if len(peg) < 20:
        return None
    h = np.percentile(peg[:, 2], 90)
    top = peg[abs(peg[:, 2] - h) < 0.002, :2]
    if len(top) < 15:
        return None
    xy = top.mean(axis=0)
    axis = np.linalg.eigh((top - xy).T @ (top - xy))[1][:, 1]
    if axis @ robot.fk(obs.qpos)[:2, 0] < 0:
        axis = -axis
    c, s = axis
    rot = np.array([[c, s, 0], [s, -c, 0], [0, 0, -1.0]])
    bounds = top @ rot[:2, :2]
    center = rot[:2, :2] @ (bounds.min(axis=0) + bounds.max(axis=0)) / 2
    return center, h / 2, rot


def act(obs):
    global step, target
    if step == 0:
        target = measure(obs)
    step += 1
    if target is None:
        return robot.gripper(robot.OPEN)
    xy, z, rot = target
    height = 0.13 if step <= 20 or step > 34 else z
    grip = robot.OPEN if step <= 28 else robot.CLOSE
    return robot.move(obs.qpos, [*xy, height], rot, grip=grip)
