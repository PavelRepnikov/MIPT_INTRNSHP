"""Public, deterministic task instructions. No run record or model client here."""

_GOALS = {
    "StackCube-v1": (
        "Stack the red cube on the green cube, release it and let it settle. "
        "Each cube has 0.04 m sides. The horizon is 50 actions."
    ),
    "StackPyramid-v1": (
        "Place the red cube next to the green cube. Stack the blue cube on both, "
        "release it and let it settle. Each cube has 0.04 m sides. The horizon is 250 actions."
    ),
    "PegInsertionSide-v1": (
        "Pick up the orange and white square-section peg. Insert its orange end "
        "horizontally into the offset square opening in the tan block. Advance "
        "the tip roughly halfway through the block. The peg lies on the table "
        "on the negative-y side. The block is on the positive-y side. The peg "
        "is 0.17 to 0.25 m long and 0.03 to 0.05 m thick. The block side equals "
        "the peg length and the opening has 0.003 m clearance per side. "
        "The horizon is 100 actions."
    ),
    "AssemblingKits-v1": (
        "Fit the loose colored piece on the board into the matching empty recess. "
        "Other pieces are already seated. Match the shape and its yaw up to symmetry. "
        "The horizon is 200 actions."
    ),
    "ProceduralKits-v1": (
        "Fit the one loose colored piece on the brown board into its matching recess. "
        "The 0.02 m thick board has six sockets in two columns and three rows, "
        "three occupied and three empty. Pieces are 0.02 m high, formed from four "
        "or five joined 0.016 m squares with 0.0015 m clearance per exterior edge. "
        "The loose piece starts on top of the board. Identify the correct recess, "
        "align the yaw up to symmetry, release and let the piece seat fully. "
        "The horizon is 200 actions."
    ),
    "ToolHang": (
        "First pick up the brown hook frame by its black grip, reorient the long "
        "shaft upright and seat its lower end in the vertical hollow stand. Next "
        "grasp the wrench by its black handle, thread its larger silver ring onto "
        "the horizontal hook, and release it. Leave the frame assembled and the "
        "wrench hanging. The shaft is 0.18 m long, the hook is 0.095 m long and "
        "the ring has 0.021 m inside diameter. The horizon is 1000 actions."
    ),
}

_CONTRACT = """
Write Python source defining act(obs). Use only the provided np (NumPy), robot
object and Python builtins. Do not import or print anything. Globals persist
within one episode. Return exactly seven finite numbers in [-1, 1] per call.
"""

_PHASE_CONTRACT = """
Use the provided np (NumPy), robot and Python builtins. Do not import or print.
Use mem for persistent data. Each action must contain seven finite numbers in [-1, 1].
"""

_SENSORS = """The first three are normalized translation deltas, the next three are normalized
rotation commands, and the last sets the gripper (+1 opens, -1 closes).
Control runs at 20 Hz. Use meters and radians. The table surface is z=0.
Determine object locations from the sensors. The tool's local +Z points from
the wrist toward the fingertips. The fingers close along local Y.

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
    Pass grip as a keyword argument. The helper handles controller scaling.
  robot.gripper(robot.OPEN) or robot.gripper(robot.CLOSE) holds the arm still.
"""


def policy_prompt(task: str, *, phase_driver: bool = False) -> str:
    """Only a registered task selects content. Never interpolate caller text."""
    if type(task) is not str or task not in _GOALS:
        raise ValueError("Unknown public task")
    interface = _PHASE_CONTRACT if phase_driver else _CONTRACT
    return _GOALS[task] + "\n" + interface + _SENSORS
