"""Independent, simulator-free tests of the timing evidence and cohort labels."""

import copy

import pytest

from joint import check, movies
from joint.pace import design, publish, run, search
from search import logs


def test_recount_makes_the_same_48_pairs_from_camera_calibration():
    route = design.route
    calibration = logs.read(route.RECEIPTS["search"])
    seeds = logs.read(route.LOCK)["plan"]["groups"][0]["screen"]
    lock = logs.read(design.LOCK)
    actual = check.timing_cases(calibration, seeds, lock["programs"]["challenger"])
    assert actual == lock["plan"]["groups"][0]["screen"]
    assert check.digest(calibration) == lock["calibration"]


def test_replay_links_require_the_matching_parent_episode_and_error():
    lock, panel = {"strategy": 2}, {"slot": 10}
    item = {
        "registration": check.digest(lock),
        "panel": check.digest(panel),
        "policy": "P",
        "rows": [
            {
                "seed": 17,
                "episode": "a",
                "success": 0,
                "target": True,
                "error_mm": [-7.1, 2.4],
                "lag_mm": 7.1,
            },
            {
                "seed": 21,
                "episode": "b",
                "success": 1,
                "target": False,
                "error_mm": None,
                "lag_mm": None,
            },
        ],
    }
    episodes = {(17, "P"): "a", (21, "P"): "b"}

    def apply():
        check.check_offsets(item, lock, panel, "P", [17, 21], "-W", episodes)

    apply()
    episodes[21, "P"] = "mismatch"
    with pytest.raises(ValueError, match="replay episode"):
        apply()
    episodes[21, "P"] = "b"
    item["rows"][0]["lag_mm"] = 2.4
    with pytest.raises(ValueError, match="tip offset"):
        apply()
    item["rows"].reverse()
    with pytest.raises(ValueError, match="replay order"):
        apply()


def test_screen_rank_cannot_change_after_validation_or_hide_control_win():
    history = []
    for slot in range(search.SLOTS):
        r = search.propose(history, design.MUTATE_SEED)
        history.append(
            {
                **r,
                "wins": 24,
                "outcomes": "-W" * 24,
                "errors": 0,
                "win_steps": 2200 + (slot * 5 % 7),
                "policy": f"candidate:{slot}",
            }
        )
    validation = copy.deepcopy(search.finalists(history))
    validation[2]["wins"] = 101
    validation[5]["wins"] = 98
    choices = search.choose(validation)
    check.timing_choice(history, validation, choices, run.preferred(choices))
    assert run.preferred(choices) == "feedback"
    with pytest.raises(ValueError, match="timing deployment"):
        check.timing_choice(history, validation, choices, "learned")
    wrong = copy.deepcopy(history)
    wrong[18]["parent"] = 1
    with pytest.raises(ValueError, match="timing parents"):
        check.timing_choice(wrong, validation, choices, "feedback")
    wrong = copy.deepcopy(validation)
    wrong[3]["slot"] = 99
    with pytest.raises(ValueError, match="timing finalists"):
        check.timing_choice(history, wrong, choices, "feedback")


def test_alignment_bins_count_both_signs_and_preserve_unavailable_frames():
    from joint.figures import alignment

    assert [publish.band(v) for v in (1, 3, 12, 20, None)] == list(publish.BANDS)
    table = [
        {"band": publish.band(25), "parent": "W", "wait": "-", "feedback": "-", "learned": "-"},
        {"band": publish.band(23), "parent": "-", "wait": "-", "feedback": "-", "learned": "W"},
        {"band": publish.band(None), "parent": "-", "wait": "-", "feedback": "-", "learned": "E"},
    ]
    large, missing = publish.by_alignment(table)
    assert large["layouts"] == 2 and large["gains"] == large["losses"] == large["learned"] == 1
    assert missing["layouts"] == 1 and missing["learned"] == 0
    assert check.alignment_counts(
        [{"lag_mm": v} for v in (25, 20, None)],
        {
            k: {"outcomes": "".join(r[k] for r in table)}
            for k in ("parent", "wait", "feedback", "learned")
        },
    ) == [large, missing]
    axis = alignment([large, missing]).axes[0]
    assert [line.get_xdata().tolist() for line in axis.lines[:3]] == [[0.5, 0.5], [0.5], [0.5]]
    with pytest.raises(ValueError, match="timing changes"):
        alignment([{**large, "gains": 2}])


def test_prefix_comparison_catches_physical_changes_before_first_new_command():
    records = [
        {
            "learned": "W",
            "learned_steps": 98,
            "learned_entered": 86,
            "learned_same_through_81": 0,
            "learned_first_change": 82,
            "learned_matched_until_change": 0,
        }
    ]
    scores = {"learned": {"policy": "x", "starts": 1, "wins": 1, "errors": 0, "win_steps": 98}}
    result = publish.indicators(records, scores)["learned"]
    assert result["earliest"] == 82 and result["changed"] == 1
    assert result["mismatched_states"] == result["prefix_mismatches"] == 1
    scores["learned"]["win_steps"] = 100
    with pytest.raises(ValueError, match="learned"):
        publish.indicators(records, scores)


def test_replays_take_first_gain_and_loss_against_the_frozen_choices():
    rows = {
        "parent": "-W--W",
        "learned": "W-W-W",
        "feedback": "W--WW",
        "prior": "--WW-",
    }
    data = {"preferred": "feedback", "policies": {k: {"outcomes": v} for k, v in rows.items()}}
    clips = [(tag, i, left, right) for tag, _, i, left, right in movies.timing_examples(data)]
    assert clips == [
        ("pace-drive-gain", 0, "pace_parent", "pace_learned"),
        ("pace-drive-loss", 1, "pace_parent", "pace_learned"),
        ("pace-deadline-gain", 2, "pace_feedback", "pace_learned"),
        ("pace-deadline-loss", 3, "pace_feedback", "pace_learned"),
        ("pace-deploy-gain", 0, "pace_prior", "pace_feedback"),
        ("pace-deploy-loss", 2, "pace_prior", "pace_feedback"),
    ]
    assert movies.label("pace_parent") == publish.LABELS["parent"]
    data["policies"]["feedback"]["outcomes"] = rows["learned"]
    assert all("deadline" not in tag for tag, *_ in movies.timing_examples(data))
    data["policies"]["parent"]["outcomes"] = "W"
    with pytest.raises(ValueError):
        list(movies.timing_examples(data))
