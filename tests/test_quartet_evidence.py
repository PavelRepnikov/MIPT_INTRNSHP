"""Audit coverage and the predeclared selection of examples."""

import pytest

from quartet import movies, protocol, replay
from study import design, workflow


def examples():
    plan = protocol.schedule(demo=True)
    branches = [j.key for j in design.jobs(plan)]
    # Only the second W deployment can win under the founder rule.
    groups = [{"jobs": branches, "methods": {"rule": {"deployed": [0, 0, 144, 0, 0, 0, 0, 0]}}}]
    test = {}
    for job in branches:
        test[job] = {
            "policy": job,
            "slot": 4,
            "checkpoint": 5,
            "trials": [
                {"outcome": x, "scene": s}
                for s, x in [
                    (95, "interrupted"),
                    (84, "policy_error"),
                    (42, "success"),
                    (3, "truncated"),
                    (2, "success"),
                ]
            ],
        }
    return {"manifest": {"identity": {"plan": plan}}, "selection": {"groups": groups}, "test": test}


def test_examples_use_schedule_order_deployment_first_and_label_fallback():
    data = examples()
    result = movies.select(data)
    assert result["fresh"]["fallback"] and result["fresh"]["rep"] == 1
    assert not result["wrist"]["fallback"] and result["wrist"]["rep"] == 2
    assert result["wrist"]["failure"]["scene"] == 84 and result["wrist"]["success"]["scene"] == 42
    for job, panel in data["test"].items():
        if job.endswith("wrist"):
            panel["trials"] = panel["trials"][:2]
    assert movies.select(data)["wrist"] is None


def test_reproduction_binds_seals_and_matches_all_episodes(tmp_path, monkeypatch):
    data = examples()
    data["stages"] = {s: {"seal": {"id": s}, "counts": {"episodes": 5}} for s in workflow.STAGES}
    root, cache = tmp_path / "sealed", tmp_path / "rerun"
    requests = []
    monkeypatch.setattr(replay.repeat, "collect", lambda *a: requests.append(a[3]))
    with pytest.raises(ValueError, match="outside"):
        replay.collect(data, root, root / "bad", None, 2)
    replay.collect(data, root, cache, None, 2)
    assert requests == ["observer", *workflow.STAGES]
    data["stages"]["validation"]["seal"]["changed"] = True
    with pytest.raises(ValueError, match="Different source"):
        replay.collect(data, root, cache, None, 2)
    stats = {
        "stages": {s: {"comparisons": 5} for s in workflow.STAGES},
        "calibration": {"all": {"episodes": 5}},
    }
    replay.coverage(data, stats)
    stats["stages"]["test"]["comparisons"] = 4
    with pytest.raises(ValueError, match="Incomplete"):
        replay.coverage(data, stats)
