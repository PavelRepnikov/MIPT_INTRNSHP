"""Isolated simulation and independent checks of reset frames and native insertions."""

import hashlib
from multiprocessing.util import Finalize

import numpy as np

from evaluator import sandbox
from evaluator import simulator as sim
from report.approach import gap_mm
from rewind import engine
from search import logs
from search.resets import MAX_ROUNDED_CHANNELS

from .policy import require


class Instrument(engine.Instrument):
    """Test-only forces, in newtons. No candidate can read these channels."""

    def reset(self, **kw):
        self.contact = []
        return super().reset(**kw)

    def step(self, action):
        result = super().step(action)
        obj = self.unwrapped
        camera = obj.agent.robot.links_map["camera_link"]
        self.contact.append(
            [
                float(
                    np.linalg.norm(sim.array(obj.scene.get_pairwise_contact_forces(part, obj.box)))
                )
                for part in (camera, obj.peg)
            ]
        )
        return result


def initialize():
    global _env
    _env = sim.make_env(sim.PEG, False)
    Finalize(None, _env.close, exitpriority=1)


def path(folder, scene, policy):
    return folder / "raw" / str(scene) / (policy.removeprefix("candidate:") + ".json")


def binding(previous, stage, panel, scene, policy):
    return {"previous": previous, "stage": stage, "panel": panel, "scene": scene, "policy": policy}


def execute(folder, previous, stage, panel, scene, sources):
    """Only one job owns a given scene at a time, including on restart."""
    count = 0
    for source in sources:
        identifier = sandbox.identifier(source)
        name = path(folder, scene, identifier)
        request = binding(previous, stage, panel, scene, identifier)
        failures = 0
        if name.exists():
            packet = logs.read(name)
            require(packet["binding"] == request, "resumed run")
            if "result" in packet:
                continue
            failures = packet["interruptions"] + 1
        intent = {"binding": request, "interruptions": failures}
        name.parent.mkdir(parents=True, exist_ok=True)
        logs.write(name, intent)
        recorded = (folder / "starts" / f"{scene}.bin").exists()
        if stage == "assessment":
            env = Instrument(_env, folder, replay=recorded)
            result = engine.baseline(env, source, scene)
            result["contact"] = env.contact
        else:
            env = engine.Instrument(_env, folder, replay=recorded)
            result = env.packet(sandbox.run_candidate(env, source, seed=scene))
            result.update(simulator=sim.metadata(env, False), policy=identifier)
        logs.write(name, {**intent, "result": result})
        count += 1
    return count


def reset(folder, scene):
    raw = (folder / "starts" / f"{scene}.bin").read_bytes()
    require(len(raw) > 96 and hashlib.sha256(raw[32:]).digest() == raw[:32], "reset bytes")
    return raw[32:96].decode("ascii"), hashlib.sha256(raw[96:]).hexdigest()


def check(packet, expected, start):
    """Validate all trials, including crashes. A policy fault spends its full slot."""
    require(packet["binding"] == expected and "result" in packet, "scheduled trial")
    count = packet["interruptions"]
    require(type(count) is int and count >= 0, "interruption count")
    result = packet["result"]
    ep, capture = result["episode"], result["capture"]
    require(result["policy"] == expected["policy"], "executed policy")
    require((ep["task"], ep["seed"], ep["limit"]) == (sim.PEG, expected["scene"], 100), "task")
    n = len(ep["actions"])
    require(len(ep["state_hashes"]) == n + 1 and len(result["tip"]) == n <= 100, "trace")
    physical = logs.digest([result["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
    require((physical, ep["reset_sensor_hash"]) == start, "matched physical and public reset")
    rounded = capture["rounded_channels"]
    require(
        0 <= rounded <= MAX_ROUNDED_CHANNELS
        and ((rounded == 0) == (capture["raw_sensor_sha256"] == start[1])),
        "reset rounding",
    )
    if n:
        a = np.asarray(ep["actions"])
        require(a.shape == (n, 7) and np.isfinite(a).all() and abs(a).max() <= 1, "actions")
    status = ep["outcome"]
    fault = status in ("invalid_action", "policy_error", "policy_timeout")
    require(fault or status in ("success", "terminated", "truncated"), "episode outcome")
    if status == "truncated":
        require(ep["truncated"] and n == 100, "time limit")
    if status == "terminated":
        require(ep["terminated"], "termination")
    win = status == "success"
    gaps = [gap_mm(p, result["radius"]) for p in result["tip"]]
    require(
        [i for i, gap in enumerate(gaps, 1) if gap == 0] == ([n] if win else []), "insertion flag"
    )
    if expected["stage"] == "assessment":
        forces = np.asarray(result["contact"]).reshape(-1, 2)
        require(
            len(forces) == n and np.isfinite(forces).all() and (forces >= 0).all(), "contact trace"
        )
        require(engine.trigger(result["public"], ep) == result["end"], "public trigger")
    return {"win": int(win), "steps": n, "error": int(fault)}
