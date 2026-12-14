"""Check the self-contained discovery archives with no model or simulator."""

import io
import tarfile
from pathlib import Path

import pytest

from benchmarks import deepseek
from evaluator import simulator as sim
from report import discovery, evidence

PUBLISHED = Path("experiments/results/discovery")


def test_original_peg_search_keeps_votes_separate_from_mutation_opportunities():
    result = discovery.read(PUBLISHED / "peg-entry.tar.xz")
    rows = result["rows"]
    assert [row["fresh"] for row in rows] == [6, 5, 6]
    assert [row["eligible"] for row in rows] == [0, 0, 0]
    assert all(row["first_parent"] is None and row["first_flag"] is None for row in rows)
    assert sum(row["called_place"] for row in rows) == 112
    assert sum(row["place_failure"] for row in rows) == 12
    assert sum(row["votes"] for row in rows) == 6
    assert result["decisions"]["flag_rate"] is None
    assert result["decisions"]["proposals_per_eligible_parent"] is None
    assert sum(row["invalid_restricted"] for row in rows) == 8


def test_complete_d2_record_is_reproducible(tmp_path, monkeypatch):
    def offline(*_):
        pytest.fail("Archive audits require neither a model nor a simulator")

    monkeypatch.setattr(deepseek, "token", offline)
    monkeypatch.setattr(sim, "make_env", offline)
    root = tmp_path / "study"
    archive = PUBLISHED / "assembly-probe.tar.xz"
    summary = evidence.unpack(archive, root)
    assert summary["verified"]["actions"] == 8000
    assert summary["verified"]["successes"] == 0
    assert summary["usage"]["invalid"] == 1
    assert summary["usage"]["charged_search"] == 6 and summary["usage"]["search_calls"] == 4
    (root / ".env").write_text("private")
    copy = tmp_path / "copy.tar.xz"
    assert evidence.pack(root, copy) == summary
    assert copy.read_bytes() == archive.read_bytes()
    with pytest.raises(FileExistsError):
        evidence.unpack(copy, root)
    (root / "inputs.json").write_text("{}")
    with pytest.raises(ValueError, match="records changed"):
        evidence.check(root)


def test_reset_rotation_audit_uses_only_saved_frames():
    curves, episodes = [], []
    result = discovery.read(PUBLISHED / "peg-frames.tar.xz", curves=curves, episodes=episodes)
    assert len(episodes) == 276 and sum(r["executed"] for r in episodes) == 220
    attempts = discovery.repair_chains(curves, episodes)
    assert len(attempts) == 3 and sum(a["retries"] for a in attempts) == 4
    assert sum(a["repeated_errors"] for a in attempts) == 0
    assert sum(r["attempted"] for r in episodes) == 220
    assert sum(r["steps"] for r in episodes) == result["usage"]["steps"]
    search = [r for r in episodes if r["panel"] == "search"]
    assert len(search) == 240
    assert all(r["policy"] for r in episodes if r["executed"])
    assert all(r["lowest_tool_mm"] is None for r in search if not r["executed"])
    assert sum(
        r["slot"] <= 2 and r["first_failure"] == "grasp" and r["jaw_angle_deg"] is not None
        for r in search
    ) == sum(s["founder_grasp_angles"] for s in result["rows"])
    assert sum(r["observer_place"] or 0 for r in search) == 45
    assert all(r["observer_place"] is None for r in episodes if r["panel"] != "search")
    assert (
        sum(r["lifted_step"] is not None for r in search) == result["search_milestones"]["lifted"]
    )
    assert all(r["outcome"] is None for r in episodes if not r["attempted"])
    assert len(curves) == 30
    assert [(r["slot"], r["parent"]) for r in curves if r["eligible"]] == [(5, 3), (8, 5), (9, 3)]
    assert sum(r["success"] for r in curves) == 0
    assert sum(r["place"] for r in curves) == 45
    assert curves[1]["best_place"] == 0 and curves[2]["best_place"] == 1
    assert curves[-1]["best_place"] == 0 and curves[-1]["assigned"] == 80
    near, far = zip(*result["reset_turns_deg"].values(), strict=True)
    assert (len(near), min(near), max(near), min(far), max(far)) == (8, 4, 60, 121, 177)
    assert sum(r["founder_grasp_angles"] for r in result["rows"]) == 22
    assert sum(r["founder_angles_over_45"] for r in result["rows"]) == 20
    assert result["decisions"]["unique_eligible"] == 2
    assert result["first"]["unique_sources"] == 1
    assert result["flag_rate_without_search"] == {"719": None, "720": 1.0, "721": 1.0}


def test_parent_yield_forecast_includes_empty_searches():
    rows = [
        {"study": "p", "task": sim.PEG, "first_flag": f, "flags": int(bool(f))}
        for f in (1, 0, None)
    ]
    projection = discovery.project(rows, 2)
    assert projection["expected_flagged"] == 2 / 3
    assert projection["expected_unflagged"] == 2 / 3
    assert projection["one_each"] == pytest.approx(2 / 9)
    assert projection["two_each"] == 0
    assert discovery.project(rows, 4)["two_each"] == pytest.approx(6 / 81)
    with pytest.raises(ValueError, match="one task"):
        discovery.project([*rows, {**rows[0], "study": "other"}], 8)
    with pytest.raises(ValueError, match="clearance"):
        discovery.project([{**rows[0], "flags": None}], 8)


def test_identical_errors_need_same_layout_outcome_exception_and_action_count():
    base = {"study": "peg", "task": "test", "seed": 1}
    curves = [
        {**base, "slot": i, "operation": op, "status": status}
        for i, (op, status) in enumerate(
            [
                ("initialize", "failed"),
                ("repair", "failed"),
                ("repair", "failed"),
                ("repair", "evaluated"),
            ],
            1,
        )
    ]
    episodes = [
        {
            **base,
            "panel": "search",
            "slot": i,
            "scene": j,
            "steps": int(i == 3 and j == 1),
            "outcome": "policy_error" if i < 4 else "truncated",
            "exception": "ValueError" if i < 4 else None,
        }
        for i in range(1, 5)
        for j in (0, 1)
    ]
    (chain,) = discovery.repair_chains(curves, episodes[::-1])
    assert chain["origin"] == 1 and chain["end"] == 4
    assert chain["retries"] == 3 and chain["assigned"] == 6
    assert chain["final_status"] == "evaluated"
    assert chain["repeated_errors"] == chain["zero_action_repeats"] == 1
    assert chain["repeat_assignments"] == 2
    episodes[2]["exception"] = "KeyError"
    assert discovery.repair_chains(curves, episodes)[0]["repeated_errors"] == 0
    with pytest.raises(ValueError, match="origin"):
        discovery.repair_chains(curves[1:], episodes)
    with pytest.raises(ValueError, match="Repeated"):
        discovery.repair_chains(curves, [*episodes, episodes[0]])


def test_attributed_costs_exclude_verification_and_reject_duplicate_runs(tmp_path):
    examples = [PUBLISHED / f"{name}.tar.xz" for name in ("assembly-probe", "peg-frames")]
    html, costs = tmp_path / "study.html", tmp_path / "study.csv"
    totals = evidence.index(examples, html=html, costs=costs)
    assert totals["requests"] == 33 and totals["unknown_usage"] == 0
    assert totals["assigned"] == 286 and totals["executed"] == 228
    assert totals["actions"] == 30000 and totals["ik_calls"] == 455
    assert all(p.name.split(".")[0] in html.read_text() for p in examples)
    assert len(costs.read_text().splitlines()) == 3
    with pytest.raises(ValueError, match="distinct study"):
        evidence.index([examples[0], examples[0]])


@pytest.mark.parametrize(
    "name", ["../outside", "panels/../../outside.json", "/tmp/file.json", ".env"]
)
def test_unpack_rejects_nonjournal_files(tmp_path, name):
    payload = tmp_path / "bad.tar.xz"
    with tarfile.open(payload, "w:xz") as tar:
        item = tarfile.TarInfo(name)
        item.size = 3
        tar.addfile(item, io.BytesIO(b"bad"))
    with pytest.raises(ValueError, match="Unexpected file"):
        evidence.unpack(payload, tmp_path / "result")
    assert not (tmp_path / "outside.json").exists()


def test_descriptive_gains_count_each_fresh_mutation_and_exclude_retries():
    def row(slot, op, solved, parent=None, status="evaluated"):
        return {
            "slot": slot,
            "parent": parent,
            "operation": op,
            "status": status,
            "successes": len(solved),
            "trials": [{"seed": s, "feedback": {"outcome": "success"}} for s in solved],
        }

    sample = [
        row(1, "initialize", [42]),
        row(2, "initialize", []),
        row(3, "mutate", [43], 1),
        row(4, "mutate", [], 1, "invalid"),
        row(5, "repair", [42, 43], 4),
        row(6, "mutate", [0, 42, 43], 5),
    ]
    assert discovery._progress(sample) == {
        "same_behavior": 0,
        "kept": 2,
        "kept_same_behavior": 0,
        "searches": 1,
        "founder_wins": 1,
        "best_wins": 3,
        "with_founder_win": 1,
        "with_win": 1,
        "beat_founders": 1,
        "mutations": 3,
        "improved": 1,
        "worse": 1,
        "tied": 1,
        "recovered": 2,
        "lost": 2,
    }
    sample[4]["behavior"] = "same"
    sample.append({**row(7, "mutate", [42, 43], 5), "behavior": "same"})
    assert discovery._progress(sample)["kept_same_behavior"] == 2
    sample[0]["successes"] = 0
    with pytest.raises(ValueError, match="Credited"):
        discovery._progress(sample)
