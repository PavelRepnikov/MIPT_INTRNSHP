"""Adapter for the native robosuite ToolHang task."""

from types import SimpleNamespace

from .osc import PandaOSC, SingleSample
from .simulator import TOOLHANG

from robosuite.environments.manipulation.tool_hang import ToolHang as NativeToolHang  # isort: skip


class _SingleSampleToolHang(SingleSample, NativeToolHang):
    pass


class ToolHang(PandaOSC):
    spec = SimpleNamespace(id=TOOLHANG)
    native_type = _SingleSampleToolHang
    layout_names = ("stand", "frame", "tool")
    task_files = ("environments/manipulation/tool_hang.py",)

    def _task_flags(self):
        env = self.native
        return {"assembled": env._check_frame_assembled(), "hanging": env._check_tool_on_frame()}
