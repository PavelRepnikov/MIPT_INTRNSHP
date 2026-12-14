"""Cross-journal evidence and simulator replay of a tiny offline collection."""

import json

import pytest

from experiments import branches
from report import evidence, mechanism, recheck
from search import evaluation, logs
from tests.test_branches import collect, design, local  # noqa: F401
from tests.test_repair import change


def test_matched_permissions_cover_prompts_and_settings():
    prompts = {}
    for phase in ("grasp", "place"):
        user = f"Parent contains def grasp. Return def {phase}(obs, mem, tick, cycle):"
        prompts[phase] = {"messages": [{"content": user}], "temperature": 0.5}
    original = json.dumps(prompts)
    assert mechanism._prompt_hashes(prompts) == {k: logs.digest(v) for k, v in prompts.items()}
    assert json.dumps(prompts) == original
    prompts["place"]["temperature"] = 0.6
    with pytest.raises(ValueError, match="beyond the editable phase"):
        mechanism._prompt_hashes(prompts)
    prompts["place"]["temperature"] = 0.5
    prompts["place"]["messages"][0]["content"] = (
        "extra " + prompts["place"]["messages"][0]["content"]
    )
    with pytest.raises(ValueError, match="beyond the editable phase"):
        mechanism._prompt_hashes(prompts)


def test_isolated_recheck_matches_evidence_and_never_charges(tmp_path, local, monkeypatch):  # noqa: F811
    calls, _ = local
    _, sample, _ = collect(tmp_path, local, design())
    job = logs.read(sample / "results.json")["jobs"][0]["key"]
    before = evidence.check(sample)
    repeat = recheck.repeat(sample, job, 1)
    assert [r["matched_original"] for r in repeat["trials"]] == [True, True]
    assert recheck.repeat(sample, job, 1, scene=1)["trials"] == repeat["trials"][1:]
    with pytest.raises(ValueError, match="search scene"):
        recheck.repeat(sample, job, 1, scene=3)
    original = evaluation.evaluate

    def altered(*args, **kwargs):
        trial = original(*args, **kwargs)
        trial["episode"]["outcome"] = "different"
        return trial

    monkeypatch.setattr(evaluation, "evaluate", altered)
    with pytest.raises(ValueError, match="diverged"):
        recheck.repeat(sample, job, 1, scene=0)
    assert evidence.check(sample) == before
    assert len(calls) == 2


def test_binding_before_generation_and_offline_verification(tmp_path, local):  # noqa: F811
    _, replies = local
    plan = design()
    _, sample, root = collect(tmp_path, local, plan)
    branches.freeze(plan, sample, root)
    prediction = tmp_path / "receipt.json"
    digest = mechanism.predict(sample, root, plan, prediction)
    assert digest == logs.read(root / "inputs.json")["design"]
    with pytest.raises(FileExistsError):
        mechanism.predict(sample, root, plan, prediction)
    receipt = json.loads(prediction.read_text())
    assert receipt["searches"][0]["first"]["parent"] == 1
    replies.extend(change(p) for p in receipt["searches"][0]["order"])
    branches.advance(root, live=True)
    with pytest.raises(ValueError, match="before collecting"):
        mechanism.predict(sample, root, plan, tmp_path / "late.json")
    archive = tmp_path / "branch.tar.xz"
    evidence.pack(root, archive)
    paired_cost = evidence.index([archive])
    assert paired_cost["assigned"] == 10 and paired_cost["executed"] == 6
    assert paired_cost["requests"] == 4 and paired_cost["ik_calls"] == 0
    restored = tmp_path / "restored"
    evidence.unpack(archive, restored)
    summary, parents, trials = mechanism.verify(sample, restored, plan, prediction)
    assert len(trials) == 10 and len(parents) == 1
    assert summary["phase"]["grasp"]["successes"] == 2
    assert summary["by_prediction"]["flagged"] == summary["phase"]
    assert summary["by_prediction"]["unflagged"]["grasp"]["assigned"] == 0
    assert parents[0]["grasp_recovered"] == 2
    assert summary["combined"]["assigned"] == 17
    assert summary["combined"]["live_calls"] == 6
    assert sum(t["executed"] for t in trials) == 6
    assert sum(t["status"] == "duplicate" for t in trials) == 4
    mechanism._export(tmp_path / "view", summary, parents, trials)
    assert len((tmp_path / "view/trials.csv").read_text().splitlines()) == 11
    assert mechanism.replay(restored)["episodes"] == 6
    assert mechanism.replay(restored, case=[11, 0, 5])["episodes"] == 1
    with pytest.raises(ValueError, match="executed case"):
        mechanism.replay(restored, case=[11, 0, 4])
    receipt["searches"][0]["first"]["flagged"] = False
    prediction.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="committed predictions"):
        mechanism.verify(sample, restored, plan, prediction)
