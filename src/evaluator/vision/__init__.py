"""RGB-D measurements for the worker and the independent phase observer.

This package imports only NumPy and its own sensor math. It never imports
search, task code, private scoring or a simulator.
"""

from . import assembly, kits, peg, tools
from .geometry import point_cloud as point_cloud

hook = tools.hook
peg_opening = peg.opening
track_peg = peg.held
track_piece = kits.track


def landmarks(obs, name):
    """Estimate visible geometry. No action, candidate grasp or motion plan."""
    if name == "peg":
        return peg.measure(obs)
    if name == "piece":
        return kits.measure(obs)
    if name in ("frame", "wrench"):
        return tools.measure(obs, name)
    if name in ("insert", "cap"):
        return assembly.measure(obs, name)
    raise ValueError("Expected peg, piece, frame, wrench, insert or cap")
