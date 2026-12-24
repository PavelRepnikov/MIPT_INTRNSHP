"""A public movement estimate from the camera only when every frame has a fit."""

from . import advance_signal as signal


def excursions(public, actions):
    """Use one coordinate source throughout each five-command interval."""
    readings = signal.alerts(public, actions)
    tools = readings["camera"]
    changed = {}
    for start, (_, tool) in readings["without_progress"].items():
        frames = public["frames"][start : start + signal.WINDOW + 1]
        if all(r[2] is not None for r in frames):
            x = [r[2][0] for r in frames]
            source, travel = "tip", max(x) - x[0]
        else:
            source, travel = "tool", tool
        if travel <= 5:
            changed[start] = (source, travel)
    return tools, changed
