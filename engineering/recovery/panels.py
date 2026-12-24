"""Sample the challenge panels using only public initial RGB-D frames."""

import hashlib
import json
import random

from evaluator import protocol as wire
from evaluator import simulator as sim
from evaluator import vision
from search import logs
from search.resets import MatchedStarts
from study.rollouts import LOST

from . import protocol as p
from .protocol import require

FLAGS = ("peg", "face", "target", "square")


def public(obs):
    """The same helpers and the same frame the controller can use, without simulator state."""
    lm = vision.landmarks(obs, "peg")
    face = lm is not None and lm["face"] is not None
    target = lm is not None and lm["target"] is not None
    square = face and vision.peg_opening(obs, lm["face"], lm["half"], square=True) is not None
    return dict(zip(FLAGS, (lm is not None, face, target, square), strict=True))


def frame(path):
    data = path.read_bytes()
    require(
        len(data) == 96 + wire.frame_size(False)
        and hashlib.sha256(data[32:]).digest() == data[:32],
        "public reset bytes",
    )
    raw = data[96:]
    obs = wire.decode(raw, False)
    require(wire.encode(obs, False) == raw, "public frame round trip")
    return {
        "sensor": hashlib.sha256(raw).hexdigest(),
        "reset": data[32:96].decode("ascii"),
        "available": public(obs),
    }


def prior_layouts():
    panels = json.loads((p.PROJECT / "quartet/overlap.json").read_bytes())["panels"]
    return {layout for panel in panels.values() for layout in panel.values() if layout}


def choose(measured, n):
    """Only scene identifiers and four presence flags enter the panel construction."""
    visible, alternate, missing = [], [], []
    for seed, values in measured.items():
        if values["target"]:
            visible.append(seed)
        elif values["square"]:
            alternate.append(seed)
        else:
            missing.append(seed)
    rng = random.Random(p.SEEDS["panels"])
    count = min(4, len(visible) // 4, len(alternate) // 2, len(missing) // 2)
    panels = []
    if count:
        for i in range(count):
            panel = (
                visible[4 * i : 4 * i + 4]
                + alternate[2 * i : 2 * i + 2]
                + missing[2 * i : 2 * i + 2]
            )
            rng.shuffle(panel)
            panels.append(panel)
    elif len(visible) >= 4 and len(missing) + len(alternate) >= 4:
        panel = visible[:4] + [s for s, v in measured.items() if not v["target"]][:4]
        rng.shuffle(panel)
        panels.append(panel)
    require(panels, "challenge panel coverage")
    assignments = []
    while len(assignments) < n:
        for index in rng.sample(range(len(panels)), len(panels)):
            assignments.extend([index] * 3)
    return panels, assignments[:n]


def survey(journal, identity, checkpoint):
    """Every candidate reset costs a position, even those outside the selected panels."""
    plan = identity["plan"]
    metadata = identity["simulators"][sim.PEG]
    base = journal.path / sim.PEG
    history = {} if plan["demo"] else prior_layouts()
    layouts = set()
    env = None

    def capture(seed):
        nonlocal env
        if env is None:
            base.mkdir(exist_ok=True)
            env = MatchedStarts(sim.make_env(sim.PEG, False), base)
            require(sim.metadata(env, False) == metadata, "survey simulator")
        _, info = env.reset(seed=seed, options={"reconfigure": True})
        require(info["reconfigure"], "seeded survey reset")
        return {
            "seed": seed,
            "layout": sim.layout_hash(env),
            "state": sim.state_hash(env),
            **frame(base / "starts" / f"{seed}.bin"),
        }

    samples = []
    try:
        for seed in plan["survey"]:
            row = journal.attempt(
                journal.path / "resets" / f"{seed}.json",
                logs.digest([seed, metadata]),
                lambda seed=seed: capture(seed),
                lost=LOST,
            )
            if checkpoint:
                checkpoint()
            if row == LOST:
                continue
            saved = frame(base / "starts" / f"{seed}.bin")
            require(
                row == {"seed": seed, "layout": row["layout"], "state": row["state"], **saved},
                "survey observation",
            )
            require(
                row["reset"] == logs.digest([metadata, row["layout"], row["state"]]), "survey reset"
            )
            require(row["layout"] not in layouts and row["layout"] not in history, "layout reuse")
            layouts.add(row["layout"])
            samples.append(row)
    finally:
        if env is not None:
            env.close()
    readings = {r["seed"]: r["available"] for r in samples}
    panels, assignments = choose(readings, plan["drafts"])
    return {
        "measurements": samples,
        "panels": panels,
        "assignments": assignments,
        "reset_attempts": len(plan["survey"]),
        "lost": len(plan["survey"]) - len(samples),
    }


def copy_starts(root, journal, design):
    """Give each arm the exact diagnostic frames used to construct the feedback."""
    dest = journal.path / sim.PEG / "starts"
    if not journal.readonly:
        dest.mkdir(exist_ok=True, parents=True)
    for seeds in design["panels"]:
        for seed in seeds:
            file = dest / f"{seed}.bin"
            raw = (root / "survey" / sim.PEG / "starts" / file.name).read_bytes()
            if not file.exists() and not journal.readonly:
                pending = file.with_suffix(".tmp")
                pending.write_bytes(raw)
                pending.replace(file)
            require(file.read_bytes() == raw, "matched diagnostic frames")
