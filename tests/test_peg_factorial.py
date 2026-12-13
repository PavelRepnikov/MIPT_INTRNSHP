"""Regression checks for the four frozen controllers and scene-wise contrasts."""

import json

import pytest

from benchmarks import peg_factorial
from evaluator import sandbox


def test_all_programs_reconstruct_and_guards_run_before_simulation():
    spec = json.loads(peg_factorial.DESIGN.read_text())
    programs = peg_factorial.prepare(spec)
    assert len({sandbox.identifier(x) for x in programs.values()}) == 4
    for changes in (
        {"development_scenes": [0]},
        {"development_scenes": [24] * 16},
        {"development_scenes": list(range(113, 129))},
        {"episode_cap": 63},
        {"development_scenes": list(range(96, 112))},
        {"model_calls": 1},
    ):
        with pytest.raises(ValueError):
            peg_factorial.prepare({**spec, **changes})
    spec["programs"]["fixed"]["5"] = "different"
    with pytest.raises(ValueError, match="source changed"):
        peg_factorial.prepare(spec)


def test_paired_contrasts_by_scene():
    cells = {
        "housing/5": {"solved": [1, 2, 3], "episodes": 4},
        "fixed/5": {"solved": [2, 4], "episodes": 4},
        "housing/1": {"solved": [1], "episodes": 4},
        "fixed/1": {"solved": [1, 4], "episodes": 4},
    }
    differences = peg_factorial.contrasts(cells)
    assert differences["grip_with_refit"] == {
        "wins": 2,
        "losses": 1,
        "both": 1,
        "neither": 0,
        "difference": 0.25,
    }
    assert differences["interaction"] == 0.5
    assert differences["refit_housing"]["difference"] == 0.5
    assert differences["refit_fixed"]["difference"] == 0
