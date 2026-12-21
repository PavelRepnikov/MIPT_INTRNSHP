from copy import deepcopy

import pytest

from lessons import cache_case


def test_cache_case_excludes_other_stages_and_distinguishes_unavailable_data():
    name = "assembly-report-04"
    key = name + ".1"
    rows = {
        name: {
            "versions": [{"v": 1, "name": key}],
            "execution": {"layout": 1},
            "fields": {"1": {"cap": {"called_steps": 3}}},
            "diagnostics": {key: {"fields_status": "matched"}},
        },
        "assembly-report-05": {"versions": []},
        "assembly-report-06": {"versions": []},
    }
    files = {"search/repeat-03/fork/assembly/seal.json": {"data": {"rows": rows}}}
    trials = [
        {
            "stage": "fork",
            "repeat": "3",
            "version": key,
            "index": str(i),
            "record": str(i),
            "outcome": "policy_error",
            "worker_error": "CandidateExited",
            "steps": "4",
            "policy_seconds": "3.21",
        }
        for i in range(6)
    ]
    trials += [{**trials[1], "stage": "validation", "outcome": "success"}]
    clock = {
        "cases": [
            {"record": "1", "ticks": [0, 25], "ticks_per_s": 100, "matched": 1, "status": "exit"}
        ]
    }
    (case,) = list(cache_case.rows(files, trials, clock))
    assert (case["losses"], case["wins"], case["index"]) == (6, 0, 1)
    assert (case["insert"], case["cap"], case["wall"], case["cpu"]) == (0, 3, 3.21, 0.25)
    rows[name]["diagnostics"][key]["fields_status"] = "diverged"
    with pytest.raises(ValueError):
        list(cache_case.rows(files, trials))
    del rows[name]["fields"]
    (case,) = list(cache_case.rows(files, trials))
    assert case["cap"] is None and case["cpu"] is None
    other = deepcopy(trials)
    other[1]["index"] = "2"
    with pytest.raises(ValueError):
        list(cache_case.rows(files, other))
