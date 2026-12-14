"""Cross-check the paper's published inputs without a GPU, network or LaTeX."""

import csv
import json
from pathlib import Path

import pytest

from benchmarks import peg_edits, peg_factorial, peg_reobserve
from report import build, edits, opening, verify
from search import logs


def test_published_fixed_panel_scores_and_costs():
    data = build.DATA
    costs = json.loads((data / "peg-costs.json").read_text())
    for name in ("factorial", "edits", "reobserve", "square"):
        measured = logs.read(data / f"peg-{name}.json")
        cells = measured["cells"]
        if name == "edits":
            record = logs.read(data / "peg-edits-plan.json")
            plan, _ = peg_edits._prepare(peg_edits.design(), record["observations"])
            assert plan == record["plan"]
            assert measured["design"] == logs.digest(plan)
            primary = logs.read(data / "peg-edits-observed.json")
            assert primary["charged"] == primary["completed"] + 1 == 272
            assert primary["design"] == measured["design"]
            assert primary["bounds"] == edits.bounds(plan, primary["cells"], primary["missing"])
            assert costs["edits"]["commands"] == primary["commands"]
            assert primary["commands"] + primary["completed"] == primary["states"]
            for key, row in primary["cells"].items():
                missing = key == primary["missing"]["program"]
                solved = cells[key]["solved"]
                if missing:
                    solved = [s for s in solved if s != primary["missing"]["scene"]]
                assert row["observed"] == 8 - missing
                assert row["solved"] == solved
            scores = peg_edits.contrasts(plan, cells)
            name = "edits-verification"
        elif name == "reobserve":
            primary = logs.read(data / "peg-reobserve-observed.json")
            bounds = opening.observed(primary, measured)
            assert bounds["completed"] + 1 == bounds["charged"] == 224
            assert sum(c["actions"] for c in primary["cells"].values()) == costs[name]["commands"]
            scores = peg_reobserve.contrasts(cells)
            name = "reobserve-verification"
        elif name == "square":
            scores = peg_reobserve.contrasts(cells)
        else:
            scores = peg_factorial.contrasts(cells)
        assert scores == measured["contrasts"]
        assert sum(c["actions"] for c in cells.values()) == costs[name]["commands"]
        assert sum(c["episodes"] for c in cells.values()) == costs[name]["episodes"]
    assert sum(x["commands"] for x in costs.values()) == 856179
    assert sum(x["episodes"] for x in costs.values()) == 8768
    assert costs.pop("edits-verification")["episodes"] == 272
    assert costs.pop("adaptive-interrupted")["episodes"] == 1632
    assert costs.pop("reobserve-verification")["episodes"] == 224
    assert sum(x["episodes"] for x in costs.values()) == 6640


def test_report_tables_match_research_success_and_validation_selection():
    data = build.DATA
    tables = build.tables(data)
    for name in ("scoreRows", "seedRows", "adaptiveRows", "adaptiveSeeds", "costRows"):
        assert tables.count("\\" + name) == 1
    for start in (*build.STARTS, "adaptive-forward", "adaptive-short"):
        with (data / f"peg-{start}-runs.csv").open() as source:
            runs = list(csv.DictReader(source))
        with (data / f"peg-{start}-checkpoints.csv").open() as source:
            checkpoints = list(csv.DictReader(source))
        assert len(checkpoints) == len(runs) * 3 == (72 if "adaptive" in start else 45)
        for run in runs:
            group = [
                c for c in checkpoints if (c["method"], c["seed"]) == (run["method"], run["seed"])
            ]
            assert sorted(int(c["charged"]) for c in group) == [8, 24, 48]
            assert max(float(c["best"]) for c in group) == float(run["validation_rate"])


def test_build_rejects_an_unrecognized_archive(tmp_path):
    path = tmp_path / "icml.zip"
    path.write_bytes(b"not the pinned style")
    with pytest.raises(ValueError, match="pinned"):
        build.install_style(tmp_path, path)
    assert list(Path(tmp_path).iterdir()) == [path]


def test_published_numerical_evidence():
    original = verify.verify(sensitivity=True)
    first = original.pop("sensitivity")
    assert first["layouts"] == list(range(44, 52))
    phase = first["differences"]["phase"]
    assert phase["joint_percentiles"] == [0.1875, 0.4625]
    assert min(phase["leave_one_out"]) == 22 / 70
    assert max(phase["leave_one_out"]) == 27 / 70
    assert max(first["differences"]["random"]["leave_one_out"]) == -0.10
    assert original == {
        "searches": 30,
        "proposals": 180,
        "search_trials": 1440,
        "search_program_scene_pairs": 352,
        "panel_assignments": 600,
        "panel_program_scene_pairs": 152,
        "repeat_panel_assignments": 448,
        "selected_programs": 12,
    }
    adaptive = verify.verify("peg-adaptive", "adaptive", sensitivity=True)
    second = adaptive.pop("sensitivity")
    assert second["layouts"] == [16, 18, 19, 20, 21, 22, 40, 41]
    random = second["differences"]["random"]
    assert random["by_layout"] == [-0.125, 0.125] + [0.0] * 6
    assert random["leave_one_out"] == [2 / 112, -2 / 112] + [0.0] * 6
    clearance = second["differences"]["clearance"]
    assert clearance["joint_percentiles"] == [-18 / 128, 0.0]
    assert clearance["leave_one_out"] == [0.0] + [-5 / 112] * 7
    assert adaptive == {
        "searches": 48,
        "proposals": 288,
        "search_trials": 2304,
        "search_program_scene_pairs": 480,
        "panel_assignments": 960,
        "panel_program_scene_pairs": 208,
        "repeat_panel_assignments": 752,
        "selected_programs": 16,
    }


def test_sensitivity_preserves_paired_starts_and_layouts():
    # Opposite differences on the two starts cancel for every paired draw.
    methods = ["a", "b"]
    seeds = [1, 2]
    panels = {
        (start, seed, method): {1: int(i == j), 2: int(i != j)}
        for i, start in enumerate(build.STARTS)
        for seed in seeds
        for j, method in enumerate(methods)
    }
    data = verify._sensitivity(panels, methods, seeds, "a")
    assert data["differences"]["b"]["joint_percentiles"] == [0, 0]
    panels[("short", 2, "b")] = {1: 0, 3: 1}
    with pytest.raises(ValueError, match="identical scoring panels"):
        verify._sensitivity(panels, methods, seeds, "a")


def test_original_forward_run_keeps_one_attempt_unobserved(tmp_path):
    rows = verify.forward_scores(interrupted=True)
    incident = build.DATA / "peg-adaptive-interruption.json"
    assert len(rows) == 24
    assert [r["key"] for r in rows if r["interrupted"]] == [logs.read(incident)["job"]]
    (tmp_path / incident.name).symlink_to(incident)
    folder = tmp_path / "interrupted"
    folder.mkdir()
    for file in (build.DATA / "interrupted").glob("peg-adaptive-forward-*.csv"):
        if not file.name.endswith("-search.csv"):
            (folder / file.name).symlink_to(file)
            continue
        with file.open() as stream:
            records = list(csv.DictReader(stream))
        (missing,) = (r for r in records if not r["outcome"])
        missing["actions_hash"] = "1" * 64
        with (folder / file.name).open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)
    with pytest.raises(ValueError, match="missing observation"):
        verify.forward_scores(data=tmp_path, interrupted=True)


def test_recovery_recomputes_both_selection_histories(tmp_path):
    assert verify.recovery() == {
        "charged": 1632,
        "recorded": 1631,
        "changed_episodes": 8,
        "changed_selections": 0,
    }
    for path in [
        *build.DATA.glob("peg-adaptive-forward-*.csv"),
        build.DATA / "peg-adaptive-interruption.json",
        build.DATA / "interrupted",
    ]:
        (tmp_path / path.name).symlink_to(path)
    reference = "peg-adaptive-recovery.json"
    saved = logs.read(build.DATA / reference)
    saved["changed_descendants"] = []
    logs.write(tmp_path / reference, saved)
    with pytest.raises(ValueError, match="changed descendants"):
        verify.recovery(tmp_path)


@pytest.mark.parametrize(
    ("name", "field", "new", "problem"),
    [
        ("decisions", "draw", "0.001", "draw"),
        ("decisions", "votes", "4", "votes"),
        ("search", "clearance", "not_blocked", "clearance checks"),
        ("search", "outcome", "success", "search wins"),
        ("lineage", "grip_fraction", "0.123", "proposal"),
        ("panels", "reset_hash", "changed", "reset"),
        ("panels", "actions_hash", "3" * 64, "repeated actions"),
        ("runs", "ik_calls", "0", "IK"),
        ("runs", "auc", "0.123", "metrics"),
    ],
)
def test_offline_verification_rejects_changed_evidence(tmp_path, name, field, new, problem):
    target = f"peg-forward-{name}.csv"
    for path in [*build.DATA.glob("peg-forward-*.csv"), build.DATA / "peg-paired.json"]:
        if path.name != target:
            (tmp_path / path.name).symlink_to(path)
    with (build.DATA / target).open() as stream:
        rows = list(csv.DictReader(stream))
    rows[0][field] = new
    with (tmp_path / target).open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match=problem):
        verify.verify(data=tmp_path)


def test_offline_verification_rejects_replaced_parent(tmp_path):
    # Change both tables together, preserving their agreement but breaking the archive draw.
    for path in [*build.DATA.glob("peg-forward-*.csv"), build.DATA / "peg-paired.json"]:
        target = tmp_path / path.name
        if not path.name.endswith(("-decisions.csv", "-lineage.csv")):
            target.symlink_to(path)
            continue
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
        third = next(r for r in rows if r["slot"] == "3")
        third["parent"] = "2" if third["parent"] == "1" else "1"
        with target.open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    with pytest.raises(ValueError, match="archive parent"):
        verify.verify(data=tmp_path)
