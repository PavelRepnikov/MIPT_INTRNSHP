"""Reobserve nominated historical wins and sample separate fresh challenging starts."""

from evaluator import simulator as sim
from recovery import panels
from search import logs
from search.resets import MatchedStarts
from study.rollouts import LOST

from . import planning
from .scoring import require


def survey(journal, identity, blocked, checkpoint):
    plan = identity["plan"]
    metadata = identity["simulators"][sim.PEG]
    base = journal.path / sim.PEG
    env = None

    def capture(seed):
        nonlocal env
        if env is None:
            base.mkdir(exist_ok=True, parents=True)
            env = MatchedStarts(sim.make_env(sim.PEG, False), base)
            require(sim.metadata(env, False) == metadata, "survey simulator")
        _, info = env.reset(seed=seed, options={"reconfigure": True})
        require(info["reconfigure"], "seeded survey reset")
        return {
            "seed": seed,
            "layout": sim.layout_hash(env),
            "state": sim.state_hash(env),
            **panels.frame(base / "starts" / f"{seed}.bin"),
        }

    measurements = []
    layouts = set()
    candidates = plan["survey"]
    controls = plan["controls"]
    order = [*map(int, controls), *candidates]
    require(len(order) == len(set(order)), "control separation")
    try:
        for i, seed in enumerate(order, 1):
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
            saved = panels.frame(base / "starts" / f"{seed}.bin")
            require(
                row == {"seed": seed, "layout": row["layout"], "state": row["state"], **saved}
                and row["reset"] == logs.digest([metadata, row["layout"], row["state"]]),
                "survey and public frame",
            )
            layout = row["layout"]
            if str(seed) in controls:
                require(controls[str(seed)] == layout, "nominated physical reset")
            else:
                require(layout not in blocked, "previous layout")
            require(layout not in layouts, "distinct survey layouts")
            layouts.add(layout)
            measurements.append(row)
            if not journal.readonly and i % 50 == 0:
                print("Survey resets", i, "of", len(order), flush=True)
    finally:
        if env is not None:
            env.close()
    design = planning.assign(measurements, plan["nominees"], set(candidates))
    return {
        "measurements": measurements,
        **design,
        "reset_attempts": len(order),
        "lost": len(order) - len(measurements),
    }
