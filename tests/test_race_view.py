from report import diagnostics, race_eval, race_view, standalone
from search import logs
from tests.test_race import group


def test_screening_explorer_keeps_program_slots_and_distinguishes_charged_from_visible(
    tmp_path, monkeypatch
):
    folder = tmp_path / "results"
    folder.mkdir()
    g = group(3)
    g["checkpoints"] = [1, 1]
    plan = {"groups": [g], "panels": {g["task"]: list(range(40))}, "boards": []}
    logs.write(tmp_path / "plan.json", plan)
    monkeypatch.setattr(race_view.race_plan, "PLAN", tmp_path / "plan.json")
    monkeypatch.setattr(race_view.check_race, "verify", lambda *a: {"study": "fixture"})
    trials = [
        {
            "task": "peg",
            "policy": f"p{i}",
            "scene": s,
            "outcome": ["success", "interrupted", "policy_error", "truncated"][s % 4],
        }
        for i in range(1, 4)
        for s in range(40)
    ]
    diagnostics._csv(folder / "trials.csv", trials)
    diagnostics._csv(
        tmp_path / "proposals.csv",
        [
            {
                "job": "x",
                "slot": s,
                "origin": "live",
                "policy": f"p{s}",
                "operation": "initialize",
                "status": "evaluated" if s <= 3 else "invalid",
                "parent": "",
                "allowed": "",
                "successes": 0,
            }
            for s in range(1, 11)
        ],
    )
    values = {(x["task"], x["policy"], x["scene"]): x["outcome"] for x in trials}
    _, rows = race_eval.outcomes(g, plan["panels"]["peg"], values)
    diagnostics._csv(folder / "choices.csv", rows)
    data = race_view.assemble(tmp_path, tmp_path)
    archive = data["archives"][0]
    assert [s.get("order") for s in archive["slots"]] == [1, 2, 3] + [None] * 7
    assert archive["slots"][0]["result"] == "+?!-" * 10
    for fold in ("X", "Y"):
        choices = archive["decisions"][fold]
        assert choices["two"]["cost"] == 40
        assert choices["two"]["prefix"] == [20] + [0] * 9
        assert choices["race"]["prefix"] == [18, 18, 4] + [0] * 7
        assert choices["all"]["prefix"] == [20] * 3 + [0] * 7
        assert choices["maximum"]["prefix"] == [0] * 10
    html = standalone.page(race_view.TEMPLATE.read_text(), data)
    assert "script-src " in html and "innerHTML" not in html and "fetch(" not in html


def test_measurement_table_cannot_attach_to_a_different_proposal(tmp_path, monkeypatch):
    import pytest

    paired = tmp_path / "uptake" / "results"
    paired.mkdir(parents=True)
    diagnostics._csv(paired / "programs.csv", [{"job": "example", "slot": 4, "policy": "peg"}])
    monkeypatch.setattr(race_view.uptake_eval, "verify_tables", lambda *a: None)
    program = {"slot": 4, "policy": "peg"}
    peg = {"task": race_view.race_plan.PEG, "job": "example", "priority": [program]}
    plan = {"study": race_view.race_plan.ID, "groups": [peg]}
    values = race_view.paired_measurements(tmp_path / "race", plan)
    assert values["example", 4]["policy"] == "peg"
    program["policy"] = "other"
    with pytest.raises(ValueError, match="paired source"):
        race_view.paired_measurements(tmp_path / "race", plan)


def test_shuffle_display_rechecks_the_published_selection_probabilities(tmp_path, monkeypatch):
    import pytest

    directory = tmp_path / "orders"
    directory.mkdir()
    plan = {"study": race_view.race_plan.ID}
    row = {"job": "x", "screen": "Y", "probabilities": '{"2":1.0,"3":0.0}', "expected": 3.0}
    summary = {"overall": {"variable": 0}}
    monkeypatch.setattr(race_view.race_order, "evaluate", lambda *a: ([row], summary))
    diagnostics._json(directory / "summary.json", summary)
    diagnostics._csv(directory / "decisions.csv", [row])
    values, totals = race_view.order_sensitivity(tmp_path, tmp_path, plan)
    assert values["x", "Y"]["probabilities"] == {"2": 1.0, "3": 0}
    assert totals == summary["overall"]
    row["expected"] = 4
    with pytest.raises(ValueError, match="order sensitivity"):
        race_view.order_sensitivity(tmp_path, tmp_path, plan)


def test_transfer_display_recounts_shared_successes_and_refuses_new_winners(tmp_path, monkeypatch):
    import pytest

    f = tmp_path / "portability" / "results"
    f.mkdir(parents=True)
    monkeypatch.setattr(
        race_view.portability_eval, "verify", lambda *a: {"estimates": {"overall": {}}}
    )
    plan = {"study": race_view.race_plan.ID}
    rows = []
    for p in ("p1", "p2"):
        for i in range(200):
            state = "success" if i in (0, int(p[-1])) else "truncated"
            rows.append({"task": "peg", "policy": p, "scene": i, "outcome": state})
    diagnostics._csv(f / "trials.csv", rows)
    base = {
        "job": "group",
        "task": "peg",
        "method": "phase",
        "repetition": "1",
        "screen": "X",
        "wins": "2",
        "missing": "0",
    }
    choices = [
        {**base, "slot": "1", "policy": "p1", "rule": "two", "gain": "0", "loss": "0"},
        {**base, "slot": "2", "policy": "p2", "rule": "race", "gain": "1", "loss": "1"},
    ]
    diagnostics._csv(f / "decisions.csv", choices)
    by_key = {(r["job"], r["screen"], r["rule"]): r for r in choices}
    screen = tmp_path / "race"
    selected, _ = race_view.transfer(screen, plan, by_key)
    assert selected["group", "X", "race"] == {"wins": 2, "gain": 1, "loss": 1, "missing": 0}
    choices[-1]["slot"] = "3"
    with pytest.raises(ValueError, match="frozen choice"):
        race_view.transfer(screen, plan, by_key)
    choices[-1]["slot"] = "2"
    rows[-1]["outcome"] = "success"
    (f / "trials.csv").unlink()
    diagnostics._csv(f / "trials.csv", rows)
    with pytest.raises(ValueError, match="new-start scores"):
        race_view.transfer(screen, plan, by_key)


def test_continuation_display_pairs_both_screens_and_keeps_the_frozen_arm(monkeypatch):
    pairs, fresh = [], {}
    for i, decision in enumerate(("phase", "phase", "fresh")):
        row = {"phase_view": decision, "task": "example", "repetition": i + 1}
        for arm in ("phase", "fresh"):
            key = row[arm + "_job"] = f"{arm}/{i}"
            for fold in ("X", "Y"):
                fresh[key, fold, "two"] = {"wins": 2 if arm == "fresh" else i}
                fresh[key, fold, "race"] = {"wins": int(fold == "Y")}
        pairs.append(row)
    monkeypatch.setattr(race_view.branch_plan, "verify", lambda: pairs)
    data = race_view.continuations({"study": race_view.race_plan.ID}, fresh)
    assert [r["phase_view"] for r in data["pairs"]] == ["phase", "phase", "fresh"]
    totals = data["overall"]
    assert totals["two"]["positions"] == 1200
    assert totals["two"]["wins"] == 6 and totals["two"]["expected"] == 8
    assert totals["race"]["wins"] == totals["race"]["expected"] == 3
    assert all("phase_two" not in p for p in pairs)
