"""Bounded local evolution of one measured peg controller. No model calls."""

import random

from . import variation

OPERATOR = "local-peg-numeric-v1"
DEFAULTS = {"perceive": 1, "grasp": 0.30, "transport": 20, "place": 0.0}
STARTS = {
    "forward": DEFAULTS,
    "short": {**DEFAULTS, "grasp": 0.70, "place": 0.30},
}
VALUES = {
    "perceive": tuple(range(1, 10)),
    "grasp": (0.20, 0.30, 0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75),
    "transport": tuple(range(16, 25)),
    "place": (-0.15, -0.10, -0.05, 0.0, 0.05, 0.10, 0.15, 0.20, 0.30),
}
SLOTS = min(map(len, VALUES.values()))
_TEMPLATES = {
    "perceive": "return (np.zeros(7), tick >= {})",
    "grasp": "grasp_x = -hl * {}",
    "transport": "if tick - mem['trans_t0'] >= {}:",
    "place": "final_peg = tgt_pos - tgt_R[:, 0] * (hl * {})",
}


def parameters(config, history, edit):
    """Sample an unseen point one coordinate away from the selected parent."""
    if edit is None:
        return STARTS[config.peg_start].copy()
    parent = history[edit["anchor"] - 1]["parameters"]
    slot = len(history) + 1
    key = f"peg-numeric/{config.seed}/{slot}"
    phase = edit["allowed"] or random.Random(key).choice(tuple(VALUES))
    candidates = list(VALUES[phase])
    random.Random(f"{key}/{phase}").shuffle(candidates)
    for value in candidates:
        child = {**parent, phase: value}
        if all(r["parameters"] != child for r in history):
            return child
    # The slot limit guarantees at least one unused setting on any axis.
    raise ValueError("Exhausted the registered numerical edits")


def proposal(parameters):
    """Always reconstruct from the pinned input. The validator also checks the actual parent."""
    if parameters.keys() != VALUES.keys():
        raise ValueError("Expected one numeric value per phase")
    _, generation = variation.proposal("fixed", 5)
    source = generation["source"]
    for phase, settings in VALUES.items():
        value = parameters[phase]
        if type(value) is not type(DEFAULTS[phase]) or value not in settings:
            raise ValueError(f"Unregistered setting for {phase}")
        template = _TEMPLATES[phase]
        old = template.format(DEFAULTS[phase])
        if source.count(old) != 1:
            raise ValueError(f"The original {phase} definition changed")
        source = source.replace(old, template.format(value))
    return {**generation, "source": source, "model": OPERATOR}
