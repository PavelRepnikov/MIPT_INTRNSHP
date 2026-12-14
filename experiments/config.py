"""Validate a complete design before creating a directory or contacting a model."""

import hashlib
import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

from benchmarks import splits
from evaluator import protocol
from evaluator import simulator as sim
from search import logs, numeric, population, variation
from search.repair import rules


@dataclass(frozen=True)
class Job:
    config: population.Config
    validation: tuple[int, ...]
    research: tuple[int, ...]

    @property
    def method(self):
        return self.config.variation or self.config.condition or "legacy"

    @property
    def key(self):
        return f"{self.config.task}/{self.config.seed}/{self.method}"


@dataclass(frozen=True)
class Plan:
    spec: dict
    jobs: tuple[Job, ...]
    budget: dict

    @property
    def live(self):
        return self.spec["mode"] == "live"

    @property
    def recorded(self):
        return self.spec["mode"] == "recorded"

    def summary(self):
        return {
            "id": self.spec["id"],
            "mode": self.spec["mode"],
            "budget": self.budget,
            "order": [job.key for job in self.jobs],
        }


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate configuration key {key}")
        result[key] = value
    return result


def _fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise TypeError("Expected a JSON object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"Missing keys {sorted(missing)}, unknown keys {sorted(extra)}")


def _number(value, name, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return value


def _list(values, name, kind=int):
    if not isinstance(values, list) or not values or not all(type(v) is kind for v in values):
        raise ValueError(f"Expected a nonempty list of {kind.__name__} values for {name}")
    if len(set(values)) != len(values):
        raise ValueError(f"Duplicate {name}")
    return values


def _scenes(name, task, random_method):
    fields = ("search", "validation", "research")
    _fields(
        task,
        (*fields, "redirect_probability") if random_method else fields,
        ("camera_clearance", "placement_entry", "prompt_profile", "rank_arrivals"),
    )
    panels = [tuple(_list(task[key], key)) for key in fields]
    if name not in population.TASKS or len(panels[0]) > 8:
        raise ValueError(f"Unsupported task or search batch size for {name}")
    flat = [seed for panel in panels for seed in panel]
    if len(flat) != len(set(flat)):
        raise ValueError(f"Overlapping scene panels in {name}")
    if any(not 0 <= seed < splits.DEVELOPMENT_END for seed in flat):
        raise ValueError(f"Only development scenes 0–{splits.DEVELOPMENT_END - 1} are allowed")
    if name == sim.PROCEDURAL:
        from evaluator.kits import KIT_COUNT

        boards = [{splits.kit_for_seed(seed, KIT_COUNT) for seed in p} for p in panels]
        if len(set.union(*boards)) != len(flat):
            raise ValueError("Use distinct kit boards within and across development panels")
    return panels


def build(spec):
    _fields(
        spec,
        (
            "schema",
            "id",
            "mode",
            "hypothesis",
            "motivation",
            "methods",
            "baseline",
            "seeds",
            "tasks",
            "slots",
            "checkpoints",
            "budget",
        ),
        (
            "founders",
            "elite_size",
            "max_tokens",
            "max_prompt_bytes",
            "transcripts",
            "replay",
            "peg_start",
        ),
    )
    if type(spec["schema"]) is not int or spec["schema"] != 1:
        raise ValueError("Expected experiment schema 1")
    if not isinstance(spec["id"], str) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", spec["id"]
    ):
        raise ValueError("Use a short experiment id with letters, digits, '-' or '_'")
    for field in ("hypothesis", "motivation"):
        if not isinstance(spec[field], str) or not spec[field].strip():
            raise ValueError(f"Describe the experiment's {field}")
    if spec["mode"] not in ("live", "recorded", "local"):
        raise ValueError("Choose live, recorded or local mode")
    live = spec["mode"] == "live"
    methods = _list(spec["methods"], "methods", str)
    sweep = bool(set(methods).intersection(variation.METHODS))
    if "peg_start" in spec:
        if (
            live
            or not isinstance(spec["peg_start"], str)
            or spec["peg_start"] not in numeric.STARTS
            or set(methods) - set(rules.NUMERIC_METHODS)
        ):
            raise ValueError("Choose a registered offline peg start and repair methods")
    elif sweep:
        if live or spec["baseline"] != variation.pair(methods)[0]:
            raise ValueError("Use the registered offline pair and baseline")
    elif spec["mode"] == "local":
        raise ValueError("Local mode requires a registered fixed-parent sweep")
    elif (set(methods) - set(rules.METHODS)) and (live or methods != ["legacy"]):
        raise ValueError("Use supported methods or replay legacy alone")
    if spec["baseline"] not in methods:
        raise ValueError("Baseline must be one of the methods")
    seeds = _list(spec["seeds"], "search seeds")
    if sweep and seeds != [202601]:
        raise ValueError("The fixed-parent sweep represents one recorded search with seed 202601")
    slots = _number(spec["slots"], "slots")
    founders = _number(spec.get("founders", 2), "founders")
    elites = _number(spec.get("elite_size", 5), "elite_size")
    tokens = _number(spec.get("max_tokens", 4096), "max_tokens")
    points = _list(spec["checkpoints"], "checkpoints")
    if founders > slots or points != sorted(points) or points[0] < 1 or points[-1] != slots:
        raise ValueError("Founders must fit. Checkpoints must increase from >= 1 to the last slot")
    if not isinstance(spec["tasks"], dict) or not spec["tasks"]:
        raise ValueError("Specify task panels")
    jobs = []
    for task, panels in sorted(spec["tasks"].items()):
        randomized = any(m in rules.RANDOMIZED for m in methods)
        search, validation, research = _scenes(task, panels, randomized)
        for seed in seeds:
            order = sorted(methods)
            random.Random(f"method-order/{task}/{seed}").shuffle(order)
            for method in order:
                cfg = population.Config(
                    task,
                    slots,
                    seed=seed,
                    scenes=search,
                    founders=founders,
                    elite_size=elites,
                    max_tokens=tokens,
                    condition="unrestricted" if sweep else None if method == "legacy" else method,
                    variation=method if sweep else None,
                    camera_clearance=panels.get("camera_clearance", False),
                    placement_entry=panels.get("placement_entry", False),
                    prompt_profile=panels.get("prompt_profile"),
                    rank_arrivals=panels.get("rank_arrivals", False),
                    peg_start=spec.get("peg_start"),
                    redirect_probability=panels.get("redirect_probability")
                    if method in rules.RANDOMIZED
                    else None,
                    max_prompt_bytes=spec.get("max_prompt_bytes"),
                )
                jobs.append(Job(cfg, validation, research))

    if spec["mode"] != "recorded":
        if "transcripts" in spec or "replay" in spec:
            raise ValueError("Only recorded designs can include transcripts or reference frames")
    else:
        _fields(spec.get("transcripts"), [job.key for job in jobs])
        if not all(isinstance(s, str) and s.strip() for s in spec["transcripts"].values()):
            raise ValueError("Provide a transcript filename for each job")
        if "replay" in spec:
            replay = spec["replay"]
            _fields(replay, ("frames", "outcomes"))
            permitted = {
                f"panels/{job.config.task}/starts/{seed}.bin"
                for job in jobs
                for seed in (*job.config.scenes, *job.validation, *job.research)
            }
            _fields(replay["frames"], (), permitted)
            for fingerprint in (*replay["frames"].values(), replay["outcomes"]):
                if not isinstance(fingerprint, str) or not re.fullmatch(
                    "[0-9a-f]{64}", fingerprint
                ):
                    raise ValueError("Expected a SHA-256 digest in the replay plan")

    # The first method in each group pays for the shared founders. Later edits
    # can also match but we reserve the worst case before any paid request.
    groups = len(seeds) * len(spec["tasks"])
    calls = groups * (founders + len(methods) * (slots - founders)) if live else 0
    episodes = {
        "search": sum(slots * len(j.config.scenes) for j in jobs),
        "validation": sum(len(points) * len(j.validation) for j in jobs),
        "research": sum(len(j.research) for j in jobs),
    }
    limits = spec["budget"]
    _fields(limits, ("episodes", "live_calls", "completion_tokens"))
    reserve = {
        "episodes": sum(episodes.values()),
        "live_calls": calls,
        "completion_tokens": calls * tokens,
    }
    for key, amount in reserve.items():
        limit = _number(limits[key], key, 0)
        if amount > limit:
            raise ValueError(f"{key} budget exceeded: need {amount}, cap {limit}")
    return Plan(
        spec,
        tuple(jobs),
        {
            "searches": len(jobs),
            "proposals": slots * len(jobs),
            "episode_slots": episodes,
            **reserve,
        },
    )


def read(path: Path):
    plan = build(json.loads(path.read_text(), object_pairs_hook=_unique))
    tapes = {}
    if plan.jobs[0].config.variation or plan.jobs[0].config.peg_start:
        variation.original()
    if plan.recorded:
        for job in plan.jobs:
            tapes[job.key] = logs.read(path.parent / plan.spec["transcripts"][job.key])
        check_tapes(plan, tapes)
        check_frames(plan, path.parent)
    return plan, tapes


def check_frames(plan, base, *, copy_to=None):
    """Only recorded runs can import reset references. Physics is still rerun."""
    for rel, expected in plan.spec.get("replay", {}).get("frames", {}).items():
        path = base / rel
        if path.stat().st_size != protocol.frame_size(False) + 96:
            raise ValueError(f"Invalid frame size for {rel}")
        data = path.read_bytes()
        if (
            hashlib.sha256(data).hexdigest() != expected
            or hashlib.sha256(data[32:]).digest() != data[:32]
        ):
            raise ValueError(f"Recorded reset changed for {rel}")
        if copy_to is not None:
            target = copy_to / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def check_tapes(plan, tapes):
    """Reject missing jobs, split overrides and unmatched founders up front."""
    if not plan.recorded:
        if tapes:
            raise ValueError("Unexpected recordings outside recorded mode")
        return
    _fields(tapes, [job.key for job in plan.jobs])
    groups = {}
    for job in plan.jobs:
        cfg = job.config
        tape = tapes[job.key]
        _fields(tape, ("config", "turns"))
        if logs.digest(cfg.settings()) != logs.digest(tape["config"]):
            raise ValueError(f"Transcript configuration mismatch for {job.key}")
        turns = tape["turns"]
        if not isinstance(turns, list) or len(turns) != cfg.slots:
            raise ValueError(f"Missing responses for {job.key}")
        for turn in turns:
            _fields(turn, ("generation", "request", "decision"))
            if not isinstance(turn["generation"], dict) or not isinstance(turn["decision"], dict):
                raise TypeError(f"Incomplete response for {job.key}")
        if cfg.variation:
            for slot, turn in enumerate(turns, 1):
                request, generation = variation.proposal(cfg.variation, slot)
                if turn["request"] != logs.digest(request) or turn["generation"] != generation:
                    raise ValueError("Local replay differs from the fixed grid")
            continue
        if cfg.peg_start:
            for turn in turns:
                params = turn["decision"].get("parameters")
                if not isinstance(params, dict) or numeric.proposal(params) != turn["generation"]:
                    raise ValueError("Local proposal differs from its numeric settings")
        first = turns[: cfg.founders]
        if first != groups.setdefault((cfg.task, cfg.seed), first):
            raise ValueError(f"Unmatched founder transcripts in {job.key}")
