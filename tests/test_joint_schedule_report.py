"""Independent recount of the extra first-image trials on the same starts."""

import pytest

from joint import check, view
from search import logs


def test_second_panel_cannot_substitute_another_parent_frame_or_pickup(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "HERE", tmp_path)
    root = tmp_path / "aperture"
    folder = root / "schedule"
    folder.mkdir(parents=True)
    (tmp_path / "pace").mkdir()
    first = {"policy": "a", "fit": {"window": 0, "rule": 2}}
    repeated = {"policy": "b", "fit": {"window": 2, "rule": 2}}
    selection = {"data": {"screen": [{}, {}, repeated, {}, {}, first], "choice": repeated}}
    logs.write(root / "selection.json", selection)
    original = {"plan": {"assessment": [31]}}
    timing = {"plan": {"assessment": [34, 41]}}
    logs.write(root / "registration.json", original)
    logs.write(tmp_path / "pace/registration.json", timing)
    ref = {"policy": "b", "starts": 1, "errors": 0, "wins": 1, "outcomes": "W"}
    old = {"data": {"eligible": [31], "policies": {"selected": ref}}, "layouts": {"31": "one"}}
    new = {"data": {"policies": {"parent": {**ref, "outcomes": "-W"}}}, "layouts": {"41": "two"}}
    logs.write(root / "assessment.json", old)
    logs.write(tmp_path / "pace/assessment.json", new)
    lock = {
        "opening_selection": logs.digest(selection),
        "original_test": logs.digest(old),
        "timing_design": logs.digest(timing),
        "first": "a",
        "repeated": "b",
        "inputs": {},
    }
    logs.write(folder / "registration.json", lock)
    cases = {
        "original": {"31": {"reset": ["a", "b"], "prefix": "p"}},
        "independent": {"41": {"reset": ["c", "d"], "prefix": "q"}},
    }
    pair = {
        "multi": ref,
        "single": {**ref, "policy": "a", "wins": 0, "outcomes": "-", "win_steps": 0},
        "pickup_mismatches": [],
        "first_aim_mm": [None],
        "paired": {"n": 1, "delta": 1, "gains": 1, "losses": 0, "by_group": [1]},
    }
    panels = {"original": {**pair, "layout": [1]}, "independent": {**pair, "layout": [2]}}
    trial = {
        "previous": logs.digest([logs.digest(lock), logs.digest(new)]),
        "data": {"panels": panels, "cases": cases},
        "assignments": 2,
        "executions": 2,
        "calls": {},
        "layouts": {"31": "one", "41": "two"},
        "commands": 200,
        "interruptions": 0,
        "rounded_resets": 0,
        "worker_episode_seconds": 1.0,
        "timing": {"active_s": 1.0, "partial": False},
        "errors": 0,
    }
    logs.write(folder / "assessment.json", trial)
    frames = {31: ("a", "b"), 41: ("c", "d")}
    parent = {(31, "b"): "p", (41, "b"): "q"}

    def recorded(*args, frames, pickups):
        frames.update({31: ("a", "b"), 41: ("c", "d")})
        pickups.update({(31, "a"): "p", (41, "a"): "q"})
        return {(31, "a"): ("-", 100), (41, "a"): ("-", 100)}

    monkeypatch.setattr(check, "records", recorded)
    check.schedule_check(False)
    check.schedule_check(True, frames, parent)
    for blend, prefix in (
        ({**frames, 41: ("a", "b")}, parent),
        (frames, {**parent, (41, "b"): "p"}),
    ):
        with pytest.raises(ValueError, match="matched original"):
            check.schedule_check(True, blend, prefix)
    films = {"aperture": logs.digest(old), "pace": logs.digest(new)}
    camera = {"rays": [{"layout": 1, "repaired": "W"}]}
    assert view.schedule(folder, films, camera)["cost"][0]["executions"] == 2
    with pytest.raises(ValueError, match="first image study"):
        view.schedule(folder, films, {"rays": [{"layout": 2, "repaired": "W"}]})
    panels["independent"]["layout"] = [1]
    logs.write(folder / "assessment.json", trial)
    with pytest.raises(ValueError, match="matched programs"):
        check.schedule_check(False)
