"""Emit an ordinary sensor-only candidate with one fixed recovery, for a forward run.

The compiler only assembles text. Run the resulting file through the evaluator sandbox.
The sandbox receives the original program, the camera algorithm and ten numbers.
"""

import argparse
import inspect
from dataclasses import asdict
from pathlib import Path
from textwrap import indent

from evaluator import protocol
from evaluator.vision import geometry
from evaluator.vision import peg as image_peg
from search import logs
from search.repair import peg, tracking
from wrist import advance_signal as signal
from wrist import tip_motion

from . import design as d
from . import motion

# The evaluator has already loaded Python math, NumPy and the Panda calibration.
# Keep the observer in its own closure to isolate its names from the original program.
PRELUDE = """def _with_recovery(original, settings):
    import math
    from types import SimpleNamespace as Fields

    point_cloud = robot.point_cloud

    def estimate(obs):
        # The peg monitor only reads the pickup, the dimensions and the first opening.
        fit = robot.landmarks(obs, "peg")
        if fit is None or fit["target"] is None:
            return None
        return Fields(name="peg", pickup=fit["pose"], parts=(Fields(half=fit["half"]),),
                      goals=(fit["target"],), staging=fit["target"][:3, 3])
"""

DRIVER = """
    peg = Fields(colors=colors, rear=rear, estimate=estimate, tip_visible=tip_visible)
    vision = Fields(peg=peg, track_peg=robot.track_peg)
    signal = Fields(alerts=alerts, WINDOW=WINDOW)
    observer = Observer()
    chosen = Fields(**settings)
    actions = []
    continuation = None
    disabled = False

    def decide(obs):
        nonlocal continuation, disabled
        if continuation is not None:
            return continuation(obs)
        if disabled or len(actions) > LAST_TRIGGER:
            return original(obs)

        # The frame after action t is available just before choosing t+1.
        observer.observe(obs)
        if len(actions) >= WINDOW:
            public = observer.readings()
            public["frames"] = public["frames"][-(WINDOW + 1):]
            target = excursions(public, actions[-WINDOW:])[1].get(0)
            if target is not None:
                if target[0] == "tip":
                    continuation = Continuation(chosen, observer, obs)
                    return continuation(obs)
                disabled = True  # First warning used the fallback, so never intervene.
        action = original(obs)
        actions.append(np.asarray(action, dtype=np.float32).tolist())
        return action

    return decide
"""


def compile_candidate(parent, move):
    """Reuse the actual motion and vision routines. Never import or execute a candidate."""
    functions = (
        geometry.pose,
        geometry.local,
        image_peg.colors,
        image_peg.rear,
        peg.tip_visible,
        tracking._stage,
        tracking._moved,
        signal.vector,
        signal.location,
        signal.tips,
        signal.Observer,
        signal.near,
        signal.forward,
        signal.alerts,
        tip_motion.excursions,
        motion.rotation,
        motion.target,
        motion.Continuation,
    )
    source = PRELUDE
    for name in ("WINDOW", "RULES"):
        source += f"    {name} = {getattr(signal, name)!r}\n"
    source += f"    LAST_TRIGGER = {motion.LAST_TRIGGER}\n"
    # Only the peg branch of Track is reachable. No diagnostic report or scoring code.
    source += "\n    class Track:\n"
    for method in (tracking.Track.__init__, tracking.Track.observe):
        source += indent(inspect.getsource(method), "    ") + "\n"
    for function in functions:
        source += indent(inspect.getsource(function), "    ") + "\n"
    source += DRIVER
    source += f"\nact = _with_recovery(act, {asdict(move)!r})\n"
    program = d.source(parent) + b"\n\n" + source.encode()
    d.require(len(program) <= protocol.MAX_SOURCE, "single controller worker input")
    return program


def deployment():
    lock = d.verify(history=False)
    selection = logs.read(d.RECEIPTS["search"])
    screen = logs.read(d.RECEIPTS["screen"])
    d.require(
        selection["previous"] == logs.digest(screen) and screen["previous"] == logs.digest(lock),
        "choice binding",
    )
    chosen = selection["data"]["selected"]
    pids = screen["data"]["parents"] + screen["data"]["unseen"]
    move = motion.menu()[chosen]
    d.require(2 <= chosen < 32 and asdict(move) == lock["plan"]["menu"][chosen], "chosen draw")
    return chosen, {p: compile_candidate(lock["plan"]["parents"][p - 1], move) for p in pids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    chosen, candidates = deployment()
    if args.parent not in candidates:
        parser.error("Choose a controller included in the transfer comparison")
    with args.out.open("xb") as file:
        file.write(candidates[args.parent])
    print(f"Saved controller {args.parent} with move {chosen} to {args.out}")


if __name__ == "__main__":
    main()
