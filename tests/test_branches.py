"""End-to-end matched branches with a fake provider and no real simulator."""

import json
from pathlib import Path

import pytest

from benchmarks import deepseek, splits
from evaluator import simulator as sim
from experiments import branch_stats, branches, parents, records, runner
from search import evaluation, logs
from search.repair import tracking
from tests.test_experiments import TASK, cli, save, spec
from tests.test_repair import change, trial
from tests.test_search import mock_search, source

EXAMPLE = Path(branches.__file__).parent / "designs" / "paired-peg.json"


def design(**changes):
    return {
        "schema": 1,
        "collection": spec(),
        "hypothesis": "test paired edits",
        "children": 2,
        "scenes": [5, 6],
        "seed": 19,
        "budget": {"episodes": 100, "live_calls": 20, "completion_tokens": 1280},
        **changes,
    }


@pytest.fixture
def local(monkeypatch):
    def finish(self, outcome, monitor):
        return trial(0)["feedback"]["diagnosis"], {"geometry_s": 0.01, "ik_calls": 1}

    monkeypatch.setattr(tracking.Diagnosis, "finish", finish)
    return mock_search(monkeypatch)


def collect(tmp_path, local, plan):
    _, responses = local
    responses.extend([source(), change("place")] * len(plan["collection"]["seeds"]))
    path = save(tmp_path, plan["collection"])
    sample, _ = runner.start(path, tmp_path / "sample", live=True)
    spec_path = tmp_path / "branch.json"
    spec_path.write_text(json.dumps({**plan, "collection": path.name}))
    return spec_path, sample, tmp_path / "branches"


def test_planning_checks_collection_and_branch_budgets_offline(monkeypatch, capsys):
    def forbid(*args):
        pytest.fail("No network or simulator expected")

    monkeypatch.setattr(sim, "make_env", forbid)
    monkeypatch.setattr(deepseek, "token", forbid)
    cli("branches", "plan", EXAMPLE)
    plan = json.loads(capsys.readouterr().out)
    assert plan["combined"] == {"episodes": 528, "live_calls": 56, "completion_tokens": 229376}
    assert plan["parent_ceiling"] == 4 and plan["children_per_phase"] == 2
    for field in plan["combined"]:
        data = branches.read(EXAMPLE)
        data["budget"][field] -= 1
        with pytest.raises(ValueError, match=field):
            branches.plan(data)
    other = spec(methods=["clearance"], baseline="clearance")
    with pytest.raises(ValueError, match="phase-only"):
        branches.plan(design(collection=other))


@pytest.mark.parametrize(
    "changes",
    [
        {"scenes": [0]},
        {"scenes": [3]},
        {"scenes": [4]},
        {"scenes": [128]},
        {"scenes": [6, 6]},
        {"children": 0},
        {"seed": True},
        {"extra": 0},
        {"hypothesis": ""},
    ],
)
def test_preflight_guards(changes):
    with pytest.raises(ValueError):
        branches.plan(design(**changes))


def test_distinct_kit_boards_across_all_panels(monkeypatch):
    data = design()
    task = data["collection"]["tasks"].pop(TASK)
    data["collection"]["tasks"][sim.PROCEDURAL] = task
    monkeypatch.setattr(splits, "kit_for_seed", lambda s, n: 1 if s == 6 else s)
    with pytest.raises(ValueError, match="boards"):
        branches.plan(data)


def test_planned_minimum_prevents_paying_for_an_absent_group(tmp_path, local, monkeypatch):
    with pytest.raises(ValueError, match="minimum per group"):
        branches.plan(design(min_unique_per_group=1))
    plan = design(min_unique_per_group=1, collection=spec(seeds=[11, 12]))
    _, sample, root = collect(tmp_path, local, plan)
    frozen = branches.freeze(plan, sample, root)
    assert not frozen["minimum_met"]
    assert frozen["parents"]["first_eligible"]["flagged"] == 2
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("Below threshold"))
    with pytest.raises(ValueError, match="min_unique_per_group"):
        branches.advance(root, live=True)
    assert logs.read(root / "inputs.json")["responses"] == []


def test_paired_prompts_frozen_before_billing_and_duplicate_credit(tmp_path, local, monkeypatch):
    calls, responses = local
    plan = design(collection=spec(seeds=[11, 12]))
    file, sample, root = collect(tmp_path, local, plan)
    digest = records.evidence_hash(sample)
    reference = tmp_path / "parents.json"
    parents.freeze(sample, output=reference)
    cli("branches", "freeze", file, sample, "--output", root, "--reference", reference)
    frozen = logs.read(root / "design.json")
    assert len(calls) == 4 and frozen["cohort"] == logs.read(reference)
    assert frozen["budget"] == {"episodes": 20, "live_calls": 8, "completion_tokens": 512}
    assert frozen["order"] == branches._order(plan, frozen["cohort"])
    # The source files are no longer needed. All future prompts are fixed.
    file.write_text("invalid")
    reference.write_text("invalid")
    with pytest.raises(ValueError, match="--live"):
        cli("branches", "run", root)
    for n in (0, 9):
        with pytest.raises(ValueError, match="Stop after"):
            branches.advance(root, live=True, stop_after=n)
    assert len(calls) == 4
    expected = []
    for turn in frozen["order"]:
        responses.append(change(turn["phase"]))
        expected.append(frozen["cohort"]["evidence"][turn["evidence"]]["prompts"][turn["phase"]])
    cli("branches", "run", root, "--live", "--stop-after", 3)
    assert calls[4:] == expected[:3] and not (root / "panels").exists()
    cli("branches", "run", root, "--live")
    assert calls[4:] == expected
    result = logs.read(root / "results.json")["results"]
    usage = result["usage"]
    assert usage["charged"] == 20 and usage["episodes"] == usage["attempted"] == 12
    assert usage["statuses"] == {"evaluated": 6, "duplicate": 4}
    assert (
        usage["live_calls"] == 8 and usage["input_tokens"] == 80 and usage["output_tokens"] == 160
    )
    group = result["estimates"]["flagged"]
    assert group["unique_sources"] == 1 and group["n"] == 2
    assert result["estimates"]["interaction"] is None
    for row in result["parents"]:
        assert row["grasp"]["assigned"] == row["place"]["assigned"] == 4
        assert row["grasp"]["recovered"] == 2 and row["place"]["recovered"] == 0
        assert row["difference"] == 0.5
    assert records.evidence_hash(sample) == digest
    assert "private-trace" not in (root / "inputs.json").read_text()

    def forbid(*args):
        pytest.fail("A completed branch is read only")

    monkeypatch.setattr(deepseek, "token", forbid)
    monkeypatch.setattr(sim, "make_env", forbid)
    cli("branches", "verify", root)
    assert branches.advance(root, live=True) == result
    original = logs.read(root / "results.json")
    original["results"]["parents"][0]["difference"] = 0
    logs.write(root / "results.json", original)
    with pytest.raises(ValueError, match="analysis differs"):
        cli("branches", "verify", root)


def test_closed_branch_can_be_reaudited_after_revision_but_live_edits_stay_locked(
    tmp_path, local, monkeypatch
):
    calls, responses = local
    plan = design(children=1)
    _, sample, root = collect(tmp_path, local, plan)
    branches.freeze(plan, sample, root)
    with monkeypatch.context() as patch:
        patch.setattr(records, "code", lambda: {"manager": "another revision"})
        with pytest.raises(ValueError, match="code changed"):
            branches.advance(root, live=True)
    assert len(calls) == 2
    frozen = logs.read(root / "design.json")
    responses.extend(change(t["phase"]) for t in frozen["order"])
    result = branches.advance(root, live=True)
    monkeypatch.setattr(records, "code", lambda: {"manager": "another revision"})
    assert branches._verified(root) == result
    assert len(calls) == 4
    frozen["code"] = records.code()
    logs.write(root / "design.json", frozen)
    with pytest.raises(ValueError, match="design or code"):
        branches._verified(root)


def test_budget_includes_lost_reply_and_wrong_function(tmp_path, local, monkeypatch):
    calls, responses = local
    plan = design(children=1)
    _, sample, root = collect(tmp_path, local, plan)
    branches.freeze(plan, sample, root)
    complete = deepseek.complete
    phases = [a["phase"] for a in logs.read(root / "design.json")["order"]]
    other = lambda phase: "grasp" if phase == "place" else "place"
    responses.extend([change(phases[0]), change(other(phases[1]))])

    def lose(body):
        complete(body)
        raise OSError("private-token")

    monkeypatch.setattr(deepseek, "complete", lose)
    with pytest.raises(RuntimeError, match="skips") as exc:
        branches.advance(root, live=True)
    assert "private-token" not in str(exc.value)
    assert logs.read(root / "inputs.json")["responses"] == [None]
    monkeypatch.setattr(deepseek, "complete", complete)
    result = branches.advance(root, live=True)
    assert len(calls) == 4 and result["interrupted"] and result["estimates"] is None
    usage = result["usage"]
    assert usage["live_calls"] == 2 and usage["unknown_usage"] == 1
    assert usage["charged"] == 6 and usage["episodes"] == 2
    assert usage["statuses"] == {"evaluated": 1, "interrupted": 1, "invalid": 1}
    assert result["parents"][0]["difference"] == 0


def test_partial_panel_ineligible_and_never_rebilled(tmp_path, local, monkeypatch):
    calls, responses = local
    plan = design(children=1)
    _, sample, root = collect(tmp_path, local, plan)
    branches.freeze(plan, sample, root)
    responses.extend(change(a["phase"]) for a in logs.read(root / "design.json")["order"])
    real = evaluation.evaluate
    scenes = []

    def interrupt(env, code, scene, **kw):
        scenes.append(scene)
        if len(scenes) == 2:
            raise OSError("simulation halted")
        return real(env, code, scene, **kw)

    monkeypatch.setattr(evaluation, "evaluate", interrupt)
    with pytest.raises(OSError, match="halted"):
        branches.advance(root, live=True)
    result = branches.advance(root, live=True)
    assert scenes == [5, 6] * 3 and len(calls) == 4
    assert result["usage"]["charged"] == result["usage"]["attempted"] == 6
    assert result["usage"]["episodes"] == 5
    assert result["candidates"][0]["status"] == "interrupted"
    assert result["estimates"] is None
    assert result["parents"][0]["parent_rate"] is None
    assert result["parents"][0]["grasp"]["recovered"] is None
    cli("branches", "verify", root)


def test_empty_collection_and_frozen_spec(tmp_path, local, monkeypatch):
    plan = design()
    plan["collection"]["tasks"][TASK]["search"] = [0]
    _, sample, root = collect(tmp_path, local, plan)
    with pytest.raises(ValueError, match="sampling procedure"):
        branches.freeze(design(), sample, root)
    assert not root.exists()
    status = branches.freeze(plan, sample, root)
    assert status["parents"]["without_eligible_parent"] == 1

    def forbid(*args):
        pytest.fail("No new requests or simulation expected")

    monkeypatch.setattr(sim, "make_env", forbid)
    monkeypatch.setattr(deepseek, "token", forbid)
    r = branches.advance(root, live=True)
    assert r["usage"]["charged"] == r["usage"]["live_calls"] == 0
    assert r["estimates"]["interaction"] is None and not r["parents"]
    path = root / "design.json"
    d = logs.read(path)
    d["design"]["scenes"] = [128]
    logs.write(path, d)
    with pytest.raises(ValueError, match="changed"):
        branches.advance(root, live=True)


def test_interaction_keeps_parent_as_unit_and_empty_strata_undefined():
    def observation(index, flagged, grasp, place):
        selected = {
            "job": str(index),
            "first": {
                "policy": str(index),
                "votes": 3 if flagged else 0,
                "flagged": flagged,
                "checks": {"redirect" if flagged else "entry_occluded": 3},
            },
        }
        rows = [
            {"phase": name, "status": "evaluated", "solved": list(range(wins))}
            for name, wins in (("parent", 2), ("grasp", grasp), ("place", place))
        ]
        return branch_stats.per_parent(selected, rows, range(4))

    a = observation(1, True, 2, 4)
    b = observation(2, False, 0, 4)
    assert a["grasp"]["change"] == 0 and a["place"]["change"] == 0.5
    assert b["grasp"]["lost"] == 2
    summary = branch_stats.summarize([a, b])
    assert summary["interaction"] == 0.5 and summary["ci95"] is None
    assert summary["flagged"]["difference"]["mean"] < 0
    assert summary["inconclusive_only"] == summary["unflagged"]
    group = [a, b, observation(3, True, 4, 0), observation(4, False, 2, 2)]
    result = branch_stats.summarize(group)
    assert result["ci95"] == [-0.5, 2.0] and result["interaction"] == 0.75
    assert result == branch_stats.summarize(group)


@pytest.mark.sim
@pytest.mark.parametrize(
    "profile", ["peg-discovery-v1", "peg-patch-v2", "peg-frames-v3", "peg-symmetry-v4"]
)
def test_branch_integration_on_real_peg_with_fixed_offline_replies(tmp_path, monkeypatch, profile):
    """Re-use previously studied layouts. These synthetic replies carry no research weight."""
    from search import model, numeric, program

    responses = []
    calls = []

    def fixture_reply(body):
        calls.append(body)
        return responses.pop(0)

    def forbidden(*args):
        pytest.fail("No network calls allowed")

    monkeypatch.setattr(deepseek, "token", lambda: "offline")
    monkeypatch.setattr(deepseek, "complete", forbidden)
    monkeypatch.setattr(model, "propose", fixture_reply)
    initial = numeric.STARTS["forward"]
    place = numeric.proposal({**initial, "place": 0.1})
    grasp = numeric.proposal({**initial, "grasp": 0.55})
    if profile != "peg-discovery-v1":
        for reply, phase in ((place, "place"), (grasp, "grasp")):
            span = program.validate(reply["source"]).phases[phase]
            lines = reply["source"].splitlines()
            reply["source"] = "\n".join(lines[span["start"] - 1 : span["end"]])
    responses.extend([numeric.proposal(initial), place])
    task = {
        "search": [0, 2],
        "validation": [36],
        "research": [37],
        "camera_clearance": True,
        "placement_entry": True,
        "prompt_profile": profile,
        "rank_arrivals": profile in ("peg-frames-v3", "peg-symmetry-v4"),
    }
    collection = spec(
        tasks={sim.PEG: task},
        max_tokens=4096,
        max_prompt_bytes=65536,
        budget={"episodes": 7, "live_calls": 2, "completion_tokens": 8192},
    )
    sample, _ = runner.start(save(tmp_path, collection), tmp_path / "sample", live=True)
    plan = design(
        collection=collection,
        children=1,
        scenes=[44, 45],
        budget={"episodes": 6, "live_calls": 2, "completion_tokens": 8192},
    )
    root = tmp_path / "branch"
    budgets = branches.freeze(plan, sample, root)
    assert budgets["parents"]["first_eligible"]["flagged"] == 1
    for turn in logs.read(root / "design.json")["order"]:
        responses.append(place if turn["phase"] == "place" else grasp)
    r = branches.advance(root, live=True)
    assert len(calls) == 4 and not responses and not r["interrupted"]
    if profile != "peg-discovery-v1":
        assert all(
            "Return exactly one full function" in x["messages"][1]["content"] for x in calls[1:]
        )
        a, b = [x["messages"][1]["content"] for x in calls[-2:]]
        assert a.rsplit("def ", 1)[0] == b.rsplit("def ", 1)[0]
        assert calls[-2]["messages"][0] == calls[-1]["messages"][0]
    assert r["usage"]["charged"] == r["usage"]["episodes"] == 6
    assert r["parents"][0]["grasp"]["successes"] == 2
    assert r["parents"][0]["parent_rate"] == 0
    cli("branches", "verify", root)
