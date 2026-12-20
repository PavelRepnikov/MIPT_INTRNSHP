"""The active transfer contrast belongs only to independent lab runs."""

from copy import deepcopy

import pytest

from benchmarks import deepseek
from discovery import contrast, lab, prompts
from search import model
from tests.test_discovery_loop import fixture, generated, report


def branches(**kwargs):
    config = lab.Experiment(
        ("peg", "kits"), seed=21, common=2, rounds=4, mode="compare-reuse", **kwargs
    )
    slots = {s.name: s for _, s in lab.schedule(config)}
    rows = {k: fixture(s) for k, s in slots.items() if s.arm == "prefix"}
    return slots, rows


def test_reuse_intervention_forks_once_without_another_donor_or_private_panel():
    with pytest.raises(ValueError, match="fixed context"):
        branches(feedback="compare")
    with pytest.raises(ValueError, match="multiple tasks"):
        lab.Experiment(("kits",), 5, mode="contrast")
    slots, rows = branches()
    assert len(slots) == 12
    a, b = slots["peg-transfer-03"], slots["peg-contrast-03"]
    assert a.history() == b.history() and a.peers() == b.peers()
    assert not a.test_reuse and b.test_reuse
    reference = contrast.request(a, rows)
    assert reference == prompts.request(a, rows)
    local = reference["body"]["messages"][-1]["content"]
    treatment = contrast.request(b, rows)["body"]["messages"][-1]["content"]
    assert treatment.startswith(local + "\n\n" + contrast.TEST)
    assert "Offered IDs: kits-prefix-02" in treatment
    assert "kit" in treatment and "Recent paired tests" not in treatment

    new = fixture(b)
    new["claims"]["transfer"] = "kits-prefix-02 | model-defined change"
    new["first_move_diff"] = [[0] * 6]
    new["reuse"] = contrast.inspect(b, rows, new)
    assert new["reuse"]["status"] == "paired"
    before = deepcopy(new)
    metrics = contrast.evaluate(
        {b.name: new}, {b.name + ".0": report(3, 16), b.name + ".1": report(1, 16)}
    )
    assert metrics[b.name]["validation"]["losses"] == 2
    assert new == before
    rows[b.name] = new
    rows[a.name] = fixture(a)
    for name in ("peg-transfer-04", "peg-contrast-04"):
        req = contrast.request(slots[name], rows)
        text = req["body"]["messages"][-1]["content"]
        assert ("Recent paired tests" in text) == ("contrast" in name)
        assert ('"changed":6' in text) == ("contrast" in name)
        assert '"validation"' not in text and '"losses":2' not in text
        assert ("peg-contrast-03" in text) == ("contrast" in name)


@pytest.mark.parametrize(
    ("claim", "expected"),
    [
        ("peg-prefix-02 | my own source", "invalid_source"),
        ("kits-prefix-01 | peer not offered", "invalid_source"),
        ("kits-prefix-02", "unformatted"),
        ("skip | incompatible", "declined"),
        ("kits-prefix-02 | motion test", "no_alternative"),
    ],
)
def test_declaration_is_checked_against_the_current_menu(claim, expected):
    slots, rows = branches()
    slot = slots["peg-contrast-03"]
    row = fixture(slot)
    row["claims"]["transfer"] = claim
    row["versions"] = row["versions"][:1]
    result = contrast.inspect(slot, rows, row)
    assert result["status"] == expected
    assert "training" not in result
    for donor in slot.peers()["kits"]:
        rows[donor]["versions"] = []
    assert contrast.inspect(slot, rows, row)["status"] == "no_donor"
    assert contrast.request(slot, rows) == prompts.request(slot, rows)


def test_changes_need_two_real_actions_not_just_an_early_worker_exit():
    a, b = report(1, 4), report(2, 4)
    b[2] = {"steps": 3, "result": "policy_error"}
    b[3] = {"steps": 0, "result": "interrupted"}
    rows = contrast.compare(a, b, [None, 4, 3, None])
    assert (rows["changed"], rows["length_only"], rows["same"], rows["unavailable"]) == (1, 1, 1, 1)
    assert rows["gains"] == 1 and rows["faults_1"] == 2
    with pytest.raises(ValueError):
        contrast.compare(a, b, [None, 5, 3, None])


def test_execution_feedback_can_be_held_constant_or_compared():
    slots, rows = branches(feedback="execution")
    rows["peg-prefix-02"]["execution"] = {"layout": 1}
    for arm in contrast.ARMS:
        proposal = contrast.request(slots[f"peg-{arm}-03"], rows)
        assert "Execution evidence" in str(proposal)
    cfg = lab.Experiment(
        ("peg", "kits"), seed=21, common=2, rounds=4, mode="contrast", feedback="compare"
    )
    for _, slot in lab.schedule(cfg):
        assert slot.test_reuse == (slot.arm != "prefix")
        if slot.turn == 3:
            req = contrast.request(slot, rows)
            assert "Offered IDs" in str(req)
            assert ("Execution evidence" in str(req)) == (
                slot.arm == "execution" and slot.key == "peg"
            )


@pytest.mark.sim
def test_two_task_fork_with_mocked_model_uses_real_matched_motion_and_no_rebilling(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def synthetic_reply(body):
        text = body["messages"][-1]["content"]
        requests.append(text)
        claim = (
            text.split("Offered IDs: ")[-1] + " | fixture" if "Offered IDs: " in text else "none"
        )
        return generated(f"""# TRANSFER: {claim}
label = {len(requests)}
def act(obs):
    if mem.get('seen'):
        raise ValueError('end of one-action smoke test')
    mem['seen'] = 1
    return [V / 10] * 7
""")

    monkeypatch.setattr(model, "propose", synthetic_reply)
    cfg = lab.Experiment(
        ("peg", "kits"),
        seed=383001,
        common=2,
        rounds=3,
        mode="compare-reuse",
        train=1,
        validation=1,
        test=1,
    )
    root = lab.directory("borrow")
    result = lab.execute(root, cfg, workers=1, limit=cfg.calls)
    assert result["requests"] == len(requests) == 8
    for key, peer in (("peg", "kits"), ("kits", "peg")):
        assert result["paired"][key]["neither"] == 1
        assert result["reuse"][f"{key}-transfer-03"]["status"] == "optional"
        evidence = result["reuse"][f"{key}-contrast-03"]
        assert evidence["source"] == f"{peer}-prefix-02"
        assert evidence["training"]["changed"] == 1 and evidence["validation"]["faults_1"] == 1
    assert lab.execute(root, cfg) == result
    assert lab.execute(root, cfg, workers=1, limit=cfg.calls) == result
    assert len(requests) == cfg.calls
