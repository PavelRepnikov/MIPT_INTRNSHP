"""Preserve the prospective development-only cross-layout check."""

import json

import pytest

from evaluator import simulator as sim
from experiments import records
from report import transfer


def test_transfer_panel_excludes_all_live_discovery_and_paired_layouts():
    design = json.loads(transfer.DESIGN.read_text())
    spec = json.loads((transfer.EXPERIMENTS / "configs" / "peg-mechanism.json").read_text())
    siblings = [12, 13, 14, 15, 60, 61, 62, 63]
    expected = sorted(set(range(16, 128)) - {17, 23, 42, 43, 60, 61, 62, 63})
    assert design["development_scenes"] == transfer.layouts(spec, siblings) == expected
    assert design["task"] == sim.PEG and design["model_calls"] == 0
    assert design["archive_sha256"] == records.file_hash(transfer.ARCHIVE)
    for extra in [0, 60, -1, 128]:
        with pytest.raises(ValueError, match="development-only"):
            transfer.layouts(spec, [*siblings, extra])


def test_transfer_freeze_retains_shared_leaders_and_all_searches():
    design = json.loads(transfer.DESIGN.read_text())
    roles = design["roles"]
    keys = [g[r] for g in roles for r in transfer.ROLES]
    assert [g["seed"] for g in roles] == list(range(1100, 1124))
    assert len(keys) == 72 and len(set(keys)) == 41
    assert set(keys) == design["policies"].keys()
    assert len(set(design["policies"].values())) == 41
    assert design["episode_cap"] == 41 * 104
    assert sum(g["final"] != g["founder"] for g in roles) == 14
    assert sum(g["final"] != g["selected"] for g in roles) == 9
    for g in roles:
        for role, limit in zip(transfer.ROLES, (3, 5, 10), strict=True):
            seed, slot = map(int, g[role].split("-"))
            assert seed == g["seed"] and 1 <= slot <= limit


def test_snapshot_source_uses_the_original_ranking_and_ties():
    spec = {
        "slots": 4,
        "founders": 2,
        "elite_size": 2,
        "tasks": {sim.PEG: {"rank_arrivals": True}},
    }
    history = [
        {
            "slot": i,
            "successes": wins,
            "status": "evaluated",
            "behavior": i,
            "progress": score,
            "trials": [{"feedback": {"diagnosis": {"reached": reached}}}],
        }
        for i, (wins, reached, score) in enumerate(
            [(0, [], 10), (0, ["place"], 1), (0, ["place"], 1), (1, [], 0)], 1
        )
    ]
    job = {
        "key": "fixture",
        "curve": [
            {"checkpoint": 3, "validation": {"slot": 2}},
            {"checkpoint": 4, "validation": {"slot": 4}},
        ],
        "research": {"slot": 2},
        "selected_at": 3,
    }
    assert transfer._leaders(job, history, spec) == {"founder": 2, "selected": 2, "final": 4}
    job["research"]["slot"] = 4
    with pytest.raises(ValueError, match="selection"):
        transfer._leaders(job, history, spec)
    job["curve"][0]["validation"]["slot"] = 3
    with pytest.raises(ValueError, match="checkpoint"):
        transfer._leaders(job, history, spec)


def test_one_trial_can_fill_multiple_roles_but_only_once_per_role():
    roles = [
        {"founder": "a", "selected": "b", "final": "c"},
        {"founder": "d", "selected": "d", "final": "d"},
    ]
    cells = {k: {"solved": v} for k, v in zip("abcd", ([], [1, 2], [2], [1, 2, 3]), strict=True)}
    assert transfer.contrasts(roles, cells) == {
        "successes": {"founder": 3, "selected": 5, "final": 4},
        "final_minus_founder": 1,
        "final_minus_selected": -1,
    }
