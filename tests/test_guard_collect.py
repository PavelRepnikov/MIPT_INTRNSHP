import json
from types import SimpleNamespace

import pytest

from evaluator import sandbox
from guard import branch, collect, planning, requests
from guard import protocol as d
from guard.scoring import GAP
from search import logs, program
from study.ledger import Journal


def inputs():
    source = d.parents(True)[1]
    trials = []
    flags = {}
    for i, scene in enumerate([d.FIXTURE_WIN, *d.FIXTURES]):
        f = {
            "steps": 82,
            "outcome": "success" if i == 0 else "truncated",
            "events": {},
            "diagnosis": {"reached": [], "first": None, "reason": "unknown"},
        }
        if i in (4, 7):
            f.update(outcome="policy_error", fault={"exception": "KeyError", "line": 151})
        trials.append({"seed": scene, "feedback": f, "private": "SENTINEL", "reset": "HIDDEN"})
        flags[scene] = {"peg": True, "face": True, "target": i <= 2, "square": 2 <= i <= 5}
    return source, trials, flags


def test_error_needs_public_line_and_missing_target_and_the_nominated_win():
    src, t, flags = inputs()

    def why():
        return requests.eligibility(t, src, flags, d.FIXTURE_WIN)

    assert why() == "eligible"
    flags[t[4]["seed"]]["target"] = True
    flags[t[7]["seed"]]["target"] = True
    assert why() == "no_qualifying_error"
    flags[t[7]["seed"]]["target"] = False
    t[7]["feedback"]["fault"]["line"] = -1
    assert why() == "no_qualifying_error"
    t[0]["feedback"]["outcome"] = "truncated"
    t[1]["feedback"]["outcome"] = "success"
    assert why() == "win_not_reproduced"
    t.pop()
    assert why() == "incomplete"


def test_matched_proposals_differ_only_in_scope():
    source, trials, readings = inputs()
    values = requests.bodies(trials, source, readings)
    for arm, body in values.items():
        assert body["model"] == "deepseek-flash" and body["temperature"] == 0.5
        assert body["max_tokens"] == 4096 and body["thinking"] == {"type": "disabled"}
        text = json.dumps(body)
        assert all(x not in text for x in ["SENTINEL", "HIDDEN", *(str(t["seed"]) for t in trials)])
        assert len(text.encode()) <= 65536
        user = body["messages"][-1]
        assert "Return exactly one full function" in user["content"]
        assert "target = mem['target0']" in user["content"]
        assert user["content"].endswith(requests.SCOPE[arm])
        user["content"] = user["content"].removesuffix(requests.SCOPE[arm])
    assert values["open"] == values["focused"]


@pytest.mark.parametrize("change", ["private", "fault"])
def test_prompt_rejects_nonpublic_details(change):
    source, trials, readings = inputs()
    data = trials[4]["feedback"]
    if change == "private":
        data["ground_truth_position"] = [1, 2, 3]
    else:
        data["fault"]["message"] = "example"
    with pytest.raises(ValueError, match="public feedback"):
        requests.bodies(trials, source, readings)


def test_partial_or_invalid_response_cannot_supply_a_guard():
    source = d.parents(True)[1]
    current = branch.definition(program.validate(program.definitions(source).decode()))
    assert collect.validate(source, None)[0] == "interrupted"
    assert collect.validate(source, {"finish_reason": "length"})[0] == "invalid"
    assert collect.validate(source, {"finish_reason": "stop", "source": "pass"})[0] == "invalid"
    assert (
        collect.validate(source, {"finish_reason": "stop", "source": current.decode()})[0]
        == "unchanged"
    )
    assert collect.observed(["success"], "one") == ["success", GAP] + ["unavailable"] * 6
    assert collect.observed([], None) == ["unavailable"] * 8
    with pytest.raises(ValueError, match="fixture boundary"):
        collect.fixture(SimpleNamespace(demo=False), {})


def test_live_switch_and_rehearsal_separation():
    for stage in d.STAGES:
        with pytest.raises(ValueError, match="explicit live"):
            collect.run(stage, live=stage != "repairs")
    with pytest.raises(ValueError, match="explicit live"):
        collect.run("repairs", demo_root="x", live=True)
    with pytest.raises(ValueError, match="explicit live"):
        collect.run("repairs", audit=True, live=True)
    with pytest.raises(ValueError, match="rehearsal pause"):
        collect.run("repairs", live=True, stop=1)


def test_rehearsal_decisions_resume_without_giving_extra_attempts(tmp_path, monkeypatch):
    parent, trials, readings = inputs()
    identity = {"plan": d.schedule(None, demo=True)}
    survey = {
        "order": [1],
        "panels": [list(readings)],
        "assignments": [0],
        "measurements": [{"seed": s, "available": flags} for s, flags in readings.items()],
    }
    history = {"survey": survey}

    def fake_trials(self, job, source):
        if source == parent:
            return trials
        return [
            {**t, "feedback": {**t["feedback"], "outcome": "success" if i == 0 else "truncated"}}
            for i, t in enumerate(trials)
        ]

    monkeypatch.setattr(collect.Search, "trial_batch", fake_trials)
    monkeypatch.setattr(collect.panels, "copy_starts", lambda *_: None)

    def stage(name, pause=None):
        journal = Journal(tmp_path / name, "previous")
        search = collect.Search(tmp_path, identity, journal, None, pause, history)
        result = search.run()
        if result is not None:
            journal.finish(result)
        return result

    history["parents"] = stage("parents")
    assert history["parents"]["selected"] == [1]
    assert stage("repairs", 1) is None
    result = stage("repairs")
    assert result == stage("repairs")
    assert result["status"] == {"accepted": 4, "unchanged": 2, "invalid": 2}
    assert result["decisions"][0]["choices"] == dict.fromkeys(planning.RULES, 1)
    assert len(result["calls"]) == 8 and result["usage"]["slots"] == 8
    assignment = result["assignments"][0]
    assert len(assignment["programs"]) == 3
    assert assignment["entries"]["post"] == assignment["entries"]["focused"]
    for row in assignment["programs"]:
        stage_name = "parents" if row["source"] == "parent" else "repairs"
        folder = tmp_path / stage_name / collect.prior.key(1, row["source"])
        assert sandbox.identifier((folder / "program.py").read_bytes()) == row["policy"]
        assert logs.read(folder / "decision.json")["policy"] == row["policy"]
