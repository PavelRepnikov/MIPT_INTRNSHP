"""Evaluator adapter for the MimicGen Three Piece Assembly D2 port."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

# Set the headless renderer before importing robosuite.
from .osc import PandaOSC, SingleSample
from .simulator import ASSEMBLY

from .mimicgen import d2  # isort: skip


class _SingleSampleAssembly(SingleSample, d2.AssemblyD2):
    pass


class ThreePieceAssembly(PandaOSC):
    spec = SimpleNamespace(id=ASSEMBLY)
    native_type = _SingleSampleAssembly
    layout_names = d2.NAMES
    task_files = (
        "models/assets/arenas/table_arena.xml",
        "models/assets/textures/red-wood.png",
        "utils/placement_samplers.py",
        "models/objects/generated_objects.py",
    )

    def __init__(self, physics_only):
        super().__init__(physics_only)
        self.options.update(initialization_noise="default", lite_physics=False)

    def metadata(self):
        result = super().metadata()
        result["mimicgen_revision"] = d2.REVISION
        result["asset_sha256"]["mimicgen/d2.py"] = hashlib.sha256(
            Path(d2.__file__).read_bytes()
        ).hexdigest()
        return result

    def _task_flags(self):
        return {"first_piece_assembled": self.native._check_first_piece_is_assembled()}
