"""Verify the frozen sample, paired prompt, endpoint and interruptions without an API."""

from copy import deepcopy

import pytest

from benchmarks import deepseek
from discovery import collect, sensors
from lessons import tokens
from retention import archive, credit, messages, plan, study
from search import logs, model
from tests.test_discovery_loop import generated
from tests.test_lesson_integration import synthetic_submit


def material():
    source = logs.read(archive.FILE)
    return {c["case"]: c for c in source["cases"]}, plan.allocation(source["cases"])


def test_archive_and_balanced_design():
    source, screen = archive.screen()
    assert source == logs.read(archive.FILE)
    assert archive.csv_bytes(screen) == archive.SCREEN.read_bytes()
    assert len(screen) == 142
    assert sum(x["new_version"] for x in screen) == 17
    assert sum(x["new_source"] for x in screen) == 15
    assert len({c["cards"]["hold"]["policy"] for c in source["cases"]}) == 5
    design = plan.design()
    assert design["max_assignments"] == {"fork": 1200, "validation": 3200, "test": 5120}
    assert len(set(design["ledger"])) == 60
    units = design["units"]
    seeds = [x for u in units.values() for g in u["panels"].values() for x in g]
    assert len(seeds) == len(set(seeds)) == 1500
    assert not plan.blocked().intersection(seeds)
    for k in range(1, 6):
        x, y = (units[plan.name(k, i)] for i in (1, 2))
        assert x["anchors"]["hold"] == y["anchors"]["recent"]
        for a, b in zip(x["pairs"], y["pairs"], strict=True):
            assert a["names"]["hold"] == b["names"]["recent"]
            assert (a["names"]["hold"] == a["send"][0]) != (b["names"]["hold"] == b["send"][0])
    for i in (1, 2):
        pegs = [u for u in units.values() if u["repeat"] == i and u["task"] == "peg"]
        assert sum(u["anchors"]["hold"] == "A" for u in pegs) == 2
        for t in range(3):
            assert (
                sum(u["pairs"][t]["names"]["hold"] == u["pairs"][t]["send"][0] for u in pegs) == 2
            )


def fill(row, n=0, fault=False):
    for v in row["versions"]:
        v["train"] = [
            {
                "result": "policy_timeout" if fault else "truncated",
                "steps": 40,
                "secret": "hidden State!",
            }
            for _ in range(6)
        ]
        v["signals"] = [
            {"close": 0, "rise": 3, "hold": 4 if i < n else None, "flag": None} for i in range(6)
        ]
        v["difference"] = []
    return row


def test_public_pair_and_reversal(monkeypatch):
    cases, units = material()
    unit = units[plan.name(2, 1)]
    a, b = unit["anchors"]["recent"], unit["anchors"]["hold"]
    rows = credit.anchors(cases, unit)
    fill(rows[a], 5)
    fill(rows[b], 1)
    assert credit.recommend(rows) == {"recent": a + ".1", "hold": b + ".0"}
    monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))
    slots = unit["pairs"][0]
    requests = messages.pair(unit, slots, rows, cases[3])
    x, y = (requests[slots["names"][k]] for k in plan.ARMS)
    assert x["leader"] != y["leader"] and x["context"] == y["context"]
    bodies = []
    for req in (x, y):
        body = deepcopy(req["body"])
        msg = body["messages"][1]
        assert msg["content"].endswith(messages.LABEL + req["leader"])
        msg["content"] = msg["content"].removesuffix(req["leader"])
        assert "hidden State!" not in msg["content"]
        assert {"A", "B", "X"} <= set(req["shown"])
        assert all(row["text"] in msg["content"] for row in rows.values())
        assert not any(str(n) in msg["content"] for g in unit["panels"].values() for n in g)
        bodies.append(body)
    assert bodies[0] == bodies[1]
    for label, arm in zip("CD", plan.ARMS, strict=True):
        row = deepcopy(rows[b])
        row.update(
            name=label, turn=1, arm=arm, reports={"parent": "", "skill": ""}, parent=b + ".0"
        )
        row["versions"][0]["name"] = label + ".0"
        rows[label] = fill(row, 6 if label == "D" else 0)
    assert credit.recommend(rows) == {"recent": "C.0", "hold": "D.0"}
    fill(rows["D"], 6, True)
    assert credit.recommend(rows) == {"recent": "C.0", "hold": a + ".1"}
    rows["C"]["versions"][0]["train"][0]["result"] = "success"
    assert set(credit.recommend(rows).values()) == {"C.0"}
    assert messages.changes("0101", "0011") == ".-+="


def test_flag_ignores_missing_or_unmatched_and_never_uses_hidden_fields():
    notes = {"status": "matched", "events": [[1, 255, 0], [4, 255, 1]]}
    assert credit.flag({"notes": notes}) == 1
    assert credit.flag({"notes": dict(notes, status="diverged")}) is None
    assert credit.flag({"notes": dict(notes, events=[[0, 255, 0]])}) == 0
    assert credit.flag({"notes": dict(notes, events=[[0, 255, 2]])}) is None
    assert credit.flag({"notes": dict(notes, events=[[0, 25, 1]])}) is None
    assert credit.flag(None) is None
    assert credit.declarations("# PARENT: A.1\n# SKILL: test\npass\n# SKILL: later") == {
        "parent": "A.1",
        "skill": "test",
    }
    assert not credit.declarations("# PARENT: B.0\n# PARENT: A.1")["parent"]


def test_empty_pool_is_scored_separately():
    cases, units = material()
    unit = units[plan.name(1, 2)]
    rows = credit.anchors(cases, unit)
    for r in rows.values():
        fill(r)
    val = {k + ".0": [{"result": "success"}] * 16 for k in rows}
    choices = credit.elect(rows, val)
    assert set(choices["new"].values()) == {None}
    assert set(choices["protected"].values()) == {choices["anchors"]["hold"]}
    result = study.outcomes({k: v * 8 for k, v in val.items()}, choices)
    assert result["new"] == {"recent": 0, "hold": 0, "gain": 0, "loss": 0, "n": 128}
    assert result["protected"]["hold"] == 128


def fake(tmp_path, monkeypatch):
    root, receipts = tmp_path / "raw", tmp_path / "receipts"
    lock = {"design": plan.design()}
    calls = []

    def answer(body):
        name = lock["design"]["ledger"][len(calls)]
        calls.append(name)
        if len(calls) == 1:
            raise OSError("missing reply")
        if len(calls) in (2, 3, 4):
            return generated("def act(obs):\n return [V/10]*7\n")
        return None

    def fake_submit(book, missing):
        if not book.pool:
            return
        todo = {k: v for k, v in missing.items() if not collect.path_for(book.folder, *k).exists()}
        synthetic_submit(book, todo)
        for key, (binding, _) in todo.items():
            if binding["probe"]:
                path = collect.path_for(book.folder, *key)
                packet = logs.read(path)
                packet["result"]["notes"] = {"status": "matched", "events": [], "seconds": 0.0}
                logs.write(path, packet)

    monkeypatch.setattr(plan, "ROOT", root)
    monkeypatch.setattr(plan, "RECEIPTS", receipts)
    monkeypatch.setattr(plan, "verify", lambda **kw: lock)
    monkeypatch.setattr(plan, "history", lambda *_: None)
    monkeypatch.setattr(plan, "CPUS", tuple(study.os.sched_getaffinity(0)))
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    monkeypatch.setattr(model, "propose", answer)
    monkeypatch.setattr(collect.Book, "_submit", fake_submit)
    monkeypatch.setattr(collect, "reset", lambda *_: None)
    monkeypatch.setattr(collect, "inspect", lambda p, *_: sensors.public(p["result"]))
    monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))
    return root, calls


def test_charge_and_resume_then_lock_selection(tmp_path, monkeypatch):
    root, calls = fake(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="budget"):
        study.execute(root, live=True, through="fork", limit=59)
    with pytest.raises(ValueError, match="offline"):
        study.execute(root, through="test", limit=60)
    with pytest.raises(RuntimeError, match="without resending"):
        study.execute(root, live=True, through="fork", limit=60)
    assert len(calls) == 1
    study.execute(root, live=True, through="fork", limit=60)
    assert len(calls) == len(set(calls)) == 60
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("provider key"))
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unexpected request"))
    assert not list(root.glob("case-*/repeat-*/validation"))
    report = study.seal("fork")
    assert report["usage"]["replies"] == 3
    with pytest.raises(ValueError, match="already published"):
        study.execute(root, live=True, through="fork", limit=60)
    study.execute(root, live=True, through="validation")
    assert not list(root.glob("case-*/repeat-*/test"))
    study.seal("validation")
    path = plan.RECEIPTS / "choices.json"
    original = path.read_bytes()
    logs.write(path, {"choices": []})
    with pytest.raises(ValueError, match="previously published"):
        study.execute(root, live=True)
    path.write_bytes(original)
    final = study.execute(root, live=True)
    assert final == study.seal("test") == study.execute(root)
    assert final["primary"]["n"] == 1280
    assert final["primary"]["recent"] + final["primary"]["hold"] == 1
    target = root / calls[0] / "request.json"
    logs.write(target, {**logs.read(target), "leader": "not-a-version"})
    with pytest.raises(ValueError, match="reconstruction"):
        study.execute(root)
