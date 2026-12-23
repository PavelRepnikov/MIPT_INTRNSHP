"""Verify the frozen sample, paired prompt, endpoint and interruptions without an API."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from benchmarks import deepseek
from contrast import archive, credit, messages, plan, signals, study
from discovery import collect, program, sensors
from evaluator import simulator as sim
from lessons import tokens
from search import logs, model
from tests.test_discovery_loop import generated
from tests.test_discovery_program import Sensors
from tests.test_lesson_integration import synthetic_submit


def material():
    source = logs.read(archive.FILE)
    return {c["case"]: c for c in source["cases"]}, plan.allocation(source["cases"])


def test_balanced_free_sample():
    src, rows = archive.screen()
    assert src == logs.read(archive.FILE) and archive.SCREEN.read_bytes() == archive.csv_bytes(rows)
    assert len(rows) == 60
    assert [r["slot"] for r in src["cases"]] == [11, 14, 39, 4, 19, 51, 26, 52, 30, 53]
    design = plan.design()
    assert design["max_assignments"] == {"fork": 1320, "validation": 2160, "test": 3840}
    assert len(set(design["ledger"])) == 60
    seeds = []
    units = list(design["units"].values())
    for u in units:
        seeds.extend(x for g in u["panels"].values() for x in g)
        assert u["case"] != u["donor"]
        assert [p["send"] for p in u["pairs"]] == [list(s) for s in ("CD", "FE", "GH")]
        for arm in plan.ARMS:
            assert "".join(p["names"][arm] for p in u["pairs"]) in ("CEG", "DFH")
    assert len(seeds) == len(set(seeds)) == 1460
    assert not plan.blocked().intersection(seeds)
    for k in range(3):
        assert (
            sum(u["pairs"][k]["send"][0] == u["pairs"][k]["names"]["standard"] for u in units) == 5
        )
    for task in archive.TASKS:
        assert sum(u["task"] == task for u in units) == 5


def test_separate_later_evidence_and_predictions():
    def read(*records, status="matched"):
        return signals.read({"notes": {"status": status, "events": list(records)}})

    yes = read([0, 255, 1, 1], [1, 255, 0, 0], [4, 255, 0, 1])
    assert (yes["run_at"], yes["witness_at"], yes["effect_at"]) == (0, 0, 4)
    assert yes["after_checks"] == 2
    assert read([0, 255, 1, 0], [1, 255, -1, 0])["effect"] == 0
    assert read([0, 255, 0, 1])["run"] == 0
    assert read([0, 255, -1, 0])["run"] is None
    assert read([0, 255, 1, 1], [1, 255, 0, -1])["effect"] is None
    for x in (
        signals.read(None),
        read(),
        read([0, 20, 1, 1]),
        read([0, 255, 1, 2]),
        read([0, 255, 1, 0], status="diverged"),
    ):
        assert x["run"] is x["effect"] is None
    assert signals.bet("1 > 0") == (1, 0)
    assert not any(signals.bet(b) for b in ("1>1", "3>2", "1>2>0", "", "2 > 0?"))
    comments = "# RUN: go\n# EFFECT: seen\n# BET: 2>1\ndef act(obs): pass\n# RUN: again"
    assert signals.declarations(comments)["run"] == "go"
    assert not signals.declarations("# BET: 1>0\n" + comments)["bet"]


def test_real_sandbox_does_not_invent_negatives_or_change_actions(monkeypatch):
    monkeypatch.setattr(sim, "metadata", lambda *_: {})

    def attempt(tag, probe=True):
        env = Sensors(stop=3, success=True)
        env.capture = {}
        text = f"""def act(obs):
    step = mem.get(0,0)
    mem[0] = step + 1
    trace(12,1)
    if step != 1:
        trace({tag})
    trace(5,1)
    return [V/2]*7
"""
        program.inspect(text)
        return sensors.evaluate(env, signals.bind(text, 1), 1, probe=probe)

    yes = attempt("255, int(step==0), int(step==2)")
    short = attempt("255, 1")
    assert [e[1] for e in yes["notes"]["events"]] == [255, 5, 255]
    assert signals.read(yes)["effect_at"] == 2
    assert signals.read(short)["status"] == "invalid"
    assert signals.HEADER.count("\n") == program.OFFSET
    assert (
        yes["episode"]["actions"]
        == short["episode"]["actions"]
        == attempt("2", False)["episode"]["actions"]
    )


def fill(row):
    for v in row["versions"]:
        v["train"] = [
            {
                "result": "truncated",
                "steps": 40,
                "hand": [[0, 0, 0, 0, i, 1]],
                "hidden": "SECRETDATA",
            }
            for i in range(6)
        ]
        v["signals"] = [
            {"close": 1, "rise": 2, "hold": 4, "self": signals.read(None)} for _ in range(6)
        ]
        v["difference"] = []
        v["compare"] = [0] * 6
    return row


def test_family_comparisons_and_independent_local_ids(monkeypatch):
    monkeypatch.setattr(tokens, "size", lambda text: len(text.encode()) // 5)
    cases, units = material()
    unit = next(u for u in units.values() if u["pairs"][0]["names"]["standard"] == "C")
    donor = cases[unit["donor"]]
    rows = {k: fill(r) for k, r in credit.anchors(cases, unit).items()}
    first, second, _ = unit["pairs"]
    items = messages.pair(unit, first, rows, donor)
    assert items["C"]["sample"] == items["D"]["sample"]
    base, alt = (items["C"]["sample"][k] for k in plan.ARMS)
    assert base["size"] == 6 and 4 <= alt["size"] <= 6
    assert alt["tokens"] <= base["tokens"] and alt["hash"] != base["hash"]
    assert set.intersection(*(set(i) for i in alt["indices"].values()))
    assert not any(k.startswith("A") for k in base["indices"])
    common = []
    for key in "CD":
        req = items[key]
        body = deepcopy(req["body"])
        assert logs.digest(body) == req["sample"][req["arm"]]["hash"]
        msg = body["messages"][1]
        assert "SECRETDATA" not in msg["content"]
        assert not any(str(n) in msg["content"] for g in unit["panels"].values() for n in g)
        before, tail = msg["content"].split(messages.MARK)
        block, after = tail.split("\n\nSource ", 1)
        assert len(json.loads(block)) == (3 if key == "C" else 4)
        common.append((before, after))
        slot = SimpleNamespace(arm=req["arm"], key=unit["task"], turn=1, name=key)
        content = f"# PARENT: B.2\n# RUN: exclusive{key}\ndef act(obs):\n return [V/2]*7"
        answer = {"generation": generated(content)}
        rows[key] = fill(credit.propose(slot, req, answer, credit.local(rows, req["arm"])))
        assert rows[key]["base"] == "B.2" and len(rows[key]["versions"]) == 3
    assert common[0] == common[1]
    result = messages.pair(unit, second, rows, donor)
    for ref, other, k in (("C", "D", "E"), ("D", "C", "F")):
        req = result[k]
        blob = json.dumps(req["body"])
        assert req["leader"] == ref + ".0" and req["local"] == "C.0"
        assert "exclusive" + ref in blob and "exclusive" + other not in blob
        rows[other]["versions"][0]["train"][0]["result"] = "success"
        assert messages.pair(unit, second, rows, donor)[k] == req
        rows[other]["versions"][0]["train"][0]["result"] = "truncated"
    choices = credit.elect(
        rows, {f"{k}.{v}": [{"result": "truncated"}] * 12 for k in "CD" for v in range(3)}
    )
    assert tuple(choices["new"].values()) == ("C.0", "D.0")
    assert credit.elect({k: rows[k] for k in "AB"}, {})["new"] == dict.fromkeys(plan.ARMS)
    absent = credit.elect({k: rows[k] for k in "AB"}, {})
    res = study.outcomes({"B.0": [{"result": "success"}] * 128}, absent)
    assert res["initial"]["standard"] == 128
    assert res["new"] == {"standard": 0, "paired": 0, "gain": 0, "loss": 0, "n": 128}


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
    assert final["primary"]["standard"] + final["primary"]["paired"] == 2
    target = root / calls[0] / "request.json"
    logs.write(target, {**logs.read(target), "leader": "not-a-version"})
    with pytest.raises(ValueError, match="reconstruction"):
        study.execute(root)
