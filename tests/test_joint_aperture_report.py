"""Independent counts, honest conditional controls and replayed camera observations."""

from contextlib import closing

import numpy as np
import pytest

from evaluator import recording, rollout, sandbox
from evaluator import simulator as sim
from joint import check, diagnose, figures, measure, movies
from joint.aperture import design as aperture
from joint.aperture import fit, publish, trace
from joint.policy import incumbent
from search import logs


def test_conditional_controls_charge_duplicates_but_reuse_identical_replays():
    row = {"policy": "a", "outcomes": "-W", "win_steps": 100, "wins": 1, "errors": 0, "starts": 2}
    attempts = {(7, "a"): ("-", 100), (9, "a"): ("W", 100)}
    counted = [([7, 9], [row]), ([7, 9], [row])]
    assert check.aperture_tallies(counted, attempts) == 4
    attempts[9, "a"] = ("W", 98)
    with pytest.raises(ValueError, match="aperture replay"):
        check.aperture_tallies(counted, attempts)


def test_conditional_uncertainty_pairs_only_the_same_eligible_starts():
    data = {
        "eligible": [9, 7, 11],
        "controls": {
            "retry": {"starts": 3, "wins": 1, "errors": 0, "outcomes": "-W-"},
            "center": {"starts": 3, "wins": 1, "errors": 0, "outcomes": "W--"},
        },
        "policies": {"selected": {"outcomes": "-WWE-W"}},
    }
    scenes = [8, 9, 1, 7, 11, 3]
    paired = publish.conditional(scenes, data)
    assert paired["retry"]["n"] == 3
    assert paired["retry"]["gains"] == paired["retry"]["losses"] == 1
    assert paired["retry"]["interval"] == [-1, 1]
    assert paired["center"]["gains"] == paired["center"]["losses"] == 0
    assert paired["center"]["interval"] == [0, 0]
    assert publish.conditional(scenes, {"eligible": [], "controls": {}}) == {}
    with pytest.raises(ValueError, match="conditional control order"):
        publish.conditional(scenes, {**data, "eligible": [7, 9, 11]})


def test_opening_examples_only_use_the_eligible_subset_in_order():
    plan = {"assessment": [97, 3, 5, 6, 8, 10]}
    base = {"policies": {k: {"outcomes": "----W-"} for k in ("incumbent", "selected")}}
    updated = {
        "eligible": [3, 5, 6, 8],
        "policies": {"incumbent": {"outcomes": "--WWW-"}, "selected": {"outcomes": "W-WW--"}},
    }
    items = {name: j for name, _, j, _, _ in movies.repairs(plan, base, updated)}
    assert items == {
        "opening-challenger-gain": 2,
        "opening-challenger-miss": 1,
        "opening-challenger-loss": 4,
        "opening-prior-gain": 2,
    }


def test_visible_center_clips_follow_the_subset_of_eligible_layouts():
    plan = {"assessment": [2, 5, 6, 8, 1, 3]}
    results = {
        "eligible": [2, 6, 1, 3],
        "controls": {"center": {"outcomes": "W-W-"}},
        "policies": {"selected": {"outcomes": "WWW--W"}},
    }
    clips = list(movies.center_examples(plan, results))
    assert [(tag, i) for tag, _, i, *_ in clips] == [
        ("opening-center-gain", 2),
        ("opening-center-loss", 4),
    ]
    assert all(
        movies.label(a) == "Visible center" and b == "patched_selected" for _, _, _, a, b in clips
    )
    assert not list(movies.center_examples(plan, {"eligible": []}))


def test_hidden_opening_summary_reports_unexpected_changes_separately():
    rows = [
        {
            "eligible": index > 0,
            "a": "-",
            "a_patched": "W" if index == 2 else "-",
            "a_first_change": [3, None, 47][index],
            "a_prefix_match": index > 0,
            "a_identical": index == 1,
        }
        for index in range(3)
    ]
    assert publish.indicators(rows, "a") == {
        "original": 0,
        "repaired": 1,
        "eligible_original": 0,
        "eligible_repaired": 1,
        "changed": 1,
        "earliest": 47,
        "prefix_mismatches": 1,
        "outside_mismatches": 1,
    }


def test_projection_rounds_for_display_only_and_handles_no_depth():
    empty = np.empty((0, 2))
    hits = np.array([[-0.31, 123.04], [12.071, 126.08]])
    example = trace.display([(1, empty, empty), (7, hits, empty)], None, [0.11, 0.02])
    assert example["aim"] is None and example["radius"] == 23
    assert example["frames"][0]["passing"] == []
    assert example["frames"][1]["passing"] == [-3, 1230, 121, 1261]
    assert hits[0, 0] == -0.31


def test_opening_figure_takes_first_example_of_each_kind_including_abstentions():
    empty = np.empty((0, 2))
    readings = []
    for n, (outcome, method) in enumerate(
        [("-", "none"), ("W", "edges"), ("W", "square"), ("-", "edges"), ("W", "full")]
    ):
        point = np.array([3, 104])
        ray = np.array([point]) if n else empty
        data = trace.display([(7, ray, empty)], point if n else None, [0.11, 0.02])
        readings.append({"layout": n + 1, "method": method, "repaired": outcome, **data})
    assert [r["layout"] for r in figures.opening_examples(readings)] == [3, 2, 1]
    fig = figures.opening(readings)
    assert [len(ax.patches) for ax in fig.axes] == [2, 2, 1]
    assert len(figures.opening(readings[:1]).axes) == 1
    assert not figures.opening([]).axes


def test_camera_example_is_bound_to_the_corresponding_parent_and_repair(tmp_path, monkeypatch):
    results = tmp_path / "results"
    results.mkdir()
    lock = {"plan": {"assessment": [4, 7]}}
    choice = {"fit": {"rule": 2}}
    train = {"data": {"choice": choice, "validate": [choice]}}
    main = {"data": {"policies": {"selected": {"outcomes": "W-"}}}}
    data = {
        "eligible": [7],
        "controls": {
            k: {"starts": 1, "wins": 0, "errors": 0, "outcomes": "-"} for k in ("retry", "center")
        },
        "paired": {},
        "policies": {"selected": {"policy": "with-repair", "outcomes": "WW"}},
    }
    test = {"data": data}
    data["controls"]["center"]["policy"] = "visible-center"
    monkeypatch.setattr(publish, "content", lambda: (lock, train, main, test))
    videos = {"aperture": logs.digest(test), "assessment": logs.digest(main)}
    report = {
        "primary": logs.digest(main),
        "assessment": logs.digest(test),
        "training": logs.digest(train),
        "choice": choice,
        "eligible": 1,
        "controls": data["controls"],
        "conditional": publish.conditional([4, 7], data),
        "paired": {},
    }
    row = {
        "layout": 2,
        "seed": 7,
        "original": "-",
        "repaired": "W",
        "midpoint": {"policy": "visible-center", "outcome": "-"},
    }
    rays = {
        "examples": [row],
        "assessment": logs.digest(test),
        "spec": choice["fit"],
        "program": "with-repair",
    }
    logs.write(results / "summary.json", report)
    logs.write(tmp_path / "rays.json", rays)
    assert publish.materials(tmp_path, videos) == {
        "report": report,
        "rays": [row],
        "validation": [choice],
        "supplied": 8,
    }
    row["midpoint"]["outcome"] = "W"
    logs.write(tmp_path / "rays.json", rays)
    with pytest.raises(ValueError, match="same opening example"):
        publish.materials(tmp_path, videos)
    row["midpoint"]["outcome"] = "-"
    row["layout"] = 1
    logs.write(tmp_path / "rays.json", rays)
    with pytest.raises(ValueError, match="same opening example"):
        publish.materials(tmp_path, videos)


@pytest.mark.sim
def test_observer_reproduces_older_hidden_opening_without_changing_actions(tmp_path):
    spec = fit.Fit(2)
    raw = fit.compile_policy(incumbent(), spec)
    with closing(sim.make_env(sim.PEG, False)) as env:
        original = measure.Instrument(env, tmp_path)
        episode = sandbox.run_candidate(original, raw, seed=37)
        assert episode.outcome in ("success", "truncated")
        observed = trace.Observed(env, tmp_path, replay=True)
        observed.observer = trace.Readings(spec)
        recording.replay(
            observed,
            rollout.Episode(**original.packet(episode)["episode"]),
            sim.metadata(env, False),
        )
        result = observed.observer.packet()
    assert result["frames"][0]["step"] == 1
    assert result["frames"][-1]["step"] in fit.WINDOWS[spec.window]
    logs.write(tmp_path / "rays.json", result)
    assert logs.read(tmp_path / "rays.json") == result


@pytest.mark.sim
def test_locked_repair_keeps_a_visible_target_and_rescues_an_old_missing_target(tmp_path):
    """Reproduce the two development examples in the deployment instructions."""
    selection = logs.read(aperture.RECEIPTS["search"])["data"]
    parent = aperture.bases(logs.read(aperture.LOCK))["selected"]
    program = fit.compile_policy(parent, fit.Fit(**selection["choice"]["fit"]))
    assert sandbox.identifier(program) == selection["patched"]["selected"]
    with closing(sim.make_env(sim.PEG, False)) as env:
        for scene in (20, 37):
            records = []
            for i, source in enumerate((parent, program)):
                observed = measure.Instrument(env, tmp_path, replay=bool(i))
                episode = sandbox.run_candidate(observed, source, seed=scene)
                records.append(observed.packet(episode))
            before, after = records
            assert diagnose.divergence(before, after) == (None if scene == 20 else 47, True)
            assert before["episode"]["outcome"] == ("success" if scene == 20 else "truncated")
            assert after["episode"]["outcome"] == "success"
            assert len(after["episode"]["actions"]) == 94
