"""Pickup discovery, routing and isolated execution without live proposals."""

import itertools
from contextlib import closing
from dataclasses import asdict

import numpy as np
import pytest

from evaluator import sandbox
from evaluator import simulator as sim
from joint import design, measure
from joint.grip import controller, run, search
from joint.grip import design as d
from joint.grip.controller import Grasp
from joint.pace import design as pace
from joint.route.run import signature
from search import logs


@pytest.mark.parametrize(
    "values",
    [
        (True, 0, 80, 2),
        (17, 0, 80, 2),
        (32, -46, 80, 1),
        (35, 41, 95, 2),
        (60, 1, 121, 3),
        (55, 10, 99, 0),
        (62, 2, 100, 11),
    ],
)
def test_grip_bounds(values):
    with pytest.raises(ValueError):
        Grasp(*values)


def test_nominal_reach_and_volume_use_original_measured_pickup():
    pose = np.eye(4)
    pose[0, 3] = 0.06
    half = np.array([0.1, 0.025, 0.025])
    assert controller.dimensions(pose, half) == (500, 617)
    tests = [(1, 617, "far"), (0, 500, "large")]
    assert controller.pickup_choice(pose, half, tests, "parent") == "parent"
    half[0] = 0.101
    assert controller.pickup_choice(pose, half, tests, "parent") == "large"
    pose[0, 3] += 0.001
    assert controller.pickup_choice(pose, half, tests, "parent") == "far"
    assert controller.pickup_choice(pose, half, tests[::-1], "parent") == "large"


def test_matched_misses_preserve_order_skip_faults_and_consume_each_success_once():
    scenes = [21, 22, 23, 24, 25, 26, 27]
    x = [[540, 650], [500, 600], [520, 650], [520, 660], [520, 670], [540, 650], [0, 0]]
    assert search.pairs(scenes, x, "WE--W-W") == [23, 21, 24, 25, 26, 27]
    with pytest.raises(ValueError):
        search.pairs(scenes, x, "-------")


def fake_row(slot, outcomes):
    return {
        "slot": slot,
        "outcomes": outcomes,
        "errors": outcomes.count("E"),
        "win_steps": 94 * outcomes.count("W"),
        "wins": outcomes.count("W"),
    }


def test_numerical_screen_is_repeatable_and_keeps_specialists_and_coverage():
    groups = search.upper([[100 + i, 800 - i] for i in range(80)])
    assert groups == [list(reversed(range(60, 80))), list(range(20))]
    for seed in range(5):
        history = [{**fake_row(0, "-W" * 40), "grasp": None}]
        for i in range(1, search.SLOTS):
            item = search.propose(history, groups, seed)
            assert item == search.propose(history, groups, seed)
            if i <= search.DRAWS:
                assert item["parent"] is None
            else:
                parent = history[item["parent"]]["grasp"] or asdict(controller.ORIGINAL)
                assert 1 <= sum(v != parent[k] for k, v in item["grasp"].items()) <= 2
            pattern = "-" * (i - 1) + "W" + "-" * (80 - i)
            history.append({**item, **fake_row(i, pattern)})
        assert len({Grasp(**r["grasp"]) for r in history[1:]}) == search.SLOTS - 1
        slots = search.library(history, groups)
        assert slots[0] == 0 and len(set(slots)) == len(slots) == 7


def test_two_branches_recover_disjoint_misses_and_hold_equality():
    x = [[450, 700]] * 5 + [[471, 720]] * 4 + [[431, 795]] * 4
    rows = [
        fake_row(0, "W" * 5 + "-" * 8),
        fake_row(3, "-" * 5 + "W" * 4 + "-" * 4),
        fake_row(7, "-" * 9 + "W" * 4),
    ]
    rules = search.fit(x, rows)
    assert rules["fixed"] == search.constant(0)
    assert [search.choose(rules["double"], a) for a in x] == [0] * 5 + [3] * 4 + [7] * 4
    assert sum(search.choose(rules["single"], a) != 0 for a in x) == 4


def test_rule_optimizer_matches_brute_force_including_faults_and_branch_order():
    rng = np.random.default_rng(815)
    x = [[v, r] for v, r in itertools.product((481, 491, 504), (761, 768, 771))] * 3
    for _ in range(4):
        rows = [fake_row(i, "".join(rng.choice(["W", "-", "E"], len(x)))) for i in range(3)]
        fitted = search.fit(x, rows)
        exact = {}
        for order in [(0,), (1,), (0, 1), (1, 0)]:
            grid = ((480, 490, 500), (760, 765, 770))
            for cuts in itertools.product(*(grid[k] for k in order)):
                for edits in itertools.product((1, 2), repeat=len(order)):
                    tests = [list(t) for t in zip(order, cuts, edits, strict=True)]
                    labels = [
                        next((i for i, (k, t, _) in enumerate(tests) if a[k] > t), len(tests))
                        for a in x
                    ]
                    if any(labels.count(i) < search.MINIMUM for i in range(len(order) + 1)):
                        continue
                    slots = [edits[i] if i < len(order) else 0 for i in labels]
                    y = [rows[j]["outcomes"][i] for i, j in enumerate(slots)]
                    value = (-y.count("W"), y.count("E"), len(y) - slots.count(0), tests)
                    n = len(order)
                    exact[n] = min(exact.get(n, value), value)
        assert fitted["single"]["tests"] == exact[1][-1]
        assert fitted["double"]["tests"] == exact[2][-1]


def test_preference_favors_parent_on_a_tie_even_if_other_wins_were_faster():
    rows = {k: fake_row(0, "W-") for k in search.MODES}
    rows["fixed"]["win_steps"] -= 1
    assert search.preferred(rows) == "parent"
    rows["double"] = fake_row(1, "WW")
    assert search.preferred(rows) == "double"


def test_panels_are_fresh_and_include_no_exploratory_repeat():
    plan = d.panels()
    assert plan == d.panels()
    panels = [set(design.panels(plan, stage)) for stage in d.STAGES]
    assert len(set.union(*panels)) == sum(map(len, panels)) == d.MINE + d.FIT + d.VALIDATE + d.TEST
    seen = set(map(int, logs.read(d.REHEARSAL)["layouts"]))
    for stage in pace.STAGES:
        seen.update(design.panels(logs.read(pace.LOCK)["plan"], stage))
    assert seen.isdisjoint(set.union(*panels))


def test_exports_keep_original_timing_and_reject_invalid_routing():
    bases = d.bases()
    g = asdict(Grasp(46, -8, 95, 6))
    library = [{"slot": 0, "grasp": None}, {"slot": 4, "grasp": g}]
    p = run.programs(bases, library, {"parent": search.constant(0), "new": search.constant(4)})
    assert p["parent"] == bases["parent"] == (pace.HERE / "results/preferred.py.txt").read_bytes()
    assert p["new"] == controller.edit(bases["parent"], (), g)
    assert p["new"].split(b"def transport")[1].startswith(p["parent"].split(b"def transport")[1])
    with pytest.raises(ValueError):
        controller.edit(p["parent"], [(1, 650, g), (1, 700, g)], None)
    with pytest.raises(ValueError):
        controller.edit(b"wrong program", (), g)


def test_search_and_branch_checks_survive_serialization_and_charge_every_assignment(
    tmp_path, monkeypatch
):
    class Book:
        folder = tmp_path
        assignments = 0

        def batch(self, phase, scenes, variants):
            self.assignments += len(scenes) * len(variants)
            return {
                key: [{"win": (s + len(src)) % 3 != 0, "steps": 94, "error": False} for s in scenes]
                for key, src in variants.items()
            }

    book = Book()
    monkeypatch.setattr(
        controller, "frame", lambda _, s: [475 + 10 * (s % 4), 720 + 5 * ((s // 4) % 4)]
    )
    monkeypatch.setattr(run, "mechanics", lambda _, s, *args: s != 60)
    lock = {
        "plan": {
            "groups": [
                {"screen": list(range(12)), "validate": list(range(44, 60))},
                {"screen": list(range(12, 44)), "validate": []},
            ],
            "mutation_seed": d.MUTATE,
            "assessment": list(range(60, 76)),
        }
    }
    selected = run.train(lock, book)
    assert book.assignments == 12 + 39 * 8 + 32 * 7 + 16 * 4
    assert selected["screen"][0]["outcomes"] == "-W" * 4
    path = tmp_path / "selection.json"
    logs.write(path, {"data": selected})
    receipt = logs.read(path)
    assert receipt["data"] == selected
    test = Book()
    assessed = run.assess(lock, receipt, test)
    assert test.assignments == 16 * 7
    assert assessed["preferred"] == selected["preferred"]
    for mode in ("single", "double"):
        assert assessed["direct"][mode]["matched"] == [False] + [True] * 15
    receipt["data"]["programs"]["fixed"] = "wrong"
    with pytest.raises(ValueError, match="locked pickup sources"):
        run.assess(lock, receipt, Book())


@pytest.mark.sim
def test_chosen_pickup_matches_its_direct_execution_in_the_sandbox(tmp_path):
    parent = d.bases()["parent"]
    g = asdict(Grasp(48, 2, 95, 4))
    candidates = [
        parent,
        controller.edit(parent, [(0, 1000, g), (1, 1000, g)], None),
        controller.edit(parent, (), g),
        controller.edit(parent, [(0, 1000, g), (1, 10, g)], None),
    ]
    with closing(sim.make_env(sim.PEG, False)) as env:
        for scene in [20, 37]:
            outputs = []
            for i, program in enumerate(candidates):
                tracked = measure.Instrument(env, tmp_path, replay=bool(i))
                episode = sandbox.run_candidate(tracked, program, seed=scene)
                assert episode.outcome in ("truncated", "success")
                outputs.append(signature({"result": tracked.packet(episode)}))
            assert (
                outputs[0] == outputs[1] and outputs[2] == outputs[3] and outputs[0] != outputs[2]
            )
            assert min(controller.frame(tmp_path, scene)) > 10
