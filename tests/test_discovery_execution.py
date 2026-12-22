"""Action-checked return-site evidence for future lab experiments only."""

from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from discovery import execution, lab, probes, program, prompts
from search import model
from tests.test_discovery_loop import fixture, generated, report
from tests.test_discovery_program import Sensors

TEXT = """def helper():
    return [0.0]*7
def act(obs):
    def nested():
        return helper()
    mem['n'] = mem.get('n', 0) + 1
    trace(2, 0)
    if mem['n'] == 1: return nested()
    if mem['n'] == 8: return [0.125]*7
    return (
        [0.25]*7
    )
"""


def test_marks_outer_returns_only_and_requires_the_entire_action_stream():
    program.inspect(TEXT)
    raw, allowed = execution.instrument(TEXT, 0)
    assert allowed == [8, 9, 10]
    env = Sensors()
    obs, _ = env.reset(1, {"reconfigure": True})
    with probes.worker(env.spec.id, raw) as worker:
        for _ in range(4):
            worker.observe(obs)
        actions = [[0] * 7, [0.25] * 7, [0.25] * 7]
        assert execution.decode(worker.finish(actions), allowed, 3) == [8, 10, 10]
        assert execution.decode(worker.finish(actions[:2]), allowed, 2) is None
        actions[-1][0] = 0.125
        assert execution.decode(worker.finish(actions), allowed, 3) is None
    assert execution.instrument("invalid source", 0) is None


@pytest.mark.parametrize(
    "event",
    [
        [0, 255, 7 / 32, 0, 0, 0, 0, 0],
        [1, 255, 8 / 32, 0, 0, 0, 0, 0],
        [0, 254, 8 / 32, 0, 0, 0, 0, 0],
        [0, 255, 8 / 32, 0, 1, 0, 0, 0],
        [0, 255, float("nan"), 0, 0, 0, 0, 0],
        [0, 255, 8 / 32],
    ],
)
def test_malformed_trace_is_never_used(event):
    assert execution.decode({"status": "matched", "events": [event]}, [8], 1) is None


def test_summary_uses_public_hand_data_and_cannot_reveal_hidden_info():
    hand = [[10, 1, 100, 80], [10, 1, 90, 77], [10, 1, 95, 44], [10, 1, 130, 42]]
    item = {
        "episode": {
            "actions": [[1] * 7, [-1] * 7, [-1] * 7],
            "milestones": {"secret": 99},
            "seed": 54321,
            "state_hashes": ["private"],
            "error_type": "CandidateExited",
            "policy_s": 10.214259,
        },
        "hand": hand,
    }
    out = execution.public(item, [8, 9, 10], [8, 10, 10])
    assert out["longest"] == [1, 2, 10, hand[1], hand[3]]
    assert out["by_line"] == [[10, 2], [8, 1]]
    assert out["unseen"] == [9]
    assert out["gap_mm_range"] == [42, 80]
    assert out["open_commands"] == 1 and out["close_commands"] == 2
    assert out["worker"] == "CandidateExited"
    assert out["policy_wall_s"] == 10.2
    for private in ("54321", "secret", "private", "milestones", "state_hashes"):
        assert private not in str(out)
    assert execution.public(item, [], None)["return_lines"] == "unavailable"
    item["episode"].update(error_type="private detail", policy_s=float("nan"))
    missing = execution.public(item, [], None)
    assert "worker" not in missing and "policy_wall_s" not in missing
    with pytest.raises(ValueError):
        execution.public(item, [8], [8, 9, 8])


def test_only_shown_local_sources_get_extra_feedback():
    spec = lab.Experiment(("peg", "kits"), seed=5, feedback="execution")
    rows = {}
    for _, slot in lab.schedule(spec):
        entry = fixture(slot)
        entry["execution"] = {"test": "execution of " + slot.name}
        entry["diagnostics"] = {"never": "do not show"}
        if slot.turn <= 2:
            assert execution.request(slot, rows) == prompts.request(slot, rows)
        else:
            req = execution.request(slot, rows)
            text = req["body"]["messages"][-1]["content"]
            assert "do not show" not in text and "Execution evidence" in text
            for name in rows:
                assert ("execution of " + name in text) == (name in req["shown"])
        rows[slot.name] = entry
    assert lab.describe(spec)["max_diagnostic_replays"] == spec.calls * 3
    assert lab.describe(lab.Experiment(("peg", "kits"), seed=5))["max_diagnostic_replays"] == 0
    with pytest.raises(ValueError):
        lab.Experiment(("peg", "kits"), seed=5, feedback="ground_truth")


def test_rejection_advice_does_not_change_source_or_spend_a_call():
    row = {
        "versions": [],
        "text": "import numpy as np\n" + TEXT,
        "problem": "line 1: use only functions or named assignments at module level",
    }
    execution.attach(SimpleNamespace(), row, False)
    assert "np is already provided" in row["execution"]["admission"]
    assert row["text"] == "import numpy as np\n" + TEXT and not row["versions"]


def test_select_diagnostic_layout_after_training_and_repeat_on_audit(tmp_path, monkeypatch):
    spec = lab.Experiment(("peg",), seed=2, mode="local", train=3, feedback="execution")
    _, slot = next(lab.schedule(spec))
    selected = []

    def observe(book, row, live):
        selected.append((live, execution.readings.choose(row)))

    def outcomes(programs, **_):
        trials = {name: report(n=3) for name in programs}
        trials[slot.name + ".2"][1]["result"] = "success"
        return trials, []

    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    monkeypatch.setattr(model, "propose", lambda _: generated())
    monkeypatch.setattr(execution, "attach", observe)
    book = SimpleNamespace(
        root=tmp_path, measure=outcomes, timer=SimpleNamespace(checkpoint=lambda: None)
    )
    manifest = lab.describe(spec)
    first = lab.proposal(slot, {}, book, manifest, True)
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("unwanted credential lookup"))
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unwanted new request"))
    assert first == lab.proposal(slot, {}, book, manifest, False)
    assert selected == [(True, 1), (False, 1)]


@pytest.mark.sim
@pytest.mark.parametrize("feedback", ["execution", "compare"])
def test_short_lab_search_confirms_real_actions_and_restarts_without_model(
    tmp_path, monkeypatch, feedback
):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def synthetic_reply(body):
        requests.append(body)
        return generated(f"""test_label = {len(requests)}
def act(obs):
    mem['s'] = mem.get('s',0)+1
    if mem['s']>2:
        raise ValueError("intentional fault to test prefix replay")
    trace(1, mem['s'])
    trace(2, mem['s'] * 2)
    return robot.gripper(robot.OPEN)
""")

    monkeypatch.setattr(model, "propose", synthetic_reply)
    spec = lab.Experiment(
        ("peg",),
        seed=8129,
        rounds=3,
        common=2,
        mode="local",
        train=1,
        validation=1,
        test=1,
        feedback=feedback,
    )
    root = lab.directory("instrument")
    report = lab.execute(root, spec, workers=1, limit=spec.calls)
    assert len(requests) == spec.calls
    assert all("Execution evidence" not in str(req) for req in requests[:2])
    assert '"by_line":[[8,2]]' in requests[2]["messages"][-1]["content"]
    assert '"kept_tags":[[2,2]]' in requests[2]["messages"][-1]["content"]
    assert '"trace_sites":[[6,1,' in requests[2]["messages"][-1]["content"]
    assert '"worker":"CandidateException"' in requests[2]["messages"][-1]["content"]
    assert report["diagnostics"]["replays"] == report["diagnostics"]["matched"] == 3
    assert all(
        r == {"success": 0, "fault": 1, "n": 1} for r in report["test_scores"]["peg"].values()
    )
    if feedback == "compare":
        assert len(requests) == 4
        assert report["paired"]["peg"]["neither"] == 1
        assert report["usage"]["execution"]["diagnostic_replays"] == 1
        assert report["usage"]["standard"]["diagnostic_replays"] == 0
        assert "Execution evidence" not in str(requests[3])
        assert "by_line" not in str(requests[3])
        assert (
            requests[2]["messages"][-1]["content"].split("\nExecution evidence")[0]
            == requests[3]["messages"][-1]["content"]
        )
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unwanted live call"))
    assert lab.execute(root, spec) == report
    assert lab.execute(root, spec, workers=1, limit=spec.calls) == report
    assert len(list((root / "returns").glob("*.json"))) == 3
