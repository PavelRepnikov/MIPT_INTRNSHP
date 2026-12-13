"""Public, deterministic task instructions. No run record or model client here."""

_GOALS = {
    "StackCube-v1": (
        "Stack the red cube on the green cube, release it and let it settle. "
        "The horizon is 50 actions."
    ),
    "StackPyramid-v1": (
        "Place the red cube next to the green cube. Stack the blue cube on both, "
        "release it and let it settle. The horizon is 250 actions."
    ),
}

_CONTRACT = """
Write Python source defining act(obs). Use the provided np (NumPy) and robot
modules. Do not import files, access the network or print output. Globals persist
within one episode. Return exactly seven finite numbers in [-1, 1] per call.
The first three are normalized translation deltas, the next three are normalized
XYZ rotation commands, and the last sets the gripper (+1 opens, -1 closes).
Control runs at 20 Hz. Use meters and radians. The table surface is z=0. All
cubes have sides of 0.04 m. Determine their locations from the sensors.

obs.qpos and obs.qvel are read-only nine-element arrays, seven arm joints then
two fingers. obs.cameras maps 'base_camera' and 'hand_camera' to read-only arrays
on each camera object. rgb is uint8 [256,256,3]. depth_m is optical depth
[256,256], zero if missing. intrinsic_cv is 3x3 and extrinsic_cv is the 3x4
table-to-camera transform in OpenCV coordinates.

Available helpers
  robot.point_cloud(camera, mask=None) returns N x 3 table coordinates.
  robot.box_pose(camera, mask, size, support_z=0.0) estimates an upright box
    center pose from a boolean mask and three side lengths. May return None.
    A square top gives yaw only up to multiples of 90 degrees.
  robot.fk(qpos) returns the tool pose. Poses are 4x4 local-to-table matrices.
  robot.ik(qpos, position, rotation=None) returns seven joint angles or None.
    This is a local reachability check without collision checking.
  robot.move(qpos, position, rotation=None, grip=robot.OPEN) returns one action.
    Position is a table-frame 3-vector. Rotation is a 3x3 matrix. Omit it to
    keep the current orientation. Recompute the action each tick.
  robot.gripper(robot.OPEN) or robot.gripper(robot.CLOSE) holds the arm still.
"""


def policy_prompt(task: str) -> str:
    """Only a registered task selects content. Never interpolate caller text."""
    if type(task) is not str or task not in _GOALS:
        raise ValueError("Unknown public task")
    return _GOALS[task] + "\n" + _CONTRACT
