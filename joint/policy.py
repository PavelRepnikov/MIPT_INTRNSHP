"""Compile typed strategy choices into an existing, generated Panda controller.

A model reply can supply only bounded integers. No reply is evaluated or imported.
The four functions pass the project's isolated parser. The actual program runs in
the evaluator sandbox with the previously frozen recovery observer.
"""

from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path

from benchmarks import peg_reobserve
from evaluator import protocol, sandbox
from rewind import deploy, motion
from rewind import design as old
from search import logs, program

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PAST = PROJECT / "experiments/results/discovery/insertions/1116-10.py.txt"
BLOCKS = {
    "grasp": ("rear_pct", "floor_mm", "height10"),
    "approach": ("gap_mm", "via_mm", "carry", "settle", "ramp", "extra_mm"),
    "align": ("looks", "lead", "side10", "up10"),
}
# Inclusive, discretized units. Last column is the local mutation scale.
BOUNDS = {
    "rear_pct": (20, 78, 6),
    "floor_mm": (0, 74, 7),
    "height10": (-20, 20, 6),
    "gap_mm": (24, 68, 6),
    "via_mm": (36, 92, 9),
    "carry": (9, 16, 2),
    "settle": (10, 22, 3),
    "ramp": (7, 16, 2),
    "extra_mm": (-8, 14, 4),
    "looks": (0, 2, 1),
    "lead": (3, 8, 2),
    "side10": (-25, 25, 5),
    "up10": (-25, 25, 6),
}


def require(ok, label):
    if not ok:
        raise ValueError(f"Joint search check failed for {label}")


@dataclass(frozen=True)
class Recipe:
    rear_pct: int = 30
    floor_mm: int = 0
    height10: int = 0
    gap_mm: int = 50
    via_mm: int = 80
    carry: int = 15
    settle: int = 20
    ramp: int = 12
    extra_mm: int = 0
    looks: int = 0
    lead: int = 7
    side10: int = 0
    up10: int = 0

    def __post_init__(self):
        for name, value in asdict(self).items():
            low, high, _ = BOUNDS[name]
            require(type(value) is int and low <= value <= high, name)

    def effective(self):
        return self if self.looks else replace(self, lead=7)

    def splice(self, other, *blocks):
        return replace(
            self, **{n: getattr(other, n) for k in blocks for n in BLOCKS[k]}
        ).effective()

    def changed(self, before):
        return [
            k
            for k, names in BLOCKS.items()
            if any(getattr(self, n) != getattr(before, n) for n in names)
        ]


START = Recipe()
INCUMBENT = Recipe(rear_pct=55, looks=1)


@lru_cache(maxsize=1)
def incumbent():
    """The actual square-estimator controller from the prior development study."""
    source = peg_reobserve.controllers(square=True)["retry"]
    require(
        sandbox.identifier(source)
        == "candidate:135ac79d2a3f52e56a4b4bd03e971367b68ec251aa223485ba55eb7c01ffcc2e",
        "incumbent",
    )
    return source


@lru_cache(maxsize=1)
def recovery():
    """Reuse the exact suffix, including the first warning rule and command 80 cutoff."""
    plan = logs.read(old.LOCK)["plan"]
    chosen = logs.read(old.SELECTION)["data"]["selected"]
    move = motion.menu()[chosen]
    require(chosen == 22 and plan["menu"][chosen] == asdict(move), "frozen move")
    p = plan["parents"][7]
    parent = old.source(p)
    full = deploy.compile_candidate(p, move)
    require(full.startswith(parent + b"\n\n") and p["id"] == 8, "existing wrapper")
    return full[len(parent) :]


def wrap(source):
    raw = source + recovery()
    require(len(raw) <= protocol.MAX_SOURCE, "sandbox size")
    return raw


def _change(source, anchor, updated):
    require(source.count(anchor) == 1, "unique controller anchor")
    return source.replace(anchor, updated)


@lru_cache(maxsize=2048)
def core(recipe):
    require(isinstance(recipe, Recipe), "typed recipe")
    r = recipe.effective()
    if r == INCUMBENT:
        return incumbent()
    raw = program.definitions(incumbent()).decode()
    if r.rear_pct != 55 or r.floor_mm:
        rule = f"hl * {r.rear_pct / 100}"
        if r.floor_mm:
            rule = f"min(0.8 * hl, max({rule}, {r.floor_mm / 1000}))"
        raw = _change(raw, "grasp_x = -hl * 0.55", f"grasp_x = -{rule}")
    if r.height10:
        anchor = "grasp_pos[2] = pose0[2, 3]"
        raw = _change(raw, anchor, anchor + f" + ({r.height10 / 10000})")
    # Keep the original pickup motion, jaw transform, approach and ramp structure.
    for anchor, updated in (
        ("(hl + 0.05)", f"(hl + {r.gap_mm / 1000})"),
        ("high_pos[2] += 0.08", f"high_pos[2] += {r.via_mm / 1000}"),
        (
            "if tick >= 14:\n            mem['trans_state']",
            f"if tick >= {r.carry - 1}:\n            mem['trans_state']",
        ),
        ("if tick - mem['trans_t0'] >= 20:", f"if tick - mem['trans_t0'] >= {r.settle}:"),
        ("(tick + 1) / 12.0", f"(tick + 1) / {float(r.ramp)}"),
    ):
        raw = _change(raw, anchor, updated)
    if r.extra_mm:
        raw = _change(
            raw,
            "tgt_pos - tgt_R[:, 0] * (hl * 0.0)",
            f"tgt_pos + tgt_R[:, 0] * ({r.extra_mm / 1000})",
        )
    # The placement goal and the approach are expressed in the same measured frame.
    if r.side10 or r.up10:
        anchor = "            tgt_pos = target[:3, 3]\n"
        raw = _change(
            raw,
            anchor,
            "            target = target.copy()\n"
            f"            target[:3, 3] += target[:3, 1:3] @ np.array([{r.side10 / 10000}, {r.up10 / 10000}])\n"
            "            mem['target'] = target\n" + anchor,
        )
    scans = (r.settle - r.lead, r.settle - 2)[: r.looks]
    if scans != (13,):
        raw = _change(
            raw, "if tick - mem['trans_t0'] == 13:", f"if tick - mem['trans_t0'] in {scans}:"
        )
    if len(scans) == 2:
        # Use the most recent accepted object-in-tool estimate to crop the second fit.
        anchor = "            rel = np.linalg.inv(mem['closure_pose']) @ mem['peg_pose0']"
        raw = _change(
            raw,
            anchor,
            "            rel = np.eye(4)\n"
            "            rel[:3, :3] = mem['rel_R']\n"
            "            rel[:3, 3] = mem['rel_t']",
        )
    return program.validate(raw).source


@lru_cache(maxsize=2048)
def controller(recipe, *, fallback=True):
    source = core(recipe)
    return wrap(source) if fallback else source


def references():
    p08 = old.source(logs.read(old.LOCK)["plan"]["parents"][7])
    prior = PAST.read_bytes()
    require(program.validate(program.definitions(prior).decode()).source == prior, "search 1116")
    return {
        "start": controller(START),
        "incumbent": incumbent(),
        "incumbent_rescue": controller(INCUMBENT),
        "rewind": wrap(p08),
        "step8": prior,
    }


def variants(recipe):
    no_grip = recipe.splice(START, "grasp")
    return {
        "selected": controller(recipe),
        "start_grasp": controller(no_grip),
        "start_approach": controller(recipe.splice(START, "approach")),
        "no_refit": controller(replace(recipe, looks=0).effective()),
        "start_grasp_no_refit": controller(replace(no_grip, looks=0).effective()),
        "no_rescue": controller(recipe, fallback=False),
    }
