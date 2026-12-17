from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pytest

from evaluator import simulator as sim
from recovery import collect, feedback, panels
from recovery import protocol as p
from search import evaluation, logs, model, program
from search.repair import rules
from study import searches
from study.ledger import Journal


@pytest.fixture
def source():
    return (p.PROJECT / "quartet/videos/wrist.py.txt").read_bytes()


def flags(default=True, square=False):
    return {"peg": True, "face": True, "target": default, "square": square}


def examples():
    trials = []
    for i in range(8):
        outcome = "policy_error" if i == 0 else "truncated"
        fb = {
            "steps": 5,
            "outcome": outcome,
            "events": {},
            "diagnosis": {"reached": [], "first": None, "reason": outcome},
        }
        if i == 0:
            fb["fault"] = {"exception": "KeyError", "line": 146}
        trials.append(
            {"seed": 13579101 + i, "feedback": fb, "reset": "do_not_send", "private": "sentinel"}
        )
    return trials, {r["seed"]: flags(i != 0) for i, r in enumerate(trials)}


def test_schedule_and_prior_separation():
    plan = p.schedule()
    assert p.schedule() == plan
    assert Counter(plan["instructions"]) == dict.fromkeys(p.IDEAS, 200)
    assert all(set(plan["instructions"][i : i + 3]) == set(p.IDEAS) for i in range(0, 600, 3))
    assert len(set(plan["survey"] + plan["test"])) == 256
    assert set(plan["survey"] + plan["test"]).isdisjoint(p.excluded())
    assert sorted(plan["priority"]) == list(range(1, 601))
    for key, arms in (("prompt_order", p.ARMS), ("test_order", p.OPTIONS)):
        assert len(plan[key]) == 72 and all(sorted(order) == sorted(arms) for order in plan[key])
    for n in range(73):
        b = p.budget(plan, n)
        assert b["positions"] == 128 + 600 * 8 + 24 * n + 4 * n * b["held_out"] <= 19776
        assert b["calls"] == 600 + 3 * n <= 816
        assert 45 <= b["held_out"] <= 128 if n else b["held_out"] == 0
    assert p.budget(p.schedule(demo=True), 1)["calls"] == 0
    with pytest.raises(ValueError):
        p.budget(plan, 73)


def test_disjoint_panels_use_only_availability():
    readings = {i: flags(i < 20, 20 <= i < 28) for i in range(36)}
    views, order = panels.choose(readings, 600)
    assert len({s for panel in views for s in panel}) == 32
    assert Counter(order) == dict.fromkeys(range(4), 150)
    assert all(len(set(order[i : i + 3])) == 1 for i in range(0, 600, 3))
    for panel in views:
        assert sum(readings[i]["target"] for i in panel) == 4
        assert sum(readings[i]["square"] for i in panel) == 2
    fallback, _ = panels.choose({i: flags(i < 4) for i in range(8)}, 6)
    assert set(fallback[0]) == set(range(8))
    with pytest.raises(ValueError, match="coverage"):
        panels.choose({i: flags() for i in range(128)}, 6)


def test_prompt_only_changes_the_declared_information(source):
    trials, public = examples()
    original = deepcopy(trials)
    requests = feedback.requests(trials, source, public)
    assert trials == original
    parent = {"trials": trials, "successes": 0, "status": "evaluated", "diagnostic": ""}
    base = model.request(
        sim.PEG,
        4096,
        parent=parent,
        content=program.definitions(source).decode(),
        edit={"allowed": None, "evidence": rules.review(trials)},
        **feedback.OPTIONS,
    )
    assert requests["usual"] == base
    for arm, body in requests.items():
        assert body["messages"][0] == base["messages"][0]
        assert body["max_tokens"] == 4096
        txt = body["messages"][1]["content"]
        assert all(t not in txt for t in ("1357910", "do_not_send", "sentinel", "layout_hash"))
        assert ('"exception":"KeyError","line":146' in txt) == (arm != "masked")
        assert (feedback.HEADER in txt) == (arm == "context")
        assert '"outcome":"policy_error"' in txt
    usual = base["messages"][1]["content"]
    context = requests["context"]["messages"][1]["content"]
    assert context.startswith(usual + "\n\n" + feedback.HEADER)
    assert '"target":false' in context[len(usual) :]
    assert (
        feedback.contexts(trials, source, public)[0]["fault"]["expression"]
        == "target = mem['target']"
    )
    assert requests["masked"]["messages"][1]["content"] == usual.replace(
        ',"fault":{"exception":"KeyError","line":146}', ""
    )
    hashes = logs.read(p.PROJECT / "quartet/registration.json")["prompts"][sim.PEG][
        "initial_request_sha256"
    ]
    assert hashes == [logs.digest(feedback.initial(i)) for i in p.IDEAS]


def test_refuse_untrusted_diagnostics(source):
    trials, public = examples()
    assert not feedback.eligible(trials[:7], source)
    trials[1]["feedback"]["layout_hash"] = "sentinel"
    with pytest.raises(ValueError, match="feedback boundary"):
        feedback.requests(trials, source, public)
    del trials[1]["feedback"]["layout_hash"]
    trials[0]["feedback"]["fault"]["message"] = "candidate-supplied string"
    with pytest.raises(ValueError, match="feedback boundary"):
        feedback.requests(trials, source, public)
    del trials[0]["feedback"]["fault"]["message"]
    public[trials[0]["seed"]]["private"] = True
    with pytest.raises(ValueError, match="public availability"):
        feedback.requests(trials, source, public)
    for line in (None, False, -1, 0, 1234567):
        trials[0]["feedback"]["fault"]["line"] = line
        assert not feedback.eligible(trials, source)


def test_rejected_slots_stay_charged_and_do_not_create_programs(source):
    reply = {"source": program.definitions(source).decode(), "finish_reason": "stop"}
    seen = set()
    assert collect.validate(reply, None, seen)[0] == "accepted"
    assert collect.validate(reply, None, seen)[0] == "duplicate"
    assert collect.validate(reply, source, None)[0] == "unchanged"
    assert collect.validate(dict(reply, finish_reason="length"), None, set())[0] == "invalid"
    assert collect.validate(dict(reply, source="pass"), None, set())[0] == "invalid"
    assert collect.validate(None, None, set())[0] == "interrupted"


@pytest.mark.parametrize("failure", evaluation.ERRORS)
def test_adoption_keeps_every_success_and_requires_fewer_errors(failure):
    old = ["success", failure, failure] + ["truncated"] * 5
    assert feedback.gate(old, old) == "no_reduction"
    assert feedback.gate(old, old[:7]) == "unavailable"
    assert feedback.gate(old, ["truncated", "success", "success"] + old[3:]) == "lost_success"
    assert feedback.gate(old, ["success", "truncated"] + old[2:]) == "adopt"


def test_recovery_of_uncertain_charge_never_reissues(tmp_path, monkeypatch):
    attempted = []

    def stop(body):
        attempted.append(body)
        raise TimeoutError("no response")

    monkeypatch.setattr(model, "propose", stop)
    path = tmp_path / "replies"

    def run():
        journal = Journal(path, {"stage": "test"})
        return searches._reply(
            journal,
            SimpleNamespace(max_tokens=4096),
            path / "slot",
            {"body": "stub"},
            "sha",
            10,
            None,
            searches.live_reply,
        )

    with pytest.raises(RuntimeError, match="Provider failure"):
        run()
    assert run() == run() == ("live", None)
    assert attempted == ["stub"]


def test_payments_require_live_flag(tmp_path):
    with pytest.raises(ValueError, match="paid access"):
        collect.run("parents")
    with pytest.raises(ValueError, match="paid access"):
        collect.run("repairs", live=True, demo_root=tmp_path)
    with pytest.raises(ValueError, match="paid access"):
        collect.run("test", live=True)
    with pytest.raises(ValueError, match="paid access"):
        collect.run("parents", live=True, audit=True)
