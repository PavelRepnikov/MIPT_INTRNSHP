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
    "ThreePieceAssembly_D2": (
        "Assemble three red wooden parts with the Panda. All three positions and "
        "yaws vary. The square base is 0.190 m wide and 0.038 m tall, with a square "
        "0.114 m opening. Seat the insert inside that opening and release it. "
        "Its 0.102 m square foot is 0.034 m high and its central vertical fin "
        "is 0.034 m thick and rises another 0.068 m. Next fit the slotted cap "
        "over the fin and release it without dislodging the insert. The cap is "
        "0.120 m square. A 0.040 m wide slot extends 0.080 m up from the bottom. "
        "Above that are a 0.040 m thick roof and a centered 0.040 m cube. "
        "The horizon is 1000 actions shared between both operations."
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


_VISION = {
    "PegInsertionSide-v1": (
        "robot.landmarks(obs, 'peg') fits the two-tone peg and the mouth of the hole. "
        "pose is the peg center, +X toward the orange end, +Z upward. half gives half "
        "length and two half widths. target is the center of the opening on the near "
        "face, +X pointing into the hole, +Z upward. face is the frame at the bottom "
        "center of that face or None. robot.track_peg(obs, expected, half) can refit a "
        "lifted peg in the wrist view given a rough 4x4 peg pose and the same half sizes. "
        "It returns a 4x4 peg pose or None under occlusion."
    ),
    "ProceduralKits-v1": (
        "robot.landmarks(obs, 'piece') fits the loose piece and matches its outline. "
        "pose is the center of its bounding box. target is the matching recess center "
        "at the upper surface of the board. The two poses use corresponding axes. "
        "grid is a boolean occupancy array indexed along object X and Y, centered on "
        "pose. period is yaw symmetry in quarter turns. If target is None the grid, "
        "period and yaw are unknown and pose only estimates position. "
        "robot.track_piece(obs, expected, grid) refits the lifted piece using its rough "
        "4x4 pose and measured grid. It returns a 4x4 pose or None."
    ),
    "ThreePieceAssembly_D2": (
        "robot.landmarks(obs, 'insert') and robot.landmarks(obs, 'cap') fit the "
        "upright parts resting on the table. Measure both before moving either. "
        "pose is the part's bounding box center with +Z up. Local Y runs along "
        "the fin or slot, up to 180 degrees. If axis_known is False the roof is "
        "visible but the slot direction is ambiguous by 90 degrees. target is the "
        "base center, midway up the walls with axes along its edges up to 90 degrees. "
        "It can be obscured after the first placement."
    ),
    "ToolHang": (
        "robot.landmarks(obs, 'frame') fits the frame on the table. pose is the grip "
        "center with +X along the shaft toward the tip, 0.187 m away. target is the rim "
        "of the stand with +Z up. robot.landmarks(obs, 'wrench') fits the handle on the "
        "table. When ring_known is True, the larger ring is 0.0935 m along local +X. "
        "Its target is always None. robot.hook(obs, rim_position) takes the original "
        "stand rim 3-vector and returns a (2,3) array of visible hook root and end "
        "positions or None. Check stability before using it."
    ),
}


def policy_prompt(task: str, *, phase_driver: bool = False, vision: bool = False) -> str:
    """Only a registered task selects content. Never interpolate caller text."""
    if type(task) is not str or task not in _GOALS:
        raise ValueError("Unknown public task")
    interface = _PHASE_CONTRACT if phase_driver else _CONTRACT
    result = _GOALS[task] + "\n" + interface + _SENSORS
    if vision and task in _VISION:
        result += (
            "\nShared RGB-D measurements\n"
            "Call robot.landmarks on the initial view before moving the object. It returns "
            "None if unseen, otherwise a dict with keys 'pose' (4x4), 'half' (3 half "
            "dimensions), and 'target' (4x4 or None). These are estimates in the table "
            "frame. Cache useful measurements in mem. " + _VISION[task]
        )
    return result
