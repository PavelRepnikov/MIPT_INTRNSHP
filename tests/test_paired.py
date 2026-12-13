"""A matched seed contributes exactly once even with two starting controllers."""

import json
from pathlib import Path

import pytest

from experiments import paired, records
from experiments.__main__ import dispatch, parser


def _run(name, scores):
    methods = ["phase", "clearance"]
    spec = {
        "id": name,
        "peg_start": name,
        "methods": methods,
        "seeds": [2, 1],
        "tasks": {"test": {"search": [0], "validation": [1], "research": [2, 3, 4, 5]}},
        "slots": 2,
        "checkpoints": [1, 2],
    }
    manifest = {"spec": spec, "model": "numeric", "code": {"search": "impl"}}
    jobs = []
    for seed, pair in enumerate(scores, 1):
        for method, rate in zip(methods, pair, strict=True):
            jobs.append(
                {
                    "task": "test",
                    "method": method,
                    "seed": seed,
                    "research_rate": rate,
                    "validation_rate": float(rate == 1),
                    "auc": 0.25,
                    "usage": {"interrupted": 0},
                    "founders": [f"{name}/{seed}"],
                    "resets": {"0": "matched"},
                }
            )
    return manifest, {"jobs": jobs}


@pytest.fixture
def blocks(monkeypatch):
    inputs = {
        "a": _run("forward", [(0, 1), (0.25, 0)]),
        "b": _run("short", [(0.75, 0), (0.75, 1)]),
    }
    inputs["b"][1]["jobs"].reverse()
    inputs["b"][0]["spec"]["seeds"].reverse()
    monkeypatch.setattr(records, "results", lambda path: inputs[str(path)])
    return list(inputs.values())


def test_difference_of_seed_means_before_resampling(blocks, capsys):
    data = paired.paired([Path("a"), Path("b")], "clearance")
    assert data["seeds"] == [1, 2]
    single = data["experiments"]["forward"]["differences"]["phase"]["research_rate"]
    assert single["wins"] == single["losses"] == 1
    assert single["values"] == [1, -0.25]
    stats = data["overall"]["differences"]["phase"]["research_rate"]
    assert stats["n"] == 2 and stats["values"] == [0.125, 0]
    assert stats["mean"] == 0.0625
    assert stats["wins"] == stats["ties"] == 1 and stats["losses"] == 0
    assert stats["ci95"] == [0.0, 0.125]
    assert "**Overall**" in paired.markdown(data)
    dispatch(parser().parse_args(["paired", "a", "b", "--method", "clearance", "--json"]))
    assert data == json.loads(capsys.readouterr().out)
    reversed_data = paired.paired(["b", "a"], "phase", "test")
    assert reversed_data["overall"]["differences"]["clearance"]["research_rate"]["mean"] == -0.0625


def test_single_run_and_charged_zero(blocks):
    blocks[0][1]["jobs"][0].update(resets={})
    data = paired.paired(["a"], "clearance")
    assert data["overall"] == data["experiments"]["forward"]
    assert data["overall"]["methods"]["phase"]["research_rate"]["values"][0] == 0
    assert "**Overall**" not in paired.markdown(data)


@pytest.mark.parametrize(
    ("issue", "error"),
    [
        ("seed", "matching"),
        ("panels", "matching"),
        ("budget", "matching"),
        ("duplicate", "one completed"),
        ("missing", "one completed"),
        ("interruption", "Incomplete"),
        ("founders", "starting programs"),
        ("resets", "Unmatched"),
        ("cross_run_resets", "Unmatched"),
        ("replay", "repeated"),
        ("implementation", "implementation"),
        ("start", "Repeated numerical"),
    ],
)
def test_incompatible_inputs_cannot_be_pooled(blocks, issue, error):
    other, results = blocks[1]
    spec = other["spec"]
    jobs = results["jobs"]
    if issue == "seed":
        spec["seeds"][0] = 3
    if issue == "panels":
        spec["tasks"]["test"]["search"][0] = 8
    if issue == "budget":
        spec["slots"] += 1
    if issue == "duplicate":
        jobs.append(jobs[0])
    if issue == "cross_run_resets":
        for job in jobs:
            job["resets"] = {"0": "internally consistent but a different starting state"}
    if issue == "missing":
        jobs.pop()
    if issue == "interruption":
        jobs[0]["usage"]["interrupted"] = 1
    if issue == "founders":
        jobs[0]["founders"] = ["other"]
    if issue == "resets":
        jobs[0]["resets"]["0"] = "other"
    if issue == "replay":
        spec["id"] = "forward"
    if issue == "implementation":
        other["code"]["search"] = "different"
    if issue == "start":
        spec["peg_start"] = "forward"
    with pytest.raises(ValueError, match=error):
        paired.paired(["a", "b"], "clearance")


def test_requires_unambiguous_task_and_method(blocks):
    with pytest.raises(ValueError, match="method"):
        paired.paired(["a"], "unknown")
    with pytest.raises(ValueError, match="does not include"):
        paired.paired(["a"], "phase", "missing")
    blocks[0][0]["spec"]["tasks"]["other"] = {}
    with pytest.raises(ValueError, match="--task"):
        paired.paired(["a"], "phase")
