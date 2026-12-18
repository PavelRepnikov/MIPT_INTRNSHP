from collections import Counter

import pytest

from guard import census, common, planning
from guard import protocol as study
from guard.case import design
from search import logs


def test_draws_and_census_exclusions_are_reproducible():
    table = logs.read(census.INDEX)
    plan = study.schedule(table)
    assert plan == study.schedule(table)
    assert len(set(plan["nominees"])) == len(plan["controls"]) == 52
    assert len(plan["nominees"]) == 123
    new = set(plan["survey"] + plan["test"])
    assert len(new) == 256 + 1536
    assert not new.intersection(common.previous_seeds())
    assert not new.intersection(design.schedule()["scenes"])
    assert all(study.historical()[int(s)] == l for s, l in plan["controls"].items())


def test_budget_for_every_realized_sample_and_shared_assignments():
    assert planning.budget(0)["layouts"] == 0 and planning.budget(0)["calls"] == 0
    for n in range(1, 25):
        budget = planning.budget(n)
        assert 0 < budget["layouts"] <= 1536 and not budget["layouts"] % 8
        assert budget["calls"] == 8 * n <= 192
        assert budget["diagnostics"] == 96 * n <= 2304
        assert budget["assessment"] == 5 * n * budget["layouts"] <= 48000
        assert budget["layouts"] == 1536 or 5 * n * (budget["layouts"] + 8) > 48000
    with pytest.raises(ValueError):
        planning.budget(25)


def panels(copies):
    fresh = []
    for target, square, n in ((1, 0, 1), (1, 1, 1), (0, 1, 3), (0, 0, 2)):
        for _ in range(n * copies):
            fresh.append(
                {"seed": len(fresh), "available": {"target": bool(target), "square": bool(square)}}
            )
    return fresh


def test_sampling_is_balanced_and_each_nominated_win_is_individually_covered():
    originals = [1000 + i % 20 for i in range(123)]
    for k in (1, 2, 3, 4, 5):
        data = panels(k)
        active = {r["seed"] for r in data}
        group = planning.assign(data, originals, active)
        assert len(group["chunks"]) == min(k, 4)
        counts = Counter(group["panel_group"])
        assert max(counts.values()) - min(counts.values()) <= 1
        assert len({s for seq in group["chunks"] for s in seq}) == min(k, 4) * 7
        for seq, nominee in zip(group["panels"], originals, strict=True):
            assert nominee in seq and len(set(seq)) == 8
            observed = Counter(
                (data[s]["available"]["target"], data[s]["available"]["square"])
                for s in seq
                if s != nominee
            )
            assert observed == {
                (True, False): 1,
                (True, True): 1,
                (False, True): 3,
                (False, False): 2,
            }
    with pytest.raises(ValueError, match="coverage"):
        planning.assign(panels(1), [1001], set(range(6)))


def test_priority_cap_and_randomized_adjacent_request_pairs():
    full = list(range(1, 124))
    eligible = full[::3]
    selected = planning.admission(full, eligible)
    assert len(set(selected)) == 24 and set(selected) <= set(eligible)
    assert planning.admission(list(reversed(full)), list(reversed(eligible))) == selected
    pairs = planning.pairs(selected)
    assert pairs == planning.pairs(selected)
    for i in range(1, 5):
        batch = [p["slot"] for p in pairs if p["round"] == i]
        assert len(batch) == 24 and set(batch) == set(selected)
    assert {tuple(row["order"]) for row in pairs} == {("open", "focused"), ("focused", "open")}


W = "success"
F = "policy_error"
M = "truncated"
ORIGINAL = [W, W, F, F, M, M, M, M]


@pytest.mark.parametrize(
    ("after", "expected"),
    (
        ([M, W, W, W, M, M, M, M], "lost_success"),
        ([W, W, W, M, M, F, F, M], "no_reduction"),
        ([W, W, M, M, M, M, M, "interrupted"], "unavailable"),
        ([W, W, M, M, M, M, M], "unavailable"),
        ([W, W, M, M, M, M, M, "invalid_action"], "adopt"),
    ),
)
def test_preservation_is_paired_and_fewer_faults_are_mandatory(after, expected):
    assert planning.gate(ORIGINAL, after) == expected


def test_choices_and_guard_after_selection_are_separate_and_ties_use_earliest():
    rows = {
        f"{rule}{i}": {"policy": rule + str(i), "outcomes": ORIGINAL}
        for rule in planning.RULES
        for i in range(1, 5)
    }
    rows["open1"]["outcomes"] = [W, W, M, M, M, M, M, M]
    rows["open3"]["outcomes"] = [W, W, W, F, M, M, M, M]
    rows["open4"]["outcomes"] = [W, W, W, F, M, M, M, M]
    rows["wrapped3"]["outcomes"] = [M, W, W, F, M, M, M, M]
    rows["wrapped2"]["outcomes"] = [W, W, W, M, M, M, M, M]
    answer = planning.choose(ORIGINAL, rows)
    assert answer == {"open": 3, "wrapped": 2, "focused": 0}
    deployment = planning.deploy("source", answer, rows)
    assert deployment["post"] == ("wrapped3", "wrapped3")
    assert deployment["focused"] == ("parent", "source")
    schedule = planning.test_order([4, 8], {4: deployment, 8: deployment})
    assert len(schedule) == 2
    for row in schedule:
        assert len(row["programs"]) == 4
        assert {k["policy"] for k in row["programs"]} == {"source", "wrapped2", "wrapped3", "open3"}
