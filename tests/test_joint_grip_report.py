"""Guard the reporting path independently of which pickup wins."""

import json

import pytest

from joint import check
from joint.grip import carry, movies, publish, view


def test_remaining_misses_have_disjoint_branches_and_verified_contact():
    policies = {k: {"outcomes": "WE--" if k != "prior" else "W-W-"} for k in publish.LABELS}
    scores = {
        "preferred": "double",
        "features": [[210, 700], [490, 780], [500, 810], [180, 810]],
        "policies": policies,
    }
    rows = [
        {
            "double_stage": stage,
            "double_measurement": branch,
            "double_peg_last5": int(i == 2),
            "double_camera_last5": 0,
            "double_warning": 40 if i == 3 else None,
            **{k: item["outcomes"][i] for k, item in policies.items()},
        }
        for i, (stage, branch) in enumerate(
            [
                ("success", "unchanged"),
                ("fault", "volume"),
                ("short", "volume"),
                ("no_grasp", "reach"),
            ]
        )
    ]
    report = publish.misses(rows, "double")
    assert report["all_miss"] == 2
    rule = {"tests": [[0, 460, 19], [1, 790, 19]]}
    traces = {
        2: (set(), False, [False, False]),
        3: ({"grasped", "lifted", "entered"}, False, [False, True]),
        4: (set(), True, [False, False]),
    }
    check.check_pickup_misses([1, 2, 3, 4], scores, rule, report, traces)
    report["peg_last5"] += 1
    with pytest.raises(ValueError, match="pickup miss diagnostics"):
        check.check_pickup_misses([1, 2, 3, 4], scores, rule, report, traces)


def test_calibration_regions_count_a_double_match_only_once():
    choice = {
        "rules": {"double": {"default": 0, "tests": [[0, 460, 19], [1, 790, 19]]}},
        "features": [[461, 791], [460, 791], [460, 790], [200, 500]],
        "calibration": [{"slot": 0, "outcomes": "-WWW"}, {"slot": 19, "outcomes": "WE--"}],
    }
    rows = list(publish.regions(choice))
    assert len(rows) == 6 and sum(r["starts"] for r in rows if r["slot"] == 19) == 4
    volume, reach, other = (r for r in rows if r["slot"] == 19)
    assert volume["region"] == "volume" and volume["gains"] == 1
    assert reach["region"] == "reach" and reach["losses"] == 1
    assert other["chosen"] == 0 and other["losses"] == 2
    assert sum(r["wins"] for r in rows if r["slot"] == r["chosen"]) == 3
    check.check_regions(choice, rows)
    reach["wins"] += 1
    with pytest.raises(ValueError, match="pickup calibration region"):
        check.check_regions(choice, rows)


def test_offline_layout_payload_is_inert_and_embeds_exact_readings():
    item = {"readings": [0.0, 2.4, -3.0], "title": "</script><script>alert('x')</script>"}
    page = view.render(item).decode()
    payload = page.split('id="source">', 1)[1].split("</script>", 1)[0]
    assert json.loads(payload) == item
    assert page.count("<script>") == 1 and view.MARK not in page
    assert "fetch(" not in page


def test_slot_history_charges_census_once_and_reports_all_losses():
    history = [
        {
            "slot": i,
            "parent": None,
            "focus": None,
            "wins": marks.count("W"),
            "outcomes": marks,
            "grasp": None,
            "errors": 0,
            "policy": "P",
        }
        for i, marks in enumerate(("-W-W", "WWW-", "---W"))
    ]
    data = {
        "screen": history,
        "census": {"starts": 20},
        "matched": [1, 2, 3, 4],
        "finalists": [0, 1],
    }
    rows = list(publish.history(data))
    assert [(r["assigned"], r["gains"], r["losses"], r["best"]) for r in rows] == [
        (20, 0, 0, 2),
        (24, 2, 1, 3),
        (28, 0, 1, 3),
    ]
    assert [r["retained"] for r in rows] == [1, 1, 0]


def test_pickup_checkpoints_distinguish_branches_and_require_a_hold_for_tilt():
    rows = []
    samples = []
    for i, held in enumerate(((1, 1), (0, 1)), 1):
        rows.append(
            {
                "layout": i,
                "seed": i + 1,
                "parent_stage": "no_entry" if held[0] else "no_grasp",
                "double_stage": "success",
                "double_slot": 10,
                "double_measurement": "reach",
                "volume_cm3": 220,
                "reach_mm": 802,
            }
        )
        for j, k in enumerate(("parent", "double")):
            samples.append(
                {
                    "layout": str(i),
                    "seed": str(i + 1),
                    "slot": "0" if j == 0 else "10",
                    "volume_cm3": "220",
                    "reach_mm": "802",
                    "measurement": "reach",
                    "fit_74": str(j),
                    "held_74": str(held[j]),
                    "down_deg_74": str(i * 10 - j),
                    "program": k,
                    "category": rows[-1][k + "_stage"],
                    "episode": f"{i + 1}_{k}",
                }
            )
    r = publish.mechanics(rows, samples)["reach"]
    assert (r["starts"], r["both_held"]) == (2, 1)
    assert (r["parent"]["paired_tilt"], r["double"]["paired_tilt"]) == (10, 9)
    assert r["double"]["fit_and_held_74"] == 2
    with pytest.raises(ValueError, match="linked pickup observations"):
        publish.mechanics(rows, samples[::-1])
    rule = {"tests": [[1, 790, 10], [0, 460, 7]]}
    scores = {
        "features": [[220, 802], [220, 802]],
        "direct": {"double": {"slots": [10, 10]}},
        "policies": {
            "parent": {"policy": "a", "outcomes": "--"},
            "double": {"policy": "b", "outcomes": "WW"},
        },
    }
    episodes = {
        (s, code): f"{s}_{k}" for s in (2, 3) for k, code in (("parent", "a"), ("double", "b"))
    }
    args = ([2, 3], scores, rule, {"reach": r}, episodes)
    check.check_carry(iter(samples), *args)
    with pytest.raises(ValueError, match="complete paired"):
        check.check_carry(samples[:-1], *args)
    with pytest.raises(ValueError, match="carry layout"):
        check.check_carry(samples + [samples[-1]], *args)
    with pytest.raises(ValueError, match="carry episode"):
        check.check_carry([{**samples[0], "episode": "bad"}, *samples[1:]], *args)
    with pytest.raises(ValueError, match="median tilt"):
        check.check_carry([{**samples[0], "down_deg_74": "100"}, *samples[1:]], *args)


def test_pair_selection_uses_panel_order_even_when_win_step_counts_differ():
    rule = {"default": 0, "tests": [[0, 480, 22], [1, 770, 36]]}
    choice = {"rules": {"double": rule}}
    data = {
        "features": [[500, 795], [500, 792], [400, 801], [405, 801], [475, 771], [460, 655]],
        "policies": {
            "double": {"outcomes": "WWW--W"},
            "parent": {"outcomes": "--WW-W"},
        },
        "preferred": "double",
    }
    assert carry.route(rule, [480, 770]) == ("unchanged", 0)
    assert list(movies.examples(choice, data)) == [
        (0, "double", "volume", "Gain"),
        (3, "double", "reach", "Loss"),
        (4, "double", "reach", "Both miss"),
        (2, "double", "reach", "Both win"),
    ]
    rows = []
    for i, x in enumerate(data["features"]):
        label, slot = carry.route(rule, x)
        rows.append(
            {
                "double_measurement": label,
                "double_slot": slot,
                "double_matched": int(i != 3),
                "double_first_change": 3 if slot else None,
                **{k: row["outcomes"][i] for k, row in data["policies"].items()},
            }
        )
    changes = {r["measurement"]: r for r in publish.changes(rows, "double")}
    assert changes["volume"]["gains"] == 2 and changes["reach"]["losses"] == 1
    assert changes["reach"]["matched"] == 2 and changes["unchanged"]["unchanged_actions"] == 1
