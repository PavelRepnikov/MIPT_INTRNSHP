"""A successful peer can survive a search, without sharing held-out layouts or settings."""

from copy import deepcopy

import pytest

from benchmarks import deepseek
from discovery import contrast, donors, lab, prompts
from discovery import design as d
from search import logs, model
from tests.test_discovery_lab import fake
from tests.test_discovery_loop import fixture, generated

KITS = "pilot-kits-local-10"
ASSEMBLY = "pilot-assembly-transfer-09"


def test_exclude_the_original_heldout_and_selection_even_when_their_results_differ():
    ledger = logs.read(d.HERE / "results/journal.json")
    training = {s: ledger["decisions"][s] for s in ("prefix", "fork")}
    receipts = {s: logs.read(d.RECEIPTS[s]) for s in training}
    bank = donors.winners(training, receipts)
    assert bank == donors.load()
    summary = donors.describe(bank)
    assert set(summary["sources"]) == {KITS, ASSEMBLY}
    assert summary["sources"][KITS]["variant"] == 1
    assert summary["sources"][ASSEMBLY]["variant"] == 0
    assert (
        ledger["decisions"]["validation"]["assembly"]["selected"]["transfer"]
        == "assembly-transfer-09.1"
    )
    assert summary["prior_calls"] == 60
    assert all(
        r["training"] == {"success": 1, "fault": 0, "n": 6} for r in summary["sources"].values()
    )
    for item in bank.values():
        for v in item["versions"]:
            assert set(v) == {"v", "train"}
            assert all(set(t) <= set(donors.FIELDS) for t in v["train"])
    altered = deepcopy(training)
    altered["fork"]["assembly"]["rows"]["assembly-transfer-09"]["text"] = "replacement"
    with pytest.raises(ValueError, match="sealed stage"):
        donors.winners(altered, receipts)


def test_same_peer_menu_and_code_on_both_branches_without_own_prior():
    config = lab.Experiment(
        tuple(d.TASKS), seed=1, mode="compare-reuse", rounds=5, common=2, archive=donors.LABEL
    )
    bank = donors.load()
    rows = dict(bank)
    shown = {}
    examples = {}
    for _, slot in lab.schedule(config, bank):
        entry = fixture(slot)
        if slot.arm == "prefix":
            assert not slot.peers()
            assert "pilot-" not in str(prompts.request(slot, rows))
        else:
            req = contrast.request(slot, rows)
            content = req["body"]["messages"][-1]["content"]
            assert donors.EXPLANATION in content
            assert not req["abridged"]
            assert set(slot.peers()) == {"kits", "assembly"} - {slot.key}
            report = contrast.inspect(slot, rows, entry)
            assert all(bank[id_]["task"] != slot.key for id_ in report["offered"])
            assert report["full_example"] in report["offered"]
            assert contrast.inspect(slot, rows, entry, abridged=True)["full_example"] is None
            assert report["full_example"] == shown.setdefault(
                (slot.key, slot.turn), report["full_example"]
            )
            examples.setdefault(slot.key, set()).add(report["full_example"])
            for name in bank:
                assert (name in content) == (name in report["offered"])
            assert all(
                token not in content
                for token in ('"milestones"', '"validation"', '"seed"', '"state_hashes"')
            )
            assert all(not n.startswith("pilot-") for n in req["shown"])
        rows[slot.name] = entry
    assert examples == {
        "peg": {KITS, ASSEMBLY},
        "kits": {ASSEMBLY},
        "assembly": {KITS},
        "hang": {KITS, ASSEMBLY},
    }
    with pytest.raises(ValueError, match="archive requires"):
        lab.Experiment(("peg",), 1, mode="local", archive=donors.LABEL)
    with pytest.raises(ValueError, match="archive type"):
        lab.Experiment(("peg", "kits"), 1, archive="test-winners")


def test_historical_programs_are_never_evaluated_or_selected(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(lab, "stage_book", fake)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def propose(body):
        requests.append(body["messages"][-1]["content"])
        return generated(identity=str(len(requests)))

    monkeypatch.setattr(model, "propose", propose)
    spec = lab.Experiment(
        ("kits",), seed=47, rounds=3, common=2, mode="paired", archive=donors.LABEL
    )
    root = lab.directory("past")
    result = lab.execute(root, spec, workers=1, limit=spec.calls)
    assert len(requests) == result["requests"] == 4
    assert [ASSEMBLY in req for req in requests] == [False, False, True, False]
    assert all(KITS not in req for req in requests)
    assert all(v.startswith("kits-") for v in result["selected"]["kits"].values())
    assert result["reuse"]["kits-transfer-03"]["full_example"] == ASSEMBLY
    assert sum(r["training_assignments"] for r in result["usage"].values()) == 4 * 3 * spec.train
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unwanted new call"))
    assert lab.execute(root, spec) == lab.execute(root, spec, workers=1, limit=spec.calls) == result


@pytest.mark.sim
def test_previous_pilot_with_new_instrument_and_matched_transfer_control(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def propose(body):
        requests.append(body["messages"][-1]["content"])
        claim = ASSEMBLY + " | fixture" if "Offered IDs" in requests[-1] else "none"
        return generated(f"""# TRANSFER: {claim}
label = {len(requests)}
def act(obs):
    if mem: raise ValueError('end test')
    mem['n']=1
    trace(1, V)
    trace(2, 0.125)
    return [V/8]*7
""")

    monkeypatch.setattr(model, "propose", propose)
    spec = lab.Experiment(
        ("peg",),
        seed=833,
        rounds=3,
        common=2,
        mode="compare-reuse",
        train=1,
        validation=1,
        test=1,
        archive=donors.LABEL,
        feedback="signals",
    )
    root = lab.directory("past")
    result = lab.execute(root, spec, workers=1, limit=spec.calls)
    assert len(requests) == spec.calls == 4
    assert requests[2].startswith(requests[3] + "\n\n" + contrast.TEST)
    assert all("Extra signal audit" in r and donors.EXPLANATION in r for r in requests[2:])
    assert result["reuse"]["peg-contrast-03"]["status"] == "paired"
    assert result["reuse"]["peg-contrast-03"]["training"]["changed"] == 1
    assert result["diagnostics"]["matched"] == 12
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unwanted new call"))
    assert lab.execute(root, spec) == result
