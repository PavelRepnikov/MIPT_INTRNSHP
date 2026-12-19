"""Sanity checks for the independent recount of the secondary study."""

import copy

import pytest

from joint import check
from joint.route import geometry, run
from search import logs


@pytest.mark.parametrize(
    "data,features,index",
    [
        (3, [0] * 8, 3),
        ([1, 10, 7, 9], [0, 10] + [0] * 6, 7),
        ([1, 10, 7, [0, -1, 8, 2]], [-10, 11] + [0] * 6, 8),
    ],
)
def test_decision_reader_matches_compiled_rule(data, features, index):
    assert check.follow(data, features) == geometry.route(data, features) == index


def test_decision_reader_rejects_too_many_splits():
    with pytest.raises(ValueError):
        check.follow([1, 0, [1, 0, [1, 0, 1, 2], 3], 4], [0] * 8)


def test_same_frame_copy_or_stop(tmp_path):
    primary, extension = tmp_path / "a", tmp_path / "b"
    primary.mkdir()
    (primary / "1.bin").write_bytes(b"first")
    run.copy_starts([1], primary, extension)
    run.copy_starts([1], primary, extension)
    (primary / "1.bin").write_bytes(b"second")
    with pytest.raises(ValueError):
        run.copy_starts([1], primary, extension)
    assert (extension / "1.bin").read_bytes() == b"first"


def test_recount_uses_each_held_out_fold_and_all_pairs(tmp_path, monkeypatch):
    folder = tmp_path / "route"
    folder.mkdir()
    monkeypatch.setattr(check, "HERE", tmp_path)
    library = [{"policy": str(i)} for i in range(10)]
    prior = {"data": {"confirm": library}}
    primary = {"layouts": {str(i): str(i) for i in range(512)}}
    lock = {
        "inputs": {},
        "refinement": logs.digest(prior),
        "library": library,
        "plan": {"groups": [{"screen": list(range(512, 768))}], "assessment": list(range(512))},
    }
    outcomes = [
        {"policy": str(i), "wins": 256, "outcomes": "W" * 256, "errors": 0, "win_steps": 25600}
        for i in range(10)
    ]
    candidate = {"tree": 0, "folds": [0] * 4, "fit": outcomes[0], "held": outcomes[0]}
    selection = {
        "fixed": 0,
        "candidates": [{**candidate, "depth": i} for i in range(3)],
        "tree": 0,
        "depth": 1,
    }
    fit = {
        "previous": logs.digest(lock),
        "assignments": 2560,
        "calls": {},
        "layouts": {str(i): str(i) for i in range(512, 768)},
        "data": {
            "programs": outcomes,
            "adaptive": "a",
            "reference": "0",
            "features": [[0] * 8] * 256,
            "selection": selection,
        },
    }
    fixed = {"policy": "0", "outcomes": "W" * 512, "wins": 512}
    setting = {"n": 512, "delta": 0, "gains": 0, "losses": 0, "by_group": [0]}
    evaluation = {
        "layouts": primary["layouts"],
        "assignments": 1536,
        "calls": {},
        "data": {
            "features": [[0] * 8] * 512,
            "routed": [0] * 512,
            "fixed": fixed,
            "adaptive": {**fixed, "policy": "a"},
            "mismatched": [],
            "comparisons": dict.fromkeys(("fixed", "prior", "challenger"), setting),
        },
    }
    earlier = {
        "refine": prior["data"],
        "assessment": {"policies": {"incumbent": fixed, "selected": fixed}},
    }
    logs.write(tmp_path / "refine.json", prior)
    logs.write(tmp_path / "assessment.json", primary)
    logs.write(folder / "registration.json", lock)

    def validate(training, result):
        logs.write(folder / "selection.json", training)
        result = {**result, "previous": logs.digest([logs.digest(training), logs.digest(primary)])}
        logs.write(folder / "assessment.json", result)
        check.route_check(earlier, set(primary["layouts"].values()), {}, False)

    validate(fit, evaluation)
    wrong = copy.deepcopy(evaluation)
    wrong["data"]["routed"][5] = 1
    with pytest.raises(ValueError, match="decisions"):
        validate(fit, wrong)
    wrong = copy.deepcopy(fit)
    wrong["data"]["programs"][2].update({"outcomes": "-" * 256, "wins": 0})
    wrong["data"]["selection"]["candidates"][1]["folds"][1] = 2
    with pytest.raises(ValueError, match="cross-validated"):
        validate(wrong, evaluation)
