"""Cross-implementation tests on synthetic panels. No archived pilot outcome is required."""

import hashlib

import numpy as np
import pytest

from evaluator import sandbox
from search import program
from study import design, estimates
from wrist import analysis, check, detail, protocol


def test_restricted_retry_skips_rejected_attempt_then_retains_placement_writer():
    initial = dict.fromkeys(detail.PHASES, "v1")
    history = [{**initial, "path": [1], "writer": 1}, {"path": [], "writer": None}]
    retry = {
        "slot": 3,
        "parent": 2,
        "edit": {"anchor": 1, "allowed": "place"},
        "changed": ["place"],
    }
    placed = {**initial, "place": "v2"}
    path, writer = detail.inherit(history, retry, placed)
    assert path == [1, 3] and writer == 3
    history.append({**placed, "path": path, "writer": writer})
    later = {"slot": 4, "edit": {"anchor": 3, "allowed": "grasp"}, "changed": ["grasp"]}
    assert detail.inherit(history, later, {**placed, "grasp": "v3"}) == ([1, 3, 4], 3)
    with pytest.raises(ValueError, match="phase change"):
        detail.inherit(history, later, {**initial, "grasp": "v3"})
    later["edit"]["anchor"] = 2
    with pytest.raises(ValueError, match="anchor"):
        detail.inherit(history, later, placed)
    assert detail.inherit(history, {"slot": 4, "parent": 2}, placed) == ([4], 4)


def test_separation_uses_entire_prefix_and_checks_ordinary_request():
    row = {
        "slot": 1,
        "request": "r",
        "phase_request": "r",
        "added": False,
        "reply": "p",
        "decision": "d",
    }
    proposal = {**row, "slot": 2}
    b = [row, proposal]
    w = [row, {**proposal, "request": "new", "added": True}]
    assert detail.separate(b, w) == (2, "paragraph")
    assert detail.separate(b, b) == (None, "identical")
    for field in ("reply", "decision"):
        assert detail.separate(b, [{**row, field: "x"}, w[1]]) == (1, field)
    assert detail.separate(b, [row, {**w[1], "phase_request": "other"}]) == (2, "request")


def test_syntax_verifies_identity_without_running_proposed_source():
    content = "\n".join(f"def {name}(obs, mem, tick, cycle): return 1/0" for name in detail.PHASES)
    result = program.validate(content)
    row = {"identity": result.identity, "policy": sandbox.identifier(result.source)}
    assert detail.syntax(result.source, row) == {k: v["hash"] for k, v in result.phases.items()}
    row["identity"] = hashlib.sha256(result.source).hexdigest()
    with pytest.raises(ValueError, match="identity"):
        detail.syntax(result.source, row)


def test_recompute_every_contrast_on_asymmetric_panels(monkeypatch):
    plan = protocol.schedule()
    panels = plan["panels"][check.TASK]
    rng = np.random.default_rng(576)
    data = {"manifest": {"identity": {"plan": plan}}, "validation": {}, "test": {}}
    raw, val, methods = {}, {}, {}
    for arm in check.ARMS:
        raw[arm] = rng.binomial(1, 0.1, size=(40, 45))
        val[arm] = rng.binomial(1, 0.34, size=(40, 2, 20))
        wins = raw[arm].sum(axis=1)
        methods[arm] = {
            "runs": 40,
            "assigned": 1800,
            "wins": wins.sum(),
            "any": (wins >= 1).sum(),
            "five": (wins >= 5).sum(),
        }

    def panel(stage, values, n):
        return {
            "checkpoint": n,
            "wins": sum(values),
            "trials": [
                {"scene": scene, "outcome": "success" if win else "truncated"}
                for scene, win in zip(panels[stage], values, strict=True)
            ],
        }

    for job in design.jobs(plan):
        arm, rep = job.condition, job.repetition - 1
        data["test"][job.key] = panel("test", raw[arm][rep], 10)
        data["validation"][job.key] = {
            "selected": {"checkpoint": 10},
            "curve": [
                panel("validation", values, n)
                for values, n in zip(val[arm][rep], plan["checkpoints"], strict=True)
            ],
        }
    monkeypatch.setattr(design, "BOOTSTRAP", 123)
    lock = {"plan": plan, "bootstrap_draws": 123, "bootstrap_seed": protocol.BOOT_SEED}
    report = {"methods": methods, "contrasts": analysis.estimate(data)}
    check.inference(lock, raw, val, report)
    report["contrasts"]["wrist-phase"]["auc"]["crossed_95_pp"][0] += 0.001
    with pytest.raises(ValueError, match="crossed bootstrap"):
        check.inference(lock, raw, val, report)


def test_constant_pair_is_bounded_even_when_bootstrap_collapses():
    draws = np.ones((100, 4), dtype=int)
    contrast = np.full(4, 25.0)
    report = estimates.estimate(contrast, draws)
    check.check_estimate(report, contrast, draws, None)
    report["paired_95_pp"] = [25.0, 25.0]
    with pytest.raises(ValueError, match="Student interval"):
        check.check_estimate(report, contrast, draws, None)


def test_missing_trial_cannot_change_selection_tie_break():
    job = "k"
    points = [5, 10]
    plan = {"checkpoints": points, "slots": 10}
    panels = {"validation": [30, 31], "test": [40, 41], "search": list(range(8))}
    values = [
        {
            "slot": str(i),
            "policy": f"id{i}",
            "status": "evaluated",
            "wins": "0",
            "selected": str(i == 2),
            "input": "1",
            "output": "2",
        }
        for i in range(1, 11)
    ]
    curve = [
        {
            "checkpoint": str(p),
            "slot": str(i),
            "charged": str(p * 8),
            "search_wins": "0",
            "validation_wins": "0",
            "tokens": str(p * 3),
            "selected": str(i == 2),
        }
        for i, p in enumerate(points, 1)
    ]
    rows = [
        {
            "slot": str(i),
            "checkpoint": str(5 * i),
            "scene": str(s),
            "steps": "0",
            "outcome": "interrupted",
        }
        for i in (1, 2)
        for s in (30, 31)
    ]
    rows[0]["outcome"] = "policy_error"
    rows[-1]["outcome"] = "invalid_action"
    tests = [{"slot": "2", "scene": str(s), "outcome": "success", "steps": "50"} for s in (40, 41)]
    run = {
        "validation": "0",
        "checkpoint": "10",
        "slot": "2",
        "policy": "id2",
        "wins": "2",
        "assigned": "2",
    }
    frozen = {"slot": 2, "checkpoint": 10, "policy": "id2"}
    tables = {
        "runs": {job: [run]},
        "slots": {job: values},
        "checkpoints": {job: curve},
        "validation": {job: rows},
        "trials": {job: tests},
    }
    assert check.assess(job, tables, panels, plan, frozen)[0] == [1, 1]
    tests.reverse()
    with pytest.raises(ValueError, match="scene order"):
        check.assess(job, tables, panels, plan, frozen)
    tests.reverse()
    rows[-1]["outcome"] = "interrupted"
    with pytest.raises(ValueError, match="committed choice"):
        check.assess(job, tables, panels, plan, frozen)


def test_unrestricted_edit_can_have_an_anchor_and_change_several_functions():
    from types import SimpleNamespace

    initial = dict.fromkeys(detail.PHASES, "v1")
    history = [{**initial, "path": [1], "writer": 1, "added": False}]
    edit = {"slot": 2, "edit": {"anchor": 1, "allowed": None}, "changed": ["grasp", "place"]}
    updated = {**initial, "grasp": "g2", "place": "p2"}
    path, writer = detail.inherit(history, edit, updated)
    assert (path, writer) == ([1, 2], 2)
    with pytest.raises(ValueError, match="phase change"):
        detail.inherit(history, {**edit, "changed": ["grasp"]}, updated)
    with pytest.raises(ValueError, match="phase change"):
        detail.inherit(history, {**edit, "edit": {"anchor": 1, "allowed": "place"}}, updated)
    early = {**edit, "changed": ["grasp"]}
    assert detail.inherit(history, early, {**initial, "grasp": "g2"}) == ([1, 2], 1)
    job = SimpleNamespace(key="j", condition="wrist", repetition=1)
    history.append({**updated, "path": path, "writer": writer, "added": False})
    source = {"operation": "mutate", "anchor": "1", "allowed": "", "policy": "p"}
    receipt = {"slot": 2, "wins": 0, "policy": "p"}
    record = detail.path_row(job, receipt, history, {("j", 2): source})
    assert record["author"] == "rewrite" and not record["exposed"]
