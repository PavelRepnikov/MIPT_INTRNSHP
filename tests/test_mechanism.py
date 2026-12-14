"""Cross-journal evidence and simulator replay of a tiny offline collection."""

import json

import pytest

from experiments import branches
from report import evidence, mechanism, paired_view, recheck, replay_searches
from search import evaluation, logs
from tests.test_branches import collect, design, local  # noqa: F401
from tests.test_repair import change


def test_action_changes_require_completed_pairs_and_count_from_one():
    anchor = {"outcome": "truncated", "actions": [[1], [2]]}
    assert mechanism._action_change(anchor, anchor) == (1, None)
    assert mechanism._action_change(anchor, {**anchor, "actions": [[1], [0]]}) == (0, 2)
    assert mechanism._action_change(anchor, {**anchor, "actions": [[1]]}) == (0, 2)
    assert mechanism._action_change(anchor, None) == (None, None)
    fault = {**anchor, "outcome": "policy_error"}
    assert mechanism._action_change(fault, anchor) == (None, None)
    assert mechanism._action_change(anchor, fault) == (None, None)


def test_full_physics_replay_accounts_for_both_panels_and_resumes(tmp_path, local, monkeypatch):  # noqa: F811
    calls, _ = local
    _, sample, _ = collect(tmp_path, local, design())
    work = tmp_path / "replay"
    result = replay_searches.collect(sample, work=work)
    stats = replay_searches.verify(sample, result)
    assert stats["episodes"] == 7
    assert stats["actions"] + 7 == stats["state_hashes"]
    assert result == replay_searches.collect(sample, work=work)
    result["jobs"][0]["trace_sha256"] = "different"
    with pytest.raises(ValueError, match="receipt"):
        replay_searches.verify(sample, result)
    original = evaluation.evaluate

    def changed(*args, **kwargs):
        trial = original(*args, **kwargs)
        if not kwargs["diagnose"]:
            trial["episode"]["layout_hash"] = "changed"
        return trial

    monkeypatch.setattr(evaluation, "evaluate", changed)
    with pytest.raises(ValueError, match="execution differs"):
        replay_searches.collect(sample)
    assert len(calls) == 2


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
    check = tmp_path / "replay.json"
    logs.write(check, repeat)
    assert recheck.check_prefix(sample, check) == {"matched": 2, "additional": 0}
    repeat["trials"][0]["digest"] = "rewritten"
    logs.write(check, repeat)
    with pytest.raises(ValueError, match="original episode"):
        recheck.check_prefix(sample, check)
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
    mechanism._export(tmp_path / "view", summary, parents, trials, root=restored)
    edits = list(mechanism.request_rows(restored, trials))
    assert len(edits) == 4 and len((tmp_path / "view/requests.csv").read_text().splitlines()) == 5
    assert sum(r["repeat_of"] is not None for r in edits) == 2
    assert all(r["status"] == "duplicate" for r in edits if r["repeat_of"])
    assert [r["phase"] for r in edits] == receipt["searches"][0]["order"]
    assert len((tmp_path / "view/trials.csv").read_text().splitlines()) == 11
    programs = tmp_path / "programs"
    saved = mechanism.export_programs(restored, programs)
    assert len(saved) == 5 and len(list(programs.glob("*.py.txt"))) == 3
    assert len(list(programs.glob("*.diff"))) == 2
    assert all(not c["source"] for c in saved if c["status"] == "duplicate")
    for item in saved:
        if item["change"]:
            diff = (programs / item["change"]).read_text()
            assert diff.startswith("--- 11-0-parent.py.txt\n+++ " + item["source"])
    with pytest.raises(FileExistsError):
        mechanism.export_programs(restored, programs)
    html = tmp_path / "view/index.html"
    diagnostics = {
        "observations": [
            {**t, "nearest_mm": 1, "closest_step": 1, "camera_contact": 1, "finger_contact": 0}
            for t in trials
            if t["executed"]
        ]
    }
    paired_view.render(html, summary, parents, trials, diagnostics)
    page = html.read_text()
    assert digest in page and "__PAIRED_RESULTS__" not in page
    assert "private-token" not in page and "def grasp(" not in page
    assert "layout_hash" not in page and '"mm":1' in page
    sources = mechanism.review(restored)
    assert len(sources) == 3
    for (job, index), item in sources.items():
        assert job == parents[0]["job"]
        which = "source" if not index else "change"
        assert item["text"] == (programs / saved[index][which]).read_text()
    extra = html.with_name("review.html")
    job = parents[0]["job"]
    sources[job, 0]["text"] += "</script><img src=x>"
    paired_view.render(extra, summary, parents, trials, diagnostics, sources)
    included = extra.read_text()
    assert "</script><img" not in included and r"\u003c/script\u003e" in included
    assert "def grasp(" in included and "__SCRIPT_HASH__" not in included
    sources[job, 0]["policy"] = "unexpected"
    with pytest.raises(ValueError, match="Source review"):
        paired_view.render(extra, summary, parents, trials, diagnostics, sources)
    with pytest.raises(FileExistsError):
        paired_view.render(html, summary, parents, trials, diagnostics)
    assert mechanism.replay(restored)["episodes"] == 6
    with pytest.raises(ValueError, match="complete peg replay"):
        mechanism.replay(restored, measurements=[])
    assert mechanism.replay(restored, case=[11, 0, 5])["episodes"] == 1
    with pytest.raises(ValueError, match="executed case"):
        mechanism.replay(restored, case=[11, 0, 4])
    receipt["searches"][0]["first"]["flagged"] = False
    prediction.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="committed predictions"):
        mechanism.verify(sample, restored, plan, prediction)
