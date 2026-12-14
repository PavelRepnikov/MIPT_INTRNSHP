"""Cross-journal evidence and simulator replay of a tiny offline collection."""

import json

import pytest

from experiments import branches
from report import evidence, mechanism
from search import logs
from tests.test_branches import collect, design, local  # noqa: F401
from tests.test_repair import change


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
