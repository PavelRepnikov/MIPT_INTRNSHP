"""Prospective protocol checks with synthetic model replies, never a provider call."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from benchmarks import deepseek, splits
from discovery import collect, evolution, prompts, registry, run
from discovery import design as d
from evaluator import sandbox
from evaluator import simulator as sim
from search import logs, model


def generated(text=None, *, identity="default"):
    return {
        "source": text
        or f"""# HYPOTHESIS: {identity}
# VARIANTS: instrument digits
def act(obs):
    label={identity!r}
    trace(1,V)
    return [V/10]*7
""",
        "input_tokens": 100,
        "output_tokens": 25,
        "model": "fixture",
        "finish_reason": "stop",
        "seconds": 0.1,
    }


def report(wins=0, n=None):
    return [
        {"result": "success" if i < wins else "step_limit", "steps": 5}
        for i in range(n or d.SIZES["train"])
    ]


def fixture(slot, wins=(0, 0, 0)):
    row = evolution.family(slot, generated(identity=slot.name), [])
    for v, n in zip(row["versions"], wins, strict=True):
        v["train"] = report(n)
    return row


def test_panels_budgets_and_assignment():
    plan = d.plan()
    assert plan == d.plan() and plan["max_requests"] == 60
    assert plan["max_simulator_assignments"] == {"training": 1080, "validation": 2880, "test": 3072}
    assert [len(d.slots_for("prefix", k)) for k in d.TASKS] == [5] * 4
    old = json.loads(splits.MANIFEST.read_bytes())["scenes"]
    used = set(range(128))
    boards = {splits.kit_for_seed(s, 512) for s in used}
    for task, panels in old.items():
        for seeds in panels.values():
            used.update(seeds)
            if task == sim.PROCEDURAL:
                boards.update(splits.kit_for_seed(s, 512) for s in seeds)
    for k, data in plan["layouts"].items():
        for phase, n in d.SIZES.items():
            group = data[phase]
            assert len(set(group)) == len(group) == n and used.isdisjoint(group)
            used.update(group)
            for s in group:
                if k == "kits":
                    b = data["boards"][str(s)]
                    assert b == splits.kit_for_seed(s, 512) and b not in boards
                    boards.add(b)
    for slot in d.schedule():
        assert len(slot.history()) == slot.turn - 1
        if slot.arm == "transfer":
            assert set(slot.peers()) == set(d.TASKS) - {slot.key}
            assert all("-prefix-" in name for group in slot.peers().values() for name in group)
        else:
            assert slot.peers() == {}


@pytest.mark.parametrize("key", d.TASKS)
def test_initial_context_has_no_program_or_planner(key):
    first = prompts.request(d.Slot(key, "prefix", 1), {})
    second = prompts.request(d.Slot(key, "prefix", 2), {first["slot"]: "untouched"})
    assert first["body"] == second["body"] and first["leader"] is None
    content = "\n".join(m["content"] for m in first["body"]["messages"])
    assert "def act(obs)" in content and "trace(tag" in content
    for secret in (
        "def grasp",
        "def place",
        "peg_opening",
        "grip offset",
        "grip_at",
        "grip.py",
        "1982",
        "96.8",
        "hole_radii",
        "phase_driver",
        "0.013 m",
        "DEEPSEEK_API_KEY",
    ):
        assert secret not in content
    closing = "X" if key in ("assembly", "hang") else "Y"
    assert f"fingers close along local {closing}" in content
    assert d.TASKS[key] in sim.HORIZONS


def test_arms_never_borrow_target_history_or_held_out_data():
    rows = {s.name: fixture(s) for s in d.schedule() if s.arm == "prefix"}
    local = d.Slot("kits", "local", 6)
    transfer = d.Slot("kits", "transfer", 6)
    here = prompts.request(local, rows)
    away = prompts.request(transfer, rows)
    assert here["leader"] == away["leader"] == "kits-prefix-05.0"
    assert here["shown"] == away["shown"]
    assert "peg-prefix-05" in str(away) and "peg-prefix" not in str(here)
    for group in rows.values():
        group["validation"] = "NEVER_SHOWN"
        group["test"] = "NEVER_SHOWN"
    rows["kits-local-06"] = "PRIVATE_LOCAL"
    rows["hang-transfer-09"] = "PRIVATE_TARGET"
    assert prompts.request(transfer, rows) == away
    rows["peg-prefix-05"]["text"] = "peer change"
    assert prompts.request(local, rows) == here
    assert prompts.request(transfer, rows) != away
    assert set(prompts.donor_cards(transfer, rows)["reports"]) == {"peg", "assembly", "hang"}
    latest = rows["kits-prefix-05"]
    latest["versions"][1]["train"][1]["result"] = "success"
    latest["versions"][2]["train"][2]["result"] = "policy_error"
    assert set(prompts.samples(latest, 2)) == {"1", "2"}


def test_oversized_experiment_keeps_scope_and_budget():
    rows = {s.name: fixture(s) for s in d.schedule() if s.arm == "prefix"}
    for row in rows.values():
        row["text"] = "#" + "測" * 8000
        row["claims"] = {"hypothesis": "測" * 360}
    slot = d.Slot("kits", "transfer", 6)
    req = prompts.request(slot, rows)
    assert req["abridged"] and prompts.bytes_used(req["body"]) <= d.MAX_BYTES
    assert "peg-prefix-05" in str(req)
    assert req["shown"] == ["kits-prefix-05"]


def test_selection_counts_native_wins_then_faults_and_preserves_a_winner():
    s1 = d.Slot("peg", "prefix", 1)
    first = fixture(s1, (0, 1, 0))
    second = fixture(d.Slot("peg", "prefix", 2))
    assert evolution.leader([first, second])[1]["name"] == s1.name + ".1"
    first["versions"][1]["train"] = report()
    second["versions"][0]["train"][0]["result"] = "policy_error"
    assert evolution.leader([first, second])[1]["name"] == second["name"] + ".1"
    bad = evolution.family(s1, generated("import os"), [])
    assert bad["problem"] and not bad["versions"]
    dup = evolution.family(s1, generated(identity=s1.name), [first])
    assert not dup["versions"] and "Equivalent" in dup["problem"]
    assert not evolution.family(s1, None, [])["versions"]
    with pytest.raises(ValueError):
        evolution.score([{"result": "private"}])
    with pytest.raises(ValueError):
        evolution.materialize({"a": {**first, "text": "edited"}})


def test_all_arms_and_variant_ablation_reselect_on_validation_only():
    rows = {s.name: fixture(s) for s in d.schedule() if s.key == "peg"}
    results = {v["name"]: report(n=16) for _, v in evolution.variants(rows.values())}
    results["peg-local-09.2"] = report(6, 16)
    results["peg-transfer-06.0"] = report(4, 16)
    results["peg-prefix-02.0"] = report(2, 16)
    results["peg-prefix-05.1"] = report(3, 16)
    chosen = evolution.elect("peg", rows, results)
    assert chosen == {
        "initial": "peg-prefix-02.0",
        "prefix": "peg-prefix-05.1",
        "local": "peg-local-09.2",
        "transfer": "peg-transfer-06.0",
        "local_v0": "peg-prefix-02.0",
        "transfer_v0": "peg-transfer-06.0",
    }
    results["peg-prefix-01.1"].pop()
    with pytest.raises(ValueError):
        evolution.elect("peg", rows, results)


def test_unanswered_reservations_cannot_be_charged_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "ROOT", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "never-log")
    calls = []

    def failed(_):
        calls.append(True)
        raise OSError("secret HTTP data")

    monkeypatch.setattr(model, "propose", failed)
    slot = d.Slot("peg", "prefix", 1)
    req = prompts.request(slot, {})

    def ask():
        return run.response(tmp_path, "prefix", slot, req, online=True)

    with pytest.raises(RuntimeError) as err:
        ask()
    assert "secret" not in str(err.value)
    assert ask()[0] is None and ask()[0] is None and len(calls) == 1
    assert "never-log" not in "".join(p.read_text() for p in tmp_path.rglob("*.json"))
    with pytest.raises(ValueError):
        run.response(tmp_path, "prefix", slot, {**req, "leader": "other"}, online=True)
    with pytest.raises(ValueError):
        run.response(tmp_path, "prefix", d.Slot("peg", "prefix", 6), req, online=True)
    (tmp_path / "requests" / "extra").mkdir()
    (tmp_path / "requests" / "extra" / "request.json").touch()
    with pytest.raises(ValueError):
        ask()
    assert len(calls) == 1


def test_offline_never_reserves_or_contacts_provider(tmp_path, monkeypatch):
    slot = d.Slot("assembly", "prefix", 1)
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("network"))
    with pytest.raises(FileNotFoundError):
        run.response(tmp_path, "prefix", slot, prompts.request(slot, {}), online=False)
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError):
        run.collect_stage("prefix", tmp_path, workers=1)
    with pytest.raises(ValueError):
        run.collect_stage("test", workers=1, online=True)
    with pytest.raises(ValueError):
        run.collect_stage("fork", online=True)


def test_simulator_reservation_never_replays_a_partial_trial(tmp_path, monkeypatch):
    monkeypatch.setattr(collect, "capture", lambda *_: pytest.fail("free rerun"))
    source = b"stub"
    policy = sandbox.identifier(source)
    binding = {"seed": 3, "policy": policy}
    path = collect.path_for(tmp_path, policy, 3)
    path.parent.mkdir(parents=True)
    logs.write(path, {"binding": binding})
    assert not collect.dispatch(tmp_path, None, binding, source)
    assert logs.read(path)["result"] is None
    with pytest.raises(ValueError):
        collect.dispatch(tmp_path, None, {**binding, "task": "mismatch"}, source)


def test_disallowed_payload_and_inconsistent_score():
    binding = {"policy": "candidate:1", "seed": 1, "task": "peg", "probe": False}
    item = {
        "policy": "candidate:1",
        "policy_timeout_s": 5,
        "success": True,
        "simulator": {},
        "capture": {"raw_sensor_sha256": "same", "rounded_channels": 0},
        "episode": {
            "task": sim.PEG,
            "seed": 1,
            "limit": 100,
            "actions": [[0] * 7],
            "state_hashes": ["a", "b"],
            "layout_hash": "l",
            "reset_sensor_hash": "same",
            "milestones": {},
            "outcome": "success",
            "terminated": True,
            "truncated": False,
        },
        "hand": [[0] * 4, [0] * 4],
        "notes": None,
    }
    packet = {"binding": binding, "result": item}
    reset = (logs.digest([{}, "l", "a"]), "same")
    assert collect.inspect(packet, binding, reset)["result"] == "success"
    for changed in ({"success": False}, {"notes": {"status": "matched"}}, {"policy": "x"}):
        with pytest.raises(ValueError):
            collect.inspect({**packet, "result": {**item, **changed}}, binding, reset)
    with pytest.raises(ValueError):
        collect.inspect(packet, binding, ("other", "same"))
    with pytest.raises(ValueError):
        collect.inspect(packet, {**binding, "seed": 2}, reset)
    assert collect.first_difference([[0] * 7], [[0.1] * 7]) == 0
    assert collect.first_difference([[0] * 7], []) == 0
    assert collect.first_difference([[0] * 7], [[1e-6] * 7]) is None


class Synthetic:
    def __init__(self, root, stage, key):
        self.root, self.stage, self.key = root, stage, key
        self.timer = SimpleNamespace(checkpoint=lambda: None)
        self.seeds = range(d.SIZES["test"])

    def measure(self, candidates, *, probe=False):
        n = d.SIZES[self.stage] if self.stage in d.SIZES else d.SIZES["train"]
        return {
            name: report(int(source.startswith(b"V = 1")), n) for name, source in candidates.items()
        }, []


def test_complete_simulated_billing_and_offline_replay(tmp_path, monkeypatch):
    """Four tasks, two branches, no network or GPU."""
    monkeypatch.setattr(d, "ROOT", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "never-log")
    calls = []

    def propose(_):
        calls.append(1)
        return generated(identity=str(len(calls)))

    monkeypatch.setattr(model, "propose", propose)
    prior = {}
    for stage in d.STAGES:
        tasks = {}
        for key in d.TASKS:
            rows = registry.history_for(tmp_path, stage, key, prior)
            book = Synthetic(tmp_path, stage, key)
            if stage in ("prefix", "fork"):
                result = run.discover(book, deepcopy(rows), online=True)
                assert result == run.discover(book, deepcopy(rows), online=False)
            elif stage == "validation":
                result = run.validation(book, rows)
            else:
                selected = registry.load(tmp_path, "validation", key, prior)["selected"]
                result = run.test(book, rows, selected)
                assert result["test_scores"]["transfer"]["success"] == 1
                assert result["test_scores"]["transfer_v0"]["success"] == 0
            folder = tmp_path / stage / key
            folder.mkdir(parents=True)
            logs.write(folder / "decisions.json", result)
            tasks[key] = {"decision_digest": logs.digest(result)}
        prior[stage] = {"tasks": tasks}
        run.ledger(tmp_path, stage, exact=True)
    assert len(calls) == 60
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("free resend"))
    for k in d.TASKS:
        run.discover(Synthetic(tmp_path, "prefix", k), {}, online=True)
    assert len(calls) == 60
