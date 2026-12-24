"""Independent event timelines for command replay, inaccessible to the search."""

from discovery.design import check
from evaluator import simulator as sim
from intent import check as independent
from intent.conditions import Observer

from . import export

# A bit is an instantaneous predicate *after* one accepted action.
# lost_insert is a transition, reconstructed from first_piece_assembled.
FIELDS = {t: tuple(k for k in keys if k != "lost_insert") for t, keys in export.EVENTS.items()}


def encode(task, flags):
    keys = FIELDS[task]
    check(set(keys) == set(flags), "complete physical observations")
    return sum(int(bool(flags[k])) << i for i, k in enumerate(keys))


class Capture(Observer):
    def __init__(self, env, root, task, shadow=None):
        super().__init__(env, root, task)
        self.bits = bytearray()
        self.shadow = shadow

    def reset(self, **kwargs):
        obs, info = super().reset(**kwargs)
        if self.shadow is not None:
            self.shadow.observe(obs)
        return obs, info

    def step(self, action):
        result = super().step(action)
        if self.task == "peg":
            self.bits.append(encode(self.task, sim.milestones(self.env, result[-1])))
        if self.shadow is not None:
            self.shadow.observe(sim.observe(result[0], False))
        return result

    def milestones(self):
        # The OSC adapter queries this method once per frame. Return its flags unchanged.
        flags = self.env.milestones()
        self.bits.append(encode(self.task, flags))
        return flags


def frames(job, detail):
    data = bytes.fromhex(detail["frames"])
    keys = FIELDS[job["task"]]
    groups = {name: [] for name in keys}
    check(len(data) == job["steps"] == detail["states"] - 1, "one state after every action")
    for step, value in enumerate(data, 1):
        check((value >> len(keys)) == 0, "valid stage mask")
        for i, k in enumerate(keys):
            if value & (1 << i):
                groups[k].append(step)
    found = {name: hits[0] for name, hits in groups.items() if hits}
    if start := found.get("first_piece_assembled"):
        mask = 1 << keys.index("first_piece_assembled")
        loss = next((t for t in range(start + 1, len(data) + 1) if not data[t - 1] & mask), None)
        if loss is not None:
            found["lost_insert"] = loss
    recorded = {a: int(b) for a, b in (s.split("=") for s in job["milestones"].split())}
    check(found == recorded, "all first events and the first placement loss")
    return groups


def geometry(job, values):
    return {
        "unit": job["unit"],
        "case": job["case"],
        "stage": job["stage"],
        **independent.condition_episode(job, values),
    }


def alignment(job, detail, row):
    """Match self reports to independent physical events, without assuming shared meanings."""
    groups = frames(job, detail)
    check(job["record"] == row["record"], "original trajectory")
    result = {k: job[k] for k in ("unit", "task", "stage", "arm", "version", "index", "record")}
    times = {
        k: int(row[k]) if row[k] != "" else None for k in ("run_at", "witness_at", "effect_at")
    }
    check(all(0 <= t < job["steps"] for t in times.values() if t is not None), "trace time")
    r, e = times["run_at"], times["effect_at"]
    check(e is None or r is not None and r < e, "strictly later witness")
    result.update(times)
    labels = ("near", "grasp", "lift", "next", "second_near", "second_grasp", "second_lift")
    keys = FIELDS[job["task"]]
    for i, label in enumerate(labels):
        available = i < len(keys)
        hits = groups[keys[i]] if available else []
        # At time zero no post-action state has been observed. Never imply a negative.
        for point, t in times.items():
            value = None if not available or t in (None, 0) else int(t in hits)
            result[f"{point[:-3]}_{label}"] = value
        result[f"after_run_{label}"] = (
            int(bool(hits) and hits[-1] > r) if available and r is not None else None
        )
        result[f"new_after_run_{label}"] = (
            int(bool(hits) and hits[0] > r) if available and r is not None else None
        )
        result[f"by_effect_{label}"] = (
            int(any(r < t <= e for t in hits)) if available and e is not None else None
        )
        result[f"steps_{label}"] = len(hits) if available else None
    return result
