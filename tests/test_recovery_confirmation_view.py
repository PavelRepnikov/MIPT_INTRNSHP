import csv

import pytest

from recovery.confirmation import example, view


def discovery():
    summary = example.verify()
    with (example.OUTPUT / "episodes.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    clips = []
    for item in summary["examples"]:
        index = item["index"]
        records = {r["role"]: r for r in rows if int(r["index"]) == index}
        clips.append(
            {
                **item,
                "scene": int(records["parent"]["scene"]),
                "grid": {"file": f"discovery-{index:04d}.mp4"},
                "programs": {k: {**v, "steps": int(v["steps"])} for k, v in records.items()},
            }
        )
    return rows, summary, clips


def test_discovery_motion_display_and_video_binding():
    rows, summary, clips = discovery()
    value = view.panel(rows, summary, clips)
    assert len(value["episodes"]) == 64
    assert value["videos"]["9"]["reasons"] == ["original win"]
    assert value["episodes"][5][1]["subset"][-1] == "continued"
    win, roles = value["episodes"][8]
    assert win == 1598200673
    assert roles["subset"] == ["success", 59, "", "", "identical"]
    assert roles["full"][-1] == roles["other"][-1] == "different"
    assert roles["other"][0] != "success"
    clips[1]["programs"]["subset"]["record"] = "different"
    with pytest.raises(ValueError, match="case recording"):
        view.panel(rows, summary, clips)
    with pytest.raises(ValueError, match="case selection"):
        view.panel(rows, summary, clips[:1])


def test_case_never_counts_a_gap_or_an_empty_prefix_as_continuation():
    a = {"motion": "a", "outcome": "policy_error", "steps": "0"}
    b = {"motion": "b", "prefix": "a", "outcome": "truncated", "steps": "100"}
    assert view.motion(a, b) == "different"
    assert view.motion(a, {**b, "outcome": "interrupted"}) == "missing"
    assert view.motion({**a, "steps": "25"}, b) == "continued"
    assert view.motion({**a, "steps": "100"}, b) == "different"


def test_estimate_labels_match_exact_scene_and_position():
    panel = {"episodes": [[42, {}], [32, {}]]}
    flags = [
        {"index": 1, "scene": 42, "target": "1", "square": "1", "separation_mm": "0.02"},
        {"index": 2, "scene": 32, "target": "0", "square": "1", "separation_mm": ""},
    ]
    view.attach_estimates(panel, flags)
    assert panel["estimates"] == [["both", 0.02], ["square", None]]
    with pytest.raises(ValueError, match="camera start"):
        view.attach_estimates(panel, flags[::-1])


def test_case_distances_use_exact_trials_and_skip_original_clean_misses():
    sample = {
        "episodes": [
            [32, {k: ["success", 3] for k in view.d.ROLES}],
            [45, {k: ["truncated", 100] for k in view.d.ROLES}],
        ],
        "estimates": [["square", None], ["neither", None]],
    }
    records = [
        {
            "index": "1",
            "role": k,
            "scene": "32",
            "before": "success",
            "outcome": "success",
            "steps": "3",
            "estimates": "square",
            "entered": "2",
            "nearest_step": "3",
            "nearest_mm": "0",
            "depth_mm": "0",
            "lateral_mm": "0",
            "vertical_mm": "0",
        }
        for k in view.d.ROLES
    ]
    view.attach_approach(sample, records)
    assert set(sample["approach"]) == {"1"}
    assert sample["approach"]["1"]["subset"] == [2, 3, 0, 0, 0, 0]
    with pytest.raises(ValueError, match="distance start"):
        view.attach_approach(sample, [*records, records[0]])
    with pytest.raises(ValueError, match="all distance records"):
        view.attach_approach(sample, records[1:])
    records[0]["estimates"] = "default"
    with pytest.raises(ValueError, match="case distance record"):
        view.attach_approach(sample, records)
