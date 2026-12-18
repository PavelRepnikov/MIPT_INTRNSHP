from recovery import paper
from recovery.subsets import check


def test_separate_intervention_tables_keep_deployment_and_cost_denominators():
    outcome = {
        "success": 2,
        "fault": 1301,
        "grasped": 201,
        "lifted": 185,
        "success_gained": 0,
        "success_lost": 0,
    }
    screen = {
        "proper_subsets": 6,
        "adoptions": dict.fromkeys(check.RULES, 1),
        "full_adoptions": {"gate": {"neither": 1}, "can_omit_site": 0, "smaller_as_good": 0},
        "new_adoptions": 0,
    }
    summaries = {}
    for label in check.LABELS:
        row = {"parent": {"all": outcome}}
        if label != "parent":
            row[label.split("_")[0] + "_full"] = {
                "all": {**outcome, "success_gained": 1, "success_lost": 1}
            }
        summaries[label] = row
    data = {
        "fresh": summaries,
        "screen": dict.fromkeys(check.ARMS, screen),
        "cost": {k: {"executions": {"episodes": n}} for k, n in (("screen", 120), ("test", 2048))},
    }
    repeated = {
        "stages": {
            "test": {
                "executions_completed": 1400,
                "classifications": {"exact": 2047},
                "native_changed": 0,
            },
            "screen": {
                "executions_completed": 114,
                "classifications": {"exact": 117},
                "native_changed": 1,
            },
        }
    }
    intervals = {
        k: {
            m: {"subset_minus_full_pp": 0, "crossed_95_pp": None if m == "success" else [-1, 1]}
            for m in check.METRICS
        }
        for k in check.ARMS
    }
    result = paper.phase_values(data, intervals, repeated)
    for name, n, k in [("MaskRows", 3, 10), ("SubsetRows", 13, 9), ("PhaseEffects", 3, 7)]:
        table = result.split("\\" + name + "}{%\n")[1].split("\n}\n")[0]
        assert len(table.splitlines()) == n
        assert all(len(line.split(" & ")) == k for line in table.splitlines())
    assert r"\newcommand{\ExtraRepeats}{1,514}" in result
    assert r"\newcommand{\ExtraEpisodes}{2,168}" in result
    assert r"\newcommand{\ExtraNative}{1}" in result
    assert "Parent & --- & --- & 2 & --- & --- & 1,301" in result
    assert "Context & $0.00$ & --- & $0.00$ & $[-1.00, +1.00]$" in result


def test_transfer_macros_keep_recipients_and_fallbacks_separate():
    arms = ["draft", "masked", "usual", "context"]
    sample = {
        "valid": 192,
        "distinct": 181,
        "reduced": 12,
        "lost_success": 10,
        "adopt": 2,
        "pair": 5,
        "function": "transport",
        "priority": 37,
        "wins": 1,
        "faults": 0,
        "kept": 1,
        "gained": 0,
        "lost": 0,
        "cleared": 5,
        "new_faults": 1,
        "fault_to_win": 0,
        "fault_to_miss": 5,
    }

    def entries(labels):
        return [
            dict(sample, study=study, arm=a) for study in ("main", "allocation") for a in labels
        ]

    screen = entries(arms)
    screen[0].update(priority=None, function=None, pair=None, adopt=0)
    summary = {
        "screen": screen,
        "fresh": entries(["recipient", *arms]),
        "cost": {
            "screen": {"executions": {"episodes": 17500}},
            "test": {"executions": {"episodes": 2560}},
        },
    }
    repeat = {
        "stages": {
            "test": {
                "executions_completed": 1504,
                "native_changed": 0,
                "classifications": {"exact": 1063},
            }
        }
    }
    result = paper.transfer_values(summary, repeat)
    for name, n in (("TransferChoices", 8), ("TransferResults", 10)):
        data = result.split("\\" + name + "}{%\n")[1].split("\n}\n")[0]
        assert len(data.splitlines()) == n
        assert all(len(line.split(" & ")) == 11 for line in data.splitlines())
    assert r"Allocation & Ordinary & 192 & 181 & 12 & 10 & 2 & 5 & \fn{transport}" in result
    assert "Main & Draft & 192 & 181 & 12 & 10 & 0 & --- & ---" in result
    assert r"\newcommand{\TransferRepeats}{1,504}" in result
    assert r"\newcommand{\TransferScreen}{17,500}" in result


def test_case_decision_uses_only_the_new_panel_and_separates_retention_from_conversion():
    from recovery.confirmation import check as cc
    from recovery.confirmation import example

    discovery = example.verify()

    def trial(value):
        return {
            "outcome": value,
            "motion": "m",
            "steps": "10",
            "prefix": "m",
            "exception": "KeyError",
            "line": "151",
        }

    first = [trial("success"), trial("policy_error")]
    after = [trial("truncated"), trial("success")]
    result = {
        "primary": False,
        "programs": {k: cc.compare(first, first if k == "parent" else after) for k in cc.ROLES},
        "cost": {"test": {"executions": {"episodes": 8}}},
    }
    repeat = {
        "stages": {
            "test": {
                "executions_completed": 8,
                "classifications": {"exact": 7},
                "native_changed": 1,
            }
        }
    }
    macros = paper.case_values(discovery, result, repeat)
    for name, n, k in [("CaseResults", 8, 14), ("CaseIntervals", 4, 7)]:
        table = macros.split("\\" + name + "}{%\n")[1].split("\n}\n")[0]
        assert len(table.splitlines()) == n
        assert all(len(line.split(" & ")) == k for line in table.splitlines())
    assert r"\newcommand{\CaseDecision}{failed}" in macros
    assert r"\newcommand{\CaseChanged}{1}" in macros
    assert "Perception & 1 & 1 & 1 & 0 & 0 & 0 & 10" in macros
    assert "Perception & 1 & 0 & 0 & 1 & 1 & 0 & 1" in macros
    assert "Perception & 0/2 & $[0.00, 65.76]$ & 0/1 & $[0.00, 79.35]$ & 1/1" in macros
    result["programs"] = {
        k: cc.compare(first, first[:1] + [trial("interrupted")]) for k in cc.ROLES
    }
    result["primary"] = None
    assert r"\newcommand{\CaseDecision}{could not be assessed}" in paper.case_values(
        discovery, result, repeat
    )


def test_distance_rows_use_the_same_starts_for_both_comparisons():
    import pytest

    counts = {
        "matched": {"closer": 1, "tied": 2, "farther": 8},
        "complete": {"closer": 7, "tied": 4, "farther": 0},
    }
    groups = {key: {"all": counts} for key in check.ARMS}
    result = paper.distance_values(groups)
    assert "Ordinary & 11 & 1 / 2 / 8 & 7 / 4 / 0" in result
    counts["matched"]["closer"] += 1
    with pytest.raises(ValueError, match="distance counts"):
        paper.distance_values(groups)


def test_costs_include_survey_time_and_count_shared_executions_only_once():
    import pytest

    def original(n, seconds):
        return {
            "positions": 300,
            "executions": {"episodes": n, "actions": n * 10},
            "timing": {"active_s": seconds},
        }

    def repeat(n, seconds):
        return {
            "stages": {
                "test": {
                    "comparisons": n,
                    "executions_completed": n - 1,
                    "timing": {"active_s": seconds},
                }
            }
        }

    main = {"survey": {"timing": {"active_s": 900}}, "test": original(7, 1800)}
    follow = {"test": original(5, 2700)}
    totals = paper.combined_cost([(main, repeat(7, 1800)), (follow, repeat(5, 900))])
    assert r"\newcommand{\StudyExecutions}{12}" in totals
    assert r"\newcommand{\StudyCommands}{120}" in totals
    assert r"\newcommand{\StudyHours}{1.50}" in totals
    assert r"\newcommand{\StudyRepeats}{10}" in totals
    assert r"\newcommand{\StudyRepeatHours}{0.75}" in totals
    with pytest.raises(ValueError, match="verified record count"):
        paper.combined_cost([(main, repeat(6, 90))])
    with pytest.raises(ValueError, match="all studies verified"):
        paper.combined_cost([(follow, {"stages": {}})])
