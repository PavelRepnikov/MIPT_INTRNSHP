"""The document is a view of released records, never a source of scores."""

import json

import pytest

from evaluator import simulator as sim
from report import diagnostics, main_figures, paper, rank_eval, rank_plan
from search import logs
from tests.test_rank_eval import pair_data


def test_frames_use_only_real_command_indices():
    f = main_figures._frame_numbers
    for steps in (0, 1, 2, 23, 1000):
        clip = {"actions": steps, "events": {}}
        points = [k for k, _ in f(sim.PEG, clip) if k is not None]
        assert points[0] == 0 and points[-1] == steps
        assert points == sorted(set(points))
    clip = {"actions": 80, "events": {"lifted": 35, "frame_lifted": 13}}
    assert f(sim.TOOLHANG, clip)[1] == (13, "First lift")
    assert f(sim.PEG, clip)[1] == (35, "First lift")
    assert f(sim.PEG, {**clip, "actions": 35})[1] == (17, "Midpoint")


def test_supplement_is_recovered_from_frozen_sources_and_assignment_rows(tmp_path, monkeypatch):
    pairs, cases, panels = pair_data()
    plan = {"study": "dev", "panels": panels}
    monkeypatch.setattr(rank_plan, "PLAN", tmp_path / "plan.json")
    monkeypatch.setattr(rank_plan, "CHOICES", tmp_path / "choices.json")
    logs.write(rank_plan.PLAN, plan)
    logs.write(rank_plan.CHOICES, {"pairs": pairs, "plan": logs.digest(plan)})
    rows = rank_eval.comparisons(pairs, cases, panels)
    diagnostics._csv(tmp_path / "pairs.csv", rows)
    diagnostics._csv(
        tmp_path / "trials.csv", [{**r, "events": json.dumps(r["events"])} for r in cases]
    )
    summary = {
        "study": "dev",
        "contrasts": rank_eval.summarize(rows),
        "usage": {"episodes": len(cases)},
    }
    paper.verify_development(tmp_path, summary)
    file = tmp_path / "trials.csv"
    file.write_text(file.read_text().replace("success", "truncated", 1))
    with pytest.raises(ValueError, match="ranking"):
        paper.verify_development(tmp_path, summary)


def test_paper_refuses_to_publish_rehearsal(monkeypatch, tmp_path):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    monkeypatch.setattr(paper.build, "install_style", lambda *a: None)
    monkeypatch.setattr(paper, "generate", lambda *a: True)
    with pytest.raises(ValueError, match="rehearsal"):
        paper.make(tmp_path, None, tmp_path)


def test_overview_places_nonzero_scores_in_repetition_order():
    scores = [
        {"task": t, "method": m, "repetition": str(i), "rate": str(i / 100 if m == "phase" else 0)}
        for t in main_figures.TASKS
        for m in main_figures.STYLE
        for i in (2, 1)
    ]
    figure = main_figures.matrix(scores)
    panels = [ax for ax in figure.axes if ax.images]
    assert len(panels) == 3
    for ax in panels:
        labels = {text.get_position(): text.get_text() for text in ax.texts}
        assert labels[(0, 1)] == "1"
        assert labels[(1, 1)] == "2"
        assert (1, 0) not in labels
        assert list(ax.images[0].get_array()[1]) == [1, 2]


def test_layout_matrix_distinguishes_both_directions_in_panel_order():
    trial = {
        "conditions": {"full": "a", "hide_peg": "b"},
        "role": "selected",
        "job": "peg/17/phase",
        "repetition": 17,
    }
    plan = {"programs": [trial], "panels": {sim.PEG: [6, 5, 4, 3]}}
    cases = [
        {"policy": p, "scene": s, "lost": False, "native": s in wins}
        for p, wins in (("a", [5, 3]), ("b", [4, 3]))
        for s in (3, 4, 5, 6)
    ]
    assert main_figures.paired_layouts(plan, cases)[17].tolist() == [0, 1, 2, 3]
    cases[0]["lost"] = True
    with pytest.raises(ValueError, match="missing"):
        main_figures.paired_layouts(plan, cases)


def test_allocation_figure_counts_all_assignments_and_keeps_multiplicities(tmp_path):
    pairs = [
        {
            "task": t,
            "repetition": i + 1,
            "phase_view": "phase" if i == 0 else "fresh",
            "phase_two": b,
            "fresh_two": 0,
        }
        for t in (sim.PEG, sim.PROCEDURAL)
        for i, b in enumerate((150, 150, 180))
    ]
    freq = main_figures.allocation_distribution(pairs, "two")
    assert freq == {300: 4, 330: 4, 360: 1}
    totals = {
        "wins": {"random_mean": 320, "task_preference": 480, "rule": 300},
        "positions": 12000,
        "allocations": {"total": 9, "below_rule": 0, "equal": 4},
    }
    with pytest.raises(ValueError, match="allocation data"):
        main_figures.allocation(pairs, {"two": {"all": totals}}, tmp_path / "unused.pdf")
