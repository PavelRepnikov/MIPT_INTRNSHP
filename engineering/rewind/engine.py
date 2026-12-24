"""Run the original in isolation. Feed only executed actions to the replay prefix."""

from dataclasses import asdict

import numpy as np

from evaluator import rollout, sandbox
from evaluator import simulator as sim
from search.resets import MatchedStarts
from wrist import advance_signal

from . import motion
from .design import require


class Instrument(MatchedStarts):
    """Evaluator-side positions. These are never inputs to the movement search."""

    def reset(self, **kw):
        raw, info = super().reset(**kw)
        self.trace = []
        self.radius = float(self.unwrapped.box_hole_radii.item())
        return raw, info

    def step(self, action):
        result = self.env.step(action)
        self.trace.append(sim.array(result[-1]["peg_head_pos_at_hole"])[0].tolist())
        return result

    def packet(self, episode):
        return {
            "episode": asdict(episode),
            "capture": self.capture,
            "radius": self.radius,
            "tip": self.trace,
        }


def trigger(public, episode):
    end = motion.warning(public, episode["actions"])
    # Native termination on the warning command leaves nothing to change.
    if end == len(episode["actions"]) and (episode["terminated"] or episode["truncated"]):
        return None
    return end


def baseline(env, source, seed):
    observer = advance_signal.Observer()
    episode = sandbox.run_candidate(env, source, seed=seed, on_frame=observer.observe)
    raw = env.packet(episode)
    public = observer.readings()
    end = trigger(public, raw["episode"])
    return {
        **raw,
        "simulator": sim.metadata(env, False),
        "policy": sandbox.identifier(source),
        "public": public,
        "end": end,
    }


class Prefix:
    """The replacement sees no suffix, terminal label, private truth or seed."""

    def __init__(self, actions, move):
        self.actions = actions
        self.observer = advance_signal.Observer()
        self.move = move
        self.sent = 0
        self.continuation = None

    def __call__(self, obs):
        if self.continuation is None:
            self.observer.observe(obs)
            if self.sent < len(self.actions):
                action = self.actions[self.sent]
                self.sent += 1
                return action
            if motion.warning(self.observer.readings(), self.actions) != self.sent:
                raise rollout.EvaluationError(
                    "Public warning did not repeat at the replay boundary"
                )
            self.continuation = motion.Continuation(self.move, self.observer, obs)
        return self.continuation(obs)


def match(parent, child, count):
    a, b = parent["episode"], child["episode"]
    require(parent["radius"] == child["radius"], "same radius")
    for field in ("task", "limit", "seed", "layout_hash", "reset_sensor_hash"):
        require(a[field] == b[field], f"matched {field}")
    require(len(b["actions"]) >= count, "short replay")
    require(b["actions"][:count] == a["actions"][:count], "prefix commands")
    require(b["state_hashes"][: count + 1] == a["state_hashes"][: count + 1], "prefix physics")
    require(child["tip"][:count] == parent["tip"][:count], "prefix coordinates")


def branch(env, parent, index):
    actions = parent["episode"]["actions"]
    end = parent["end"]
    require(end is not None, "branch without a trigger")
    require(sim.metadata(env, False) == parent["simulator"], "simulator identity")
    if index == -1:
        policy = iter(actions)
        episode = rollout.run_episode(env, lambda obs: next(policy), seed=parent["episode"]["seed"])
        result = env.packet(episode)
        match(parent, result, len(actions))
        require(episode.outcome == parent["episode"]["outcome"], "unchanged replay")
        return {**result, "refitted": None}
    policy = Prefix(actions[:end], motion.menu()[index])
    episode = rollout.run_episode(env, policy, seed=parent["episode"]["seed"])
    result = env.packet(episode)
    match(parent, result, end)
    require(episode.outcome in ("success", "truncated", "terminated"), "branch execution")
    require(policy.continuation is not None and len(episode.actions) > end, "empty branch")
    return {**result, "refitted": policy.continuation.refitted}


def rehearse(folder):
    """Previously published validation data, deliberately outside the new draws."""
    from . import design

    seed = 460240031
    folder.mkdir(parents=True, exist_ok=True)
    raw = sim.make_env(sim.PEG, False)
    try:
        env = Instrument(raw, folder)
        p = design.population()[0]
        record = baseline(env, design.source(p), seed)
        require(record["episode"]["outcome"] == "truncated" and record["end"] == 69, "demo")
        env.replay = True
        for index in (-1, 0, 1, 2, 31):
            fresh = branch(env, record, index)
            if index >= 0:
                cut = record["end"]
                require(
                    not np.array_equal(
                        fresh["episode"]["actions"][cut], record["episode"]["actions"][cut]
                    ),
                    "rehearsal intervention",
                )
        print("Verified the original 100 commands and four branches after command 69.")
    finally:
        raw.close()
