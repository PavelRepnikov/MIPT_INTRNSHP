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
