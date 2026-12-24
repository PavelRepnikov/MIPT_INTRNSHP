"""Asset-independent modification of AssemblingKits, with its own task ID.

Only the catalog and mesh builders change. ManiSkill selects the episode,
places the loose piece and computes native success, including yaw symmetry.
"""

import math

import numpy as np
import sapien
from mani_skill.envs.sapien_env import BaseEnv
from mani_skill.envs.tasks.tabletop.assembling_kits import AssemblingKitsEnv
from mani_skill.utils.registration import register_env

# Rows run from +y to -y. Distinct up to in-plane rotation, including mirrors
# when flipping a piece over would be required to match the opposite recess.
SHAPES = (
    "##/##",
    "####",
    "###/.#.",
    "###/#..",
    "###/..#",
    "##./.##",
    ".##/##.",
    "#####",
    ".#./###/.#.",
    "###/.#./.#.",
    "###/#../#..",
    "#.#/###",
    "##/##/#.",
    "##/##/.#",
    "####/#...",
    "####/...#",
    "####/.#..",
    "####/..#.",
    "##./.##/..#",
    ".##/##./.#.",
)
CELL = 0.016
GAP = 0.0015  # Clearance per exposed edge
TILE = 0.13
THICKNESS = 0.02
COLORS = (
    (0.90, 0.17, 0.09, 1.0),
    (0.06, 0.42, 0.92, 1.0),
    (0.10, 0.69, 0.32, 1.0),
    (0.95, 0.68, 0.09, 1.0),
    (0.63, 0.22, 0.91, 1.0),
)
KIT_COUNT = 512


def footprint(piece):
    return np.array([list(row) for row in SHAPES[piece].split("/")]) == "#"


def period(piece):
    mask = footprint(piece)
    return next(k * math.pi / 2 for k in (1, 2, 4) if np.array_equal(mask, np.rot90(mask, k)))


def layout(kit_id):
    """Six distinct sockets, independently oriented, with three already filled."""
    rng = np.random.default_rng(kit_id)
    pieces = rng.choice(len(SHAPES), 6, replace=False)
    turns = rng.integers(4, size=6)
    return {int(piece): (index, int(turns[index])) for index, piece in enumerate(pieces)}


def catalog():
    episodes = []
    for kit_id in range(KIT_COUNT):
        pieces = list(layout(kit_id))
        # Vary target and distractor positions independently of color.
        order = np.random.default_rng(KIT_COUNT + kit_id).permutation(pieces).tolist()
        episodes.append({"kit": kit_id, "obj_to_place": order[0], "obj_in_place": order[1:4]})
    return episodes


def _piece_strips(mask):
    """Inset every exterior edge, including the inside corners of L shapes."""
    rows, cols = mask.shape

    def strips(row, bottom, top):
        edges = np.flatnonzero(np.diff(np.r_[False, row, False]))
        for left, right in edges.reshape(-1, 2):
            yield (left - cols / 2) * CELL + GAP, (right - cols / 2) * CELL - GAP, bottom, top

    for i, row in enumerate(mask):
        y = (rows / 2 - 1 - i) * CELL
        yield from strips(row, y + GAP, y + CELL - GAP)
        # Bridge adjacent rows only across their shared footprint. Extending
        # whole cells to their neighbors would leave zero clearance diagonally.
        if i + 1 < rows:
            yield from strips(row & mask[i + 1], y - GAP, y + GAP)


def _box(builder, material, x0, x1, y0, y1, z):
    pose = sapien.Pose([(x0 + x1) / 2, (y0 + y1) / 2, z])
    half = [(x1 - x0) / 2, (y1 - y0) / 2, THICKNESS / 2]
    builder.add_box_collision(pose, half)
    builder.add_box_visual(pose, half, material=material)


def _socket(builder, material, mask, x, y):
    """Tile the complement of the opening with non-overlapping rectangular strips."""
    rows, cols = mask.shape
    left, right = x - TILE / 2, x + TILE / 2
    low, high = y - rows * CELL / 2, y + rows * CELL / 2
    _box(builder, material, left, right, y - TILE / 2, low, 0)
    _box(builder, material, left, right, high, y + TILE / 2, 0)
    for i, row in enumerate(mask):
        top = high - i * CELL
        start = left
        for j in np.flatnonzero(row):
            end = x + (j - cols / 2) * CELL
            if end - start > 1e-8:
                _box(builder, material, start, end, top - CELL, top, 0)
            start = end + CELL
        _box(builder, material, start, right, top - CELL, top, 0)


@register_env("ProceduralKits-v1", max_episode_steps=200)
class ProceduralKits(AssemblingKitsEnv):
    def __init__(self, **kwargs):
        # The parent constructor requires the official mesh archive. Provide its
        # input fields locally, and keep the inherited scene/reset/scorer methods.
        self._episodes = catalog()
        self.symmetry = [period(i) for i in range(len(SHAPES))]
        self.color = COLORS
        BaseEnv.__init__(self, **kwargs)

    def _get_kit_builder_and_goals(self, kit_id):
        self.kit_id = kit_id
        builder = self.scene.create_actor_builder()
        wood = sapien.render.RenderMaterial(
            base_color=[0.278, 0.209, 0.169, 1.0], roughness=0.5, specular=0.0
        )
        positions, rotations = {}, {}
        for piece, (index, turns) in layout(kit_id).items():
            x, y = (index % 2 - 0.5) * TILE, (index // 2 - 1) * TILE
            positions[piece] = np.array([x, y, 0.0])
            rotations[piece] = turns * math.pi / 2
            _socket(builder, wood, np.rot90(footprint(piece), turns), x, y)
        return builder, positions, rotations

    def _get_object_builder(self, object_id, static=False, color_id=0):
        builder = self.scene.create_actor_builder()
        material = sapien.render.RenderMaterial(
            base_color=self.color[color_id], roughness=0.5, specular=0.0
        )
        for bounds in _piece_strips(footprint(object_id)):
            _box(builder, material, *bounds, THICKNESS / 2)
        return builder
