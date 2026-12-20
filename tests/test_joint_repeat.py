"""Independent reruns reuse a prompt block without changing the registered searches."""

import copy

import pytest

from evaluator import sandbox
from joint import design, evolution, repeat
from joint.pace import design as pace
from joint.policy import START, controller
from joint.route import design as route
from search import logs, model


def test_exploratory_run_cannot_write_into_diagnostic_records():
    with pytest.raises(ValueError, match="separate exploration directory"):
        repeat.fresh(1, 21, repeat.once.ROOT / "nested", 1)


def test_new_draw_keeps_the_proposals_and_excludes_all_panels():
    plan = logs.read(design.LOCK)["plan"]
    original = repeat.group_input(2)
    fresh = repeat.group_input(2, 11081)
    assert fresh == repeat.group_input(2, 11081)
    assert original["strategies"] == fresh["strategies"]
    assert original["plan"]["groups"] == [plan["groups"][1]]
    new = design.panels(fresh["plan"], "search")
    assert len(new) == 48
    for stage in design.STAGES:
        assert set(new).isdisjoint(design.panels(plan, stage))
    assert set(new).isdisjoint(design.panels(route.panels(plan), "search"))
    for stage in pace.STAGES:
        assert set(new).isdisjoint(design.panels(logs.read(pace.LOCK)["plan"], stage))


def test_refuse_an_unrelated_or_official_output(tmp_path):
    with pytest.raises(ValueError, match="separate"):
        repeat.fresh(1, 11, design.ROOT, 1)
    (tmp_path / "keep.txt").write_text("mine")
    with pytest.raises(ValueError, match="empty"):
        repeat.fresh(1, 11, tmp_path, 1)


def test_export_requires_selected_program_and_preserves_existing_file(tmp_path):
    raw = controller(START)
    choice = {
        "recipe": vars(START),
        "policy": sandbox.identifier(raw),
        "starts": 32,
        "slot": 4,
        "wins": 5,
    }
    result = {"methods": {"joint": {"choice": choice}}}
    repeat.export(tmp_path, result)
    name = tmp_path / "joint.py"
    assert name.read_bytes() == raw
    name.write_bytes(b"edited")
    with pytest.raises(ValueError, match="existing"):
        repeat.export(tmp_path, result)
    assert name.read_bytes() == b"edited"
    choice["policy"] = "other"
    with pytest.raises(ValueError, match="winner"):
        repeat.export(tmp_path, result)


@pytest.mark.sim
def test_short_real_repeat_and_audit_have_no_model_access(tmp_path, monkeypatch):
    # Exercise the actual executor on old development layouts. The regular unit
    # tests cover the full 19-position schedule and its common founder policy.
    inputs = repeat.group_input(1, 31)
    inputs["plan"]["groups"][0].update(screen=[20], validate=[37])
    monkeypatch.setattr(repeat, "group_input", lambda *_: copy.deepcopy(inputs))
    monkeypatch.setattr(evolution, "SLOTS", 1)
    monkeypatch.setattr(evolution, "FINALISTS", 1)
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unexpected new request"))
    root = tmp_path / "trial"
    result = repeat.fresh(1, 31, root, 1)
    assert result["assignments"] == 6 and result["executions"] == 2
    assert len(list((root / "programs").glob("*.py"))) == 3
    assert repeat.fresh(1, 31, root, 0, audit=True) == result
    assert repeat.fresh(1, 31, root, 1) == result
