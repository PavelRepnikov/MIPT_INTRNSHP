"""No provider, no real candidate, no key. Exercise successive stages and a lost reply."""

from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from discovery import collect, fields, lab, sensors
from intent import messages, plan, study
from lessons import journal, tokens
from search import logs, model
from tests.test_discovery_loop import generated
from tests.test_lesson_integration import synthetic_submit


def test_new_panels_and_balanced_slots():
    design = plan.design()
    assert design == plan.design()
    ledger = design["ledger"]
    assert len(ledger) == len(set(ledger)) == 60
    assert design["search"]["max_rollouts"] == {"training": 1080, "validation": 2880, "test": 1536}
    for batch in design["order"]:
        assert len(batch) == 20
        assert {n for n in batch[:4]} == {
            "peg-prefix-01",
            "peg-prefix-02",
            "assembly-prefix-01",
            "assembly-prefix-02",
        }
        for task in plan.SPEC.tasks:
            for arm in plan.SPEC.arms:
                assert sum(n.startswith(f"{task}-{arm}") for n in batch[4::2]) == 2
    for _, s in lab.schedule(plan.SPEC):
        assert not s.peers()
        assert all(n.split("-")[1] in (s.arm, "prefix") for n in s.history())
    for i, record in enumerate(logs.read(plan.SOURCE)["repeats"]):
        values = record["views"]["text"]
        assert design["source_reports"][i]["digest"] == logs.digest(values["report"])
        assert all(
            k not in values["report"]
            for k in (
                "layout_hash",
                "milestones",
                "peg-prefix",
                "assembly-",
                "kits-transfer",
                '"seed":',
                '"test_scores"',
            )
        )


def synthetic(tmp_path, monkeypatch):
    root, receipts = tmp_path / "raw", tmp_path / "receipts"
    lock = {"design": plan.design()}
    calls = []

    def answer(body):
        name = lock["design"]["ledger"][len(calls)].split("/")[-1]
        calls.append(name)
        if len(calls) == 1:
            raise OSError("fake failure")
        if len(calls) == 5:
            return generated(
                "# EXPECT: arm_steps up 1\ndef act(obs):return [0.1 if V==1 else 0.0]*7\n"
            )
        if name.endswith("prefix-02"):
            return generated("def act(obs):return [0]*7\n")
        return None

    monkeypatch.setattr(plan, "ROOT", root)
    monkeypatch.setattr(plan, "RECEIPTS", receipts)
    monkeypatch.setattr(plan, "verify", lambda **kw: lock)
    monkeypatch.setattr(plan, "history", lambda phase: None)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    monkeypatch.setattr(model, "propose", answer)
    monkeypatch.setattr(collect.Book, "_submit", synthetic_submit)
    monkeypatch.setattr(collect, "reset", lambda *_: None)
    monkeypatch.setattr(collect, "inspect", lambda packet, *_: sensors.public(packet["result"]))
    monkeypatch.setattr(fields, "attach", lambda *_: None)
    if not tokens.PATH.exists() or not has_tokenizer():
        monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))
        monkeypatch.setattr(
            messages,
            "source_view",
            lambda i, reports: reports["repeats"][i - 1]["views"]["text"]["report"],
        )
        monkeypatch.setattr(messages, "blocks", lambda rows: {"record": "one\n", "audit": "two\n"})
    return root, calls


def has_tokenizer():
    try:
        import tokenizers

        return tokenizers.__version__ == tokens.VERSION
    except ImportError:
        return False


def test_audit_cannot_generate_or_skip_the_fork(monkeypatch, tmp_path):
    root, calls = synthetic(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="budget"):
        study.execute(root, workers=1, through="fork", limit=59)
    with pytest.raises(ValueError, match="no billing"):
        study.execute(root, through="fork", limit=60)
    with pytest.raises(ValueError, match="budget"):
        study.execute(root, workers=1, through="validation", limit=60)
    with pytest.raises((FileNotFoundError, ValueError)):
        study.execute(root, workers=1, through="test")
    with pytest.raises(ValueError, match="no live"):
        study.propose(
            SimpleNamespace(history=list),
            {},
            None,
            None,
            True,
            gate=None,
            source="",
            spending=False,
        )
    assert not calls


def test_charged_loss_then_matched_search_and_elections(tmp_path, monkeypatch):
    root, calls = synthetic(tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="without resending"):
        study.execute(root, workers=1, through="fork", limit=60)
    assert len(calls) == 1
    run = study.execute(root, workers=1, through="fork", limit=60)
    assert len(calls) == run["usage"]["reservations"] == 60
    assert run["usage"]["replies"] == 7
    assert not list(root.glob("search/repeat-*/validation"))
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("provider call"))
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("provider key"))
    assert run == study.seal(root, "fork")
    with pytest.raises(ValueError, match="already published"):
        study.execute(root, workers=1, through="fork", limit=60)
    base = journal.folder(root, 1)
    item = journal.proposals(base, "peg")[calls[4]]
    assert item["audit"]["expect"]["verdict"] == "met"
    assert item["audit"]["expect"]["n"] == 6
    val = study.execute(root, workers=1, through="validation")
    assert val == study.seal(root, "validation")
    assert not list(root.glob("search/repeat-*/test"))
    choices = plan.RECEIPTS / "choices.json"
    assert len(logs.read(choices)["choices"]) == 12
    before = choices.read_bytes()
    logs.write(choices, {"choices": []})
    with pytest.raises(ValueError, match="same earlier"):
        study.execute(root, workers=1)
    choices.write_bytes(before)
    final = study.execute(root, workers=1)
    assert study.seal(root, "test") == study.execute(root) == final
    assert abs(final["paired"]["mean"]["mean_pp"]) == round(100 / (128 * 6), 6)
    assert all(
        r["version"].endswith("prefix-02.0")
        for r in logs.read(choices)["choices"]
        if r["repeat"] > 1
    )
    ask = base / "requests" / calls[4] / "request.json"
    logs.write(ask, {**logs.read(ask), "input_estimate": 0})
    with pytest.raises(ValueError, match="reconstructed"):
        study.execute(root)
