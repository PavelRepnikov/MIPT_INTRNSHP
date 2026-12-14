"""Check the frozen transfer results and the separate post hoc movement analysis."""

import csv
import json
from collections import Counter

import pytest

from report import transfer
from report import transfer_audit as audit
from report import transfer_motion as motion
from search import program


def _csv(file):
    with (audit.PUBLISHED / file).open() as stream:
        return list(csv.DictReader(stream))


def test_changed_commands_are_separate_from_motion_through_lift():
    a = {
        "actions": [1, 2, 3],
        "state_hashes": ["reset", "a", "b", "c"],
        "milestones": {"lifted": 2},
        "outcome": "truncated",
    }
    b = {
        **a,
        "actions": [1, 2, 4],
        "state_hashes": ["reset", "a", "b", "d"],
        "outcome": "success",
        "milestones": {"lifted": 2, "entered": 3},
    }
    item = motion.compare(a, b)
    assert item["first_difference"] == 3 and item["same_through_lift"] == 1
    assert item["before_entry"] is None and item["final_entry"] == 3
    assert motion.compare(a, None)["same_actions"] is None
    assert motion.compare(a, {**b, "actions": [1, 4, 5]})["same_through_lift"] == 0
    with pytest.raises(ValueError, match="state sequences"):
        motion.compare(a, {**b, "state_hashes": ["reset", "a", "bad", "d"]})


def test_only_placement_changed_in_the_three_winning_lineages():
    insertions = transfer.EXPERIMENTS / "results" / "discovery" / "insertions"
    old = (insertions / "1116-2.py.txt").read_bytes()
    new = (insertions / "1116-10.py.txt").read_bytes()
    assert motion.changes(old, old) == ""
    assert motion.changes(old, new) == "place"
    with pytest.raises(ValueError):
        motion.changes(old, new + program.DRIVER.encode())
    with pytest.raises(ValueError):
        motion.changes(old, b"# different outside the edited phase\n" + new)
    rows = [t for t in _csv("motion.csv") if t["role"] == "founder"]
    assert len(rows) == 2496
    subsets = {int(t["seed"]) for t in rows if t["changed"] == "place"}
    assert subsets == {1103, 1112, 1116, 1120, 1122}
    placement = [t for t in rows if t["changed"] == "place"]
    assert Counter(t["same_through_lift"] for t in placement) == {"1": 500, "": 20}
    gained = [r for r in rows if r["before_success"] == "0" and r["final_success"] == "1"]
    assert {r["changed"] for r in gained} == {"place"}
    assert Counter(int(r["seed"]) for r in gained) == {1112: 3, 1116: 59, 1122: 2}
    assert sum(bool(t["before_entry"]) for t in gained) == 20
    assert all(t["final_entry"] and t["first_difference"] for t in gained)
    assert all(t["same_actions"] == "0" for t in rows if t["before_success"] == "1")


def test_reset_observation_diagnosis_is_shared_between_programs():
    rows = _csv("motion.csv")
    fits = {}
    for t in rows:
        assert fits.setdefault(t["scene"], t["reset_fit"]) == t["reset_fit"]
    assert Counter(fits.values()) == {"initial": 87, "square_only": 12, "no_opening": 5}
    misses = {k for k, x in fits.items() if x != "initial"}
    for seed in ("1112", "1116"):
        seq = [t for t in rows if t["seed"] == seed and t["role"] == "founder"]
        assert {t["scene"] for t in seq if t["same_actions"] == "1"} == misses
    on_miss = {
        (r["seed"], r["scene"]) for r in rows if r["scene"] in misses and r["final_success"] == "1"
    }
    assert on_miss == {("1122", s) for s in ["66", "81", "103"]}
    assert all(fits[s] == "square_only" for _, s in on_miss)


def test_native_scores_match_the_trial_ledger_and_each_comparison():
    summary = json.loads((audit.PUBLISHED / "summary.json").read_text())
    rows = _csv("episodes.csv")
    assert len(rows) == 4264 and {r["outcome"] for r in rows} == {"success", "truncated"}
    assert sum(int(r["steps"]) for r in rows) == 424569
    layouts = sorted({int(t["scene"]) for t in rows})
    assert len(layouts) == 104 and len({t["program"] for t in rows}) == 41
    solved = {(t["program"], int(t["scene"])) for t in rows if t["success"] == "1"}
    assert len(solved) == 104
    roles = json.loads(transfer.DESIGN.read_text())["roles"]
    outcome = {}
    for role, expected in [("founder", 20), ("selected", 20), ("final", 84)]:
        wins = {(g["seed"], s) for g in roles for s in layouts if (g[role], s) in solved}
        assert len(wins) == summary["roles"][role]["successes"] == expected
        assert {k for k, s in wins} == {1112, 1116, 1122}
        outcome[role] = wins
    assert outcome["founder"] == outcome["selected"] < outcome["final"]
    assert len({s for k, s in outcome["final"]}) == 72
    for role in ("founder", "selected"):
        diff = summary["comparisons"]["final_minus_" + role]
        assert (diff["retained"], diff["recovered"], diff["lost"]) == (20, 64, 0)
        assert diff["difference_pp"] == pytest.approx(100 * 64 / 2496)
        assert diff["crossed_interval_pp"] == pytest.approx([0, 8.052884615384615])
        assert diff["omit_search_pp"] == pytest.approx([100 * 5 / 2392, 100 * 64 / 2392])
    assert summary["examples"] == [
        ["recovered", "1112-3", "1112-6", 41],
        ["recovered", "1116-2", "1116-10", 16],
        ["recovered", "1122-2", "1122-10", 19],
    ]
