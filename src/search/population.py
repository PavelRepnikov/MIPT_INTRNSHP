"""Fixed scene budgets, ranking and seeded parent selection."""

import json
import random
from dataclasses import asdict, dataclass

from benchmarks import splits
from evaluator import simulator as sim

from . import numeric, variation
from .repair.rules import METHODS, NUMERIC_METHODS, RANDOMIZED

TASKS = (*sim.WARMUPS, sim.PEG, sim.PROCEDURAL, *sim.OSC_TASKS)
IDEAS = (
    "Favor simple robust geometry and a compact motion schedule.",
    "Use feedback to guard transitions and handle occasional missing observations.",
    "Consider alternative grasp orientations and a fallback camera view.",
)
PEG_PROFILE = "peg-discovery-v1"
PATCH_PROFILE = "peg-patch-v2"
FRAME_PROFILE = "peg-frames-v3"
JAW_PROFILE = "peg-symmetry-v4"
OBJECT_PROFILE = "object-frames-v1"
PEG_PROFILES = (PEG_PROFILE, PATCH_PROFILE, FRAME_PROFILE, JAW_PROFILE)
PROMPT_PROFILES = (*PEG_PROFILES, OBJECT_PROFILE)
PATCH_PROFILES = (PATCH_PROFILE, FRAME_PROFILE, JAW_PROFILE, OBJECT_PROFILE)
OBJECT_IDEAS = (
    (
        "Look for a stable, balanced grip. Consider the smallest feasible wrist rotation. "
        "Allow enough time for release and settling."
    ),
    (
        "Explore an off-center grip on available material. Compare finger orientations "
        "at pickup and placement. Budget for reorientation and any later object."
    ),
    (
        "Choose the grip and approach direction independently from the observed shape. "
        "Consider feedback transitions with an upper time limit per phase."
    ),
)
PEG_IDEAS = (
    (
        "Explore a balanced grip near the center. Consider the smallest wrist turn "
        "at pickup and plan a compact schedule with a fixed budget for insertion."
    ),
    (
        "Explore gripping toward the white end. Compare equivalent jaw orientations "
        "for reach and allocate time for rotation and settling before insertion."
    ),
    (
        "Choose the grip point independently using the observed dimensions. Consider "
        "the wrist orientation at both ends of transport. Try feedback transitions "
        "with explicit time limits for every stage, retaining time for insertion."
    ),
)


@dataclass(frozen=True)
class Config:
    task: str
    slots: int
    seed: int = 202601
    split: str = "development"
    scenes: tuple[int, ...] = ()
    founders: int = 2
    elite_size: int = 5
    max_tokens: int = 4096
    condition: str | None = None  # absent in the original Step 5 transcripts
    redirect_probability: float | None = None
    max_prompt_bytes: int | None = None
    variation: str | None = None
    camera_clearance: bool = False
    placement_entry: bool = False
    peg_start: str | None = None
    prompt_profile: str | None = None
    rank_arrivals: bool = False

    def __post_init__(self):
        if self.task not in TASKS or self.split not in ("development", "search"):
            raise ValueError("Unknown task or split")
        methods = NUMERIC_METHODS if self.peg_start else METHODS
        if self.condition is not None and self.condition not in methods:
            raise ValueError("Unknown repair condition")
        if self.task == sim.ASSEMBLY and self.condition not in (None, "phase", "unrestricted"):
            raise ValueError(
                "Assembly D2 has no validated clearance model. Use phase or unrestricted"
            )
        if type(self.camera_clearance) is not bool or (
            self.camera_clearance
            and (
                self.task != sim.PEG
                or not self.condition
                or self.variation
                or self.split != "development"
            )
        ):
            raise ValueError("Camera clearance is available for development peg repairs only")
        if type(self.placement_entry) is not bool or (
            self.placement_entry and not self.camera_clearance
        ):
            raise ValueError(
                "Placement entry requires camera clearance for the development peg task"
            )
        if self.prompt_profile == OBJECT_PROFILE:
            if (
                self.task not in (sim.PROCEDURAL, *sim.OSC_TASKS)
                or not self.condition
                or self.split != "development"
            ):
                raise ValueError(
                    "Object discovery needs a development kit or assembly task with repair"
                )
        elif self.prompt_profile is not None and (
            self.prompt_profile not in PEG_PROFILES or not self.placement_entry or self.peg_start
        ):
            raise ValueError("The peg discovery prompt requires placement entry and model search")
        if type(self.rank_arrivals) is not bool or (
            self.rank_arrivals and (not self.placement_entry or self.peg_start)
        ):
            raise ValueError("Arrival ranking requires placement entry and model search")
        if self.peg_start is not None and (
            self.peg_start not in numeric.STARTS
            or not self.placement_entry
            or self.founders != 1
            or self.slots > numeric.SLOTS
        ):
            raise ValueError(
                f"Numeric peg search requires a registered start, placement entry, one founder and at most {numeric.SLOTS} slots"
            )
        if self.variation is not None and (
            self.variation not in variation.METHODS
            or self.task != sim.PEG
            or self.split != "development"
            or self.condition != "unrestricted"
            or self.slots != len(variation.GRID)
            or self.founders != 1
        ):
            raise ValueError("The fixed-parent sweep requires one peg parent and the full grid")
        probability = self.redirect_probability
        if self.condition in RANDOMIZED:
            if type(probability) not in (int, float) or not 0 <= probability <= 1:
                raise ValueError("Random redirection needs a probability in [0, 1]")
        elif probability is not None:
            raise ValueError("Only random redirection takes a probability")
        if self.max_prompt_bytes is not None and (
            type(self.max_prompt_bytes) is not int or self.max_prompt_bytes < 1
        ):
            raise ValueError("Prompt byte limit must be a positive integer")
        if not 0 <= self.seed < 2**32:
            raise ValueError("Search seed must be an unsigned 32-bit integer")
        if min(self.slots, self.founders, self.elite_size, self.max_tokens) < 1:
            raise ValueError("Slots, founder count, archive size and token cap must be positive")
        if self.split == "search":
            manifest = json.loads(splits.MANIFEST.read_text())
            if self.task not in manifest["scenes"]:
                raise ValueError(f"{self.task} has development scenes only")
            seeds = tuple(manifest["scenes"][self.task]["search"])
            if self.scenes and tuple(self.scenes) != seeds:
                raise ValueError("The search split is frozen")
        else:
            seeds = tuple(self.scenes) or (0, 1, 2, 3)
            if any(type(s) is not int or not 0 <= s < splits.DEVELOPMENT_END for s in seeds):
                raise ValueError("Use only development scenes 0 through 127")
        if len(seeds) != len(set(seeds)) or not 1 <= len(seeds) <= 8:
            raise ValueError("Use one to eight distinct scenes")
        object.__setattr__(self, "scenes", seeds)

    def settings(self):
        """Leave absent options out of older portable transcripts."""
        return {
            k: v
            for k, v in asdict(self).items()
            if v is not None
            and (k not in ("camera_clearance", "placement_entry", "rank_arrivals") or v)
        }


def archive(history, capacity, *, rank_arrivals=False):
    """Retain the best representative of each observed action stream."""

    def rank(row):
        # A long carry can saturate progress before the peg reaches the opening.
        # Count public, observer-confirmed arrivals, never clearance votes.
        arrivals = 0
        if rank_arrivals:
            arrivals = sum(
                "place" in trial["feedback"]["diagnosis"]["reached"] for trial in row["trials"]
            )
        return -row["successes"], -arrivals, -row["progress"], row["slot"]

    eligible = (row for row in history if row["status"] == "evaluated")
    ranked = sorted(eligible, key=rank)
    best = {}
    for row in ranked:
        best.setdefault(row["behavior"], row["slot"])
        if len(best) == capacity:
            break
    return list(best.values())


def select(config, history):
    """Decisions depend on the slot index, never on a process-global RNG."""
    slot = len(history) + 1
    # Keep founders independent after a rejected reply. Legacy transcripts
    # predate the paired conditions and always scheduled immediate repairs.
    independent = config.condition and slot <= config.founders
    if history and not independent and history[-1]["status"] in ("invalid", "duplicate", "failed"):
        return "repair", history[-1], ""
    elites = archive(history, config.elite_size, rank_arrivals=config.rank_arrivals)
    if slot <= config.founders or not elites:
        ideas = PEG_IDEAS if config.prompt_profile in PEG_PROFILES else IDEAS
        if config.prompt_profile == OBJECT_PROFILE:
            ideas = OBJECT_IDEAS
        return "initialize", None, ideas[(config.seed + slot - 1) % len(ideas)]
    rng = random.Random(f"{config.seed}/{slot}")
    weights = range(len(elites), 0, -1)
    parent = rng.choices(elites, weights=weights, k=1)[0]
    return "mutate", history[parent - 1], ""


def summary(config, history):
    elites = archive(history, config.elite_size, rank_arrivals=config.rank_arrivals)
    result = {
        "completed": len(history),
        "charged_scenes": len(history) * len(config.scenes),
        "simulator_calls": sum(row["simulator_calls"] for row in history),
        "steps": sum(t["feedback"]["steps"] for row in history for t in row["trials"]),
        "proposals": sum(row["usage"] is not None for row in history),
        "unknown_usage": sum(row["usage"] is None for row in history),
        "input_tokens": sum(row["usage"]["input"] for row in history if row["usage"]),
        "output_tokens": sum(row["usage"]["output"] for row in history if row["usage"]),
        "elites": elites,
        "best_program": f"slots/{elites[0]:04d}/program.py" if elites else None,
    }
    if config.condition:
        trials = [t for row in history for t in row["trials"]]
        edits = [row["edit"] for row in history if "edit" in row]
        live = [r["usage"] for r in history if r["origin"] == "live" and r["usage"]]
        result.update(
            condition=config.condition,
            live_replies=len(live),
            live_input_tokens=sum(u["input"] for u in live),
            live_output_tokens=sum(u["output"] for u in live),
            geometry_s=sum(t["geometry_s"] for t in trials),
            ik_calls=sum(t["ik_calls"] for t in trials),
            edits=len(edits),
            restricted=sum(e["allowed"] is not None for e in edits),
            redirected=sum(
                e["evidence"]["phase"] == "place" and e["allowed"] == "grasp" for e in edits
            ),
            rejected=sum(r["status"] in ("invalid", "duplicate") for r in history),
            recovered=sum(r.get("recovered", 0) for r in history),
            lost=sum(r.get("lost", 0) for r in history),
        )
    return result
