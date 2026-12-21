"""Model-selected, traceable helper reuse with an independent matched observer."""

import json
import sys
from copy import deepcopy

import pytest

from benchmarks import deepseek
from discovery import (
    activation,
    contrast,
    donors,
    evolution,
    lab,
    library,
    probes,
    program,
    prompts,
)
from search import logs, model
from tests.test_discovery_loop import fixture, generated, report
from tests.test_discovery_program import Sensors


@pytest.mark.sim
def test_entry_observer_on_unchanged_pilot_programs(tmp_path, monkeypatch):
    """All six training wins and a recorded non-winning example from each remaining task."""
    from discovery import collect, design, evidence, examples, results
    from evaluator import sandbox, simulator

    root = tmp_path / "restored"
    evidence.restore(root, through="fork")
    journal = logs.read(results.DATA / "journal.json")
    trials = {
        (r["version"], int(r["index"])): r
        for r in examples.load()
        if r["stage"] in ("prefix", "fork")
    }
    # Original command count and steps with at least one entry into an eligible definition.
    cases = {
        ("kits-prefix-03.0", 2): (57, 57),
        ("kits-prefix-03.2", 3): (54, 54),
        ("kits-prefix-05.1", 2): (62, 62),
        ("kits-local-10.1", 3): (98, 98),
        ("assembly-transfer-09.0", 3): (791, 727),
        ("assembly-transfer-09.1", 3): (927, 852),
        ("peg-prefix-02.0", 0): (100, 100),
        ("hang-prefix-03.1", 0): (1000, 1000),
    }
    assert {k for k, r in trials.items() if r["outcome"] == "success"} == {
        k for k in cases if trials[k]["task"] in ("kits", "assembly")
    }
    for task in design.TASKS:
        rows = results.all_rows(journal, task)
        env = simulator.make_env(design.TASKS[task], False)
        try:
            monkeypatch.setattr(collect, "_env", env)
            for case, (n, entered) in cases.items():
                r = trials[case]
                if r["task"] != task:
                    continue
                path = collect.path_for(root / r["stage"] / task, r["policy"], int(r["seed"]))
                packet = logs.read(path)
                assert logs.digest(packet) == r["record"] and int(r["steps"]) == n
                family, v = r["version"].rsplit(".", 1)
                text = rows[family]["text"]
                assert (
                    sandbox.identifier(program.bind(text, int(v)))
                    == r["policy"]
                    == packet["result"]["policy"]
                )
                names = sorted(library.definitions(text))
                item = activation.measure(
                    root / "frames" / task, task, packet["result"], text, int(v), names
                )
                assert item["status"] == "matched"
                measured = activation.decode(item["events"], n, names)
                assert measured["steps"] == entered
                if task == "hang":
                    assert measured["entries"]["_hook"] == {"first": None, "last": None, "steps": 0}
        finally:
            env.close()


@pytest.mark.sim
def test_two_task_library_fork_real_rollout_mocked_provider_and_offline_audit(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def synthetic_reply(body):
        text = body["messages"][-1]["content"]
        requests.append(text)
        i = len(requests)
        header = "# TRANSFER: skip | fixture"
        task = ""
        call = "0."
        if library.INCLUDE in text:
            menu = json.loads(text.splitlines()[-1])
            name = next(iter(menu["helpers"]))
            task = menu["id"]
            header = f"# TRANSFER: {task} | fixture\n# USE: {task} | {name}"
            call = f"{name}(1) if V==1 else 0."
        return generated(f"""{header}
label={i}
def shared_{i}(n):
    return n*0.125
def act(obs):
    if mem: raise ValueError('end of one-action smoke test')
    mem['n']=1
    return [{call}] * 7
""")

    monkeypatch.setattr(model, "propose", synthetic_reply)
    cfg = lab.Experiment(
        ("peg", "kits"),
        seed=8371,
        common=2,
        rounds=3,
        mode="compare-library",
        train=1,
        validation=1,
        test=1,
        feedback="fields",
    )
    root = tmp_path / "pair"
    result = lab.execute(root, cfg, workers=1, limit=cfg.calls)
    assert len(requests) == 8
    assert result["diagnostics"]["helper_matched"] == result["diagnostics"]["helper_replays"] == 6
    assert result["usage"]["library"]["strict_links"] == 2
    assert result["usage"]["contrast"]["linked"] == 0
    for key in cfg.tasks:
        slot = key + "-library-03"
        row = result["reuse"][slot]
        assert row["helpers"]["strict"] and row["training"]["helper_steps"] == [0, 1]
        assert row["training"]["changed"] == 1 and row["validation"]["faults_1"] == 1
        assert result["reuse"][key + "-contrast-03"]["status"] == "declined"
        assert result["selected"][key]["library"] == slot + ".0"
        name = row["helpers"]["link"]["requested"][0]
        assert (
            "def " + name + "("
            not in logs.read(root / "requests" / slot / "response.json")["generation"]["source"]
        )
        dest = tmp_path / (key + ".py")
        monkeypatch.setattr(
            sys, "argv", ["lab", "export", "pair", key, "library", "--out", str(dest)]
        )
        lab.main()
        assert "def " + name + "(" in dest.read_text()
    assert lab.execute(root, cfg) == result
    assert lab.execute(root, cfg, workers=1, limit=cfg.calls) == result and len(requests) == 8
    path = root / "helpers" / "peg-library-03.1.json"
    changed = logs.read(path)
    changed["events"][0][2] = 0
    logs.write(path, changed)
    with pytest.raises(ValueError, match="recorded decisions"):
        lab.execute(root, cfg)


DONOR = """value=12
def higher(x):
    return abs(lower(x))  # Keep the original text
def lower(x,k=2):
    return x/k
def by_global(x):
    return x/value
def outer(x):
    return by_global(x)
def default(x=lower(1)):
    return x
def recursive(x):
    return x or recursive(1)
def depends_on_act(obs):
    return act(obs)
def unrelated(x):
    return V
def act(obs):
    return [V / 10]*7
"""
REPLY = """# TRANSFER: kits-prefix-02 | test
# USE: kits-prefix-02 | higher
def act(obs):
    return [higher(1) if V == 1 else 0.] * 7
"""


def branches():
    cfg = lab.Experiment(("peg", "kits"), seed=13, mode="compare-library", common=2, rounds=4)
    slots = {s.name: s for _, s in lab.schedule(cfg)}
    rows = {n: fixture(s) for n, s in slots.items() if s.arm == "prefix"}
    name = "kits-prefix-02"
    row = evolution.family(slots[name], generated(DONOR), [])
    for v in row["versions"]:
        v["train"] = report(1)
    rows[name] = row
    return slots, rows


def test_the_model_controls_optional_transitive_linking_and_sees_only_its_training_history():
    slots, rows = branches()
    slot = slots["peg-library-03"]
    other = slots["peg-contrast-03"]
    assert other.history() == slot.history() and other.peers() == slot.peers()
    req = library.request(slot, rows)
    baseline = library.request(other, rows)
    assert req["body"]["messages"][-1]["content"].startswith(
        baseline["body"]["messages"][-1]["content"] + "\n" + library.INCLUDE
    )
    assert "library" not in baseline
    assert req["library"] == {
        "id": "kits-prefix-02",
        "helpers": {"higher": ["lower"], "lower": [], "recursive": [], "unrelated": []},
    }
    gen = generated(REPLY)
    row = library.family(slot, gen, rows, req)
    assert gen == generated(REPLY) and row["text"] == REPLY + "\n" + DONOR.split("value=12\n")[
        1
    ].split("def by_global")[0].replace("def lower", "\ndef lower")
    assert list(row["link"]["included"]) == ["higher", "lower"]
    assert row["link"]["reply"] == library.sha(REPLY)
    assert row["link"]["program"] == library.sha(row["text"])
    assert len(row["versions"]) == 3
    assert not evolution.family(other, gen, [])["versions"]
    for v in row["versions"]:
        v["train"] = report(v["v"])
    row["first_move_diff"] = [[0] * 6]
    row["reuse"] = contrast.inspect(slot, rows, row)
    assert row["reuse"]["status"] == "paired"
    shared = library.shared(slot, rows, row)
    assert all(v["new"] for v in shared.values())
    assert shared["higher"]["source_lines"] == [2, 3]
    assert shared["lower"]["lines"] == [9, 10]
    assert not library.shared(slot, rows, {**row, "reuse": {"full_example": None}})
    row["reuse"]["training"].update(helper_steps=[0, 5], helper_layout=0)
    rows[slot.name] = row
    req2 = library.request(slots["peg-library-04"], rows)
    text = req2["body"]["messages"][-1]["content"]
    assert '"helper_steps":[0,5]' in text and '"helper_layout":0' in text
    assert '"validation"' not in text and '"test_scores"' not in text
    copied = evolution.family(other, generated(row["text"].replace("# USE:", "# COPIED:")), [])
    copied["reuse"] = {"full_example": "kits-prefix-02"}
    assert library.shared(other, rows, copied) == shared
    assert all(not v["new"] for v in library.shared(slots["peg-library-04"], rows, copied).values())


def test_menu_eligibility_and_fail_closed_when_the_example_is_abridged(monkeypatch):
    slots, rows = branches()
    slot = slots["peg-library-03"]
    req = library.request(slot, rows)
    for fault in ("no_menu", "different_id", "missing_symbol", "missing_source", "abridged"):
        false = deepcopy(req)
        if fault == "no_menu":
            del false["library"]
        if fault == "different_id":
            false["library"]["id"] = "kits-prefix-01"
        if fault == "missing_symbol":
            del false["library"]["helpers"]["higher"]
        if fault == "missing_source":
            false["body"]["messages"][-1]["content"] = ""
        if fault == "abridged":
            false["abridged"] = True
        assert not library.family(slot, generated(REPLY), rows, false)["versions"]
    monkeypatch.setattr(contrast, "request", lambda s, r, **kw: prompts.request(s, r, minimal=True))
    reduced = library.request(slot, rows)
    assert reduced["abridged"] and "library" not in reduced and library.INCLUDE not in str(reduced)
    rows["kits-prefix-02"]["task"] = "peg"
    with pytest.raises(ValueError, match="another task"):
        library.menu(slot, rows)


def test_archive_examples_are_offered_from_the_other_task_only():
    cfg = lab.Experiment(
        ("kits",), seed=25, mode="library", archive="pilot-wins", common=2, rounds=3
    )
    bank = donors.load()
    slots = {s.name: s for _, s in lab.schedule(cfg, bank)}
    rows = {n: fixture(s) for n, s in slots.items() if s.arm == "prefix"}
    slot = slots["kits-library-03"]
    req = library.request(slot, {**rows, **bank})
    assert req["library"]["id"] == "pilot-assembly-transfer-09"
    assert req["library"]["helpers"]["_topdown"] == ["_rotz"]
    assert "pilot-kits-local-10" not in str(req)
    assert not any(s.library_study for s in slots.values() if s.arm == "prefix")
    assert cfg.calls == 3 and lab.describe(cfg)["max_diagnostic_replays"] == 3
    paired = lab.Experiment(
        ("kits", "peg"), seed=26, mode="compare-library", common=2, rounds=5, feedback="fields"
    )
    manifest = lab.describe(paired)
    assert manifest["max_diagnostic_replays"] == (12 + 16) * 3
    assert {"activation.py", "_library.py", "LIBRARY.md", "fields.py"} <= manifest["inputs"].keys()
    assert manifest["request_cap"] == 16


@pytest.mark.parametrize(
    "text",
    [
        REPLY.replace("02 | higher", "01 | higher"),
        REPLY.replace("02 | test", "01 | test"),
        REPLY.replace("02 | test", "02"),
        REPLY.replace("higher\n", "by_global\n"),
        REPLY.replace("higher\n", "act\n"),
        REPLY.replace("higher\n", "higher,higher\n"),
        REPLY.replace("higher\n", "higher,\n"),
        REPLY.replace("higher\n", "higher()\n"),
        "# USE: kits-prefix-02 | higher\n" + REPLY,
        REPLY + "def lower(x): return x\n",
        REPLY + "abs=3\n",
        REPLY + "import os\n",
        REPLY + "def test(): return open('hidden')\n",
        REPLY + "#" * 24450,
    ],
)
def test_bad_proposals_never_execute_or_require_a_retry(text):
    slots, rows = branches()
    slot = slots["peg-library-03"]
    req = library.request(slot, rows)
    row = library.family(slot, generated(text), rows, req)
    assert row["problem"] and not row["versions"]
    assert program.notes(text) == row["claims"]


def test_skips_remain_valid_even_if_there_are_no_eligible_helpers():
    slots, rows = branches()
    slot = slots["peg-library-03"]
    for n in slot.peers()["kits"]:
        rows[n]["versions"] = []
    req = library.request(slot, rows)
    assert "library" not in req and req == prompts.request(slot, rows)
    plain = generated()
    assert library.family(slot, plain, rows, req)["versions"]
    assert not library.family(slot, None, rows, req)["versions"]
    assert not library.family(slot, {**plain, "finish_reason": "length"}, rows, req)["versions"]
    assert not library.family(slot, generated(REPLY), rows, req)["versions"]
    assert not library.chosen("def a(): pass\n# USE: kits-prefix-02 | higher\n")


def test_shadow_distinguishes_entry_from_merely_having_a_definition():
    source = """def a(x):
    'keep the docstring'
    return b(x)
def b(x): return x/8
def unused(x): return x
def act(obs):
    trace(2, 1)
    if mem: return [0.] * 7
    mem["step"]=1
    return [a(1) if V else 0.] * 7
"""
    program.inspect(source)
    names = ["a", "b", "unused"]
    env = Sensors()
    obs, _ = env.reset(1, {"reconfigure": True})
    for v in (0, 1):
        with probes.worker(env.spec.id, activation.mark(source, v, names)) as worker:
            for _ in range(3):
                worker.observe(obs)
            rec = worker.finish([[0.125 * v] * 7, [0.0] * 7])
            assert rec["status"] == "matched"
            counted = activation.decode(rec["events"], 2, names)
            assert counted["steps"] == v and counted["entries"]["unused"]["steps"] == 0
            assert counted["entries"]["a"]["steps"] == counted["entries"]["b"]["steps"] == v
            assert not worker.finish([[1.0] * 7] * 2)["events"]
    assert activation.mark(source, 0, ["absent"]) is None
    assert activation.mark(source, 0, ["act"]) is None
    assert activation.mark(source, 0, ["a", "a"]) is None
    assert activation.mark(source, 0, ["a"] * 61) is None
    assert activation.mark(source, 0, []) is None
    assert activation.mark("a" * 25000, 0, names) is None


def test_all_sixty_bits_and_all_or_none_evidence():
    names = [f"name_{i}" for i in range(60)]
    events = [[0, 255, 1, 0.0, 0.0, 0.0, 0.0, 512.0], [1, 255, *([1023.0] * 6)]]
    report = activation.decode(events, 2, names)
    assert report["steps"] == 2
    assert (
        report["entries"][names[0]]
        == report["entries"][names[-1]]
        == {"steps": 2, "first": 0, "last": 1}
    )
    assert report["entries"][names[32]] == {"steps": 1, "first": 1, "last": 1}
    assert not activation.decode(events, 3, names)
    assert not activation.decode(events, 2, names[:-1])
    assert not activation.decode([], 0, names)
    assert not activation.decode(events[:1] + events[:1], 2, names)
    for k, value in (
        (0, False),
        (1, 255.0),
        (1, 2),
        (2, 0.5),
        (2, -1),
        (2, 1024),
        (2, False),
        (3, float("nan")),
    ):
        bad = deepcopy(events)
        bad[0][k] = value
        assert activation.decode(bad, 2, names) is None
    binding = {"version": "example.0", "trial": "checksum", "index": 1, "names": names}
    item = {**binding, "status": "matched", "events": events, "seconds": 0.1}
    assert activation.verified(item, binding, 2) == report
    for data in (
        {"index": 2},
        {"seconds": -1},
        {"status": "diverged"},
        {"events": events[1:]},
        {"events": None},
    ):
        with pytest.raises(ValueError):
            activation.verified({**item, **data}, binding, 2)
    assert activation.verified({**item, "status": "unavailable", "events": []}, binding, 2) is None


def test_strict_observation_requires_new_named_entry_and_two_commands_in_the_right_order():
    row = {
        "reuse": {"status": "paired", "source": "peer", "full_example": "peer"},
        "link": {"source": "peer", "requested": ["f"]},
        "versions": [{"train": report(1)}, {"train": report(0)}],
        "first_move_diff": [[3] * 6],
    }
    names = {"f": {"new": True}, "g": {"new": True}}

    def calls(masks):
        events = [[i, 255, mask, 0, 0, 0, 0, 0] for i, mask in enumerate(masks)]
        return activation.decode(events, len(events), names)

    before = calls([0] * 5)
    after = calls([0, 2, 0, 1, 0])
    records = {"0": before, "1": after}
    assert activation.strict(row, names, records, 0)
    assert not activation.strict(row, names, {"0": after, "1": after}, 0)
    assert not activation.strict(row, names, {"0": None, "1": after}, 0)
    assert not activation.strict(row, names, {"0": before, "1": None}, 0)
    assert not activation.strict(row, names, {"0": before, "1": calls([2] * 5)}, 0)
    assert not activation.strict(row, {**names, "f": {"new": False}}, records, 0)
    for step in (None, 0, 1, 2, 5, 6):
        assert not activation.strict({**row, "first_move_diff": [[step]]}, names, records, 0)
    for data in ({"status": "declined"}, {"source": "other"}, {"full_example": None}):
        assert not activation.strict({**row, "reuse": {**row["reuse"], **data}}, names, records, 0)
    row["versions"][1]["train"][0]["result"] = "interrupted"
    assert not activation.strict(row, names, records, 0)
