import pytest

from guard import view
from guard.scoring import GAP, WIN
from report.standalone import page


def test_template_quotes_model_code_and_installs_a_script_hash():
    html = page(view.VIEWER.read_text(), {"untrusted": "</script><script>window.fake = 1</script>"})
    assert html.count("<script>") == 1 and html.count("</script>") == 2
    assert "sha256-" in html and "__SCRIPT_HASH__" not in html
    assert r"\u003c/script\u003e" in html


def test_offline_panel_keeps_motions_and_unknowns_separate():
    def record(outcome, steps, move, prefix):
        return {
            "outcome": outcome,
            "steps": steps,
            "motion": move,
            "prefix": prefix,
            "policy": "P",
            "exception": None,
        }

    first = record(WIN, 19, "same", None)
    parent = [
        first,
        record("policy_error", 5, "prefix", None),
        record("truncated", 100, "miss", None),
    ]
    revised = [first, record(WIN, 9, "gain", "prefix"), record(GAP, None, None, None)]
    series = view.series(revised, parent, "focused3", {"1": 0})
    assert series["motion"] == "=+?"
    assert series["outcomes"] == "SS?"
    assert series["nearest"] == {"1": 0}
    assert series["steps"] == [19, 9, None]


def test_proposal_rendering_does_not_turn_partial_trials_into_misses():
    record = {
        "request": {"slot": 4, "arm": "open", "round": 1, "body": {"messages": []}},
        "response": {"generation": None},
        "definition": None,
    }
    options = {
        "open1": {"policy": "A", "outcomes": [WIN], "gate": "unavailable"},
        "wrapped1": {"policy": "B", "outcomes": [WIN] * 8, "gate": "adopt"},
    }
    control = {(4, "open", 1): {"status": "interrupted", "reason": "No durable reply"}}
    data = view.calls(
        4,
        [record],
        {"proposals": options, "choices": {"open": 0, "wrapped": 1}},
        "a\nb\n",
        [1, 1],
        control,
    )
    items = data["attempts"][0]["candidates"]
    assert items["open"]["outcomes"] == "S?------"
    assert items["wrapped"]["picked"] and items["wrapped"]["outcomes"] == "SSSSSSSS"


@pytest.mark.parametrize("defect", ["record", "clock", "outcome", "steps", "scene", "distance"])
def test_movie_gaps_use_only_recorded_commands_with_a_common_clock(defect):
    clip = {
        "slot": 23,
        "index": 701,
        "scene": 902,
        "grid": {"roles": ["parent", "open"], "frames": 23, "end_hold": 20, "fps": 20},
        "programs": {
            "parent": {"record": "p", "outcome": "policy_error", "steps": 1},
            "open": {"record": "o", "outcome": WIN, "steps": 2},
        },
    }
    episodes = {
        (23, 701, k): {**p, "key": k, "scene": "902", "steps": str(p["steps"])}
        for k, p in clip["programs"].items()
    }
    start = [-0.050, 0.010, 0.0]
    target = [0.0, 0.010, 0.0]
    coords = {
        "parent": {"radius": 0.01, "xyz_m": [start]},
        "open": {"radius": 0.01, "xyz_m": [start, target]},
    }
    gaps = view.movie_gaps(clip, episodes, coords)
    assert gaps["parent"] == pytest.approx([35.0])
    assert gaps["open"] == pytest.approx([35.0, 0.0])
    if defect == "clock":
        clip["grid"]["frames"] += 1
    elif defect == "distance":
        coords["open"]["xyz_m"][-1] = start
    else:
        episodes[23, 701, "open"][defect] = {
            "record": "p",
            "steps": "3",
            "outcome": "truncated",
            "scene": "8",
        }[defect]
    with pytest.raises(ValueError, match="video"):
        view.movie_gaps(clip, episodes, coords)
