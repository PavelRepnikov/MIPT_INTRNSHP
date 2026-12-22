from intent import films


def example(name, scene, v, *, task="peg", stage="fork", outcome="truncated", shift=""):
    return {
        "repeat": 1,
        "task": task,
        "record": f"{stage}/{name}/{v}/{scene}",
        "index": scene,
        "version": name + "." + str(v),
        "policy": name + str(v),
        "arm": name.split("-")[1],
        "stage": stage,
        "outcome": outcome,
        "seed": 111 + scene,
        "steps": 50,
        "close_z_mm": shift,
        "arm_steps": "20",
    }


def forecast(verdict):
    return {
        "repeat": 1,
        "panel": "train",
        "id": "peg-audit-03",
        "arm": "audit",
        "metric": "close_z_mm",
        "verdict": verdict,
        "delta": "-3.5",
    }


def test_select_closest_measured_pair_without_picking_a_win():
    group = "peg-audit-03"
    calls = [{"repeat": 1, "name": group, "slot": 5}]
    rows = [
        example(group, j, v, shift=shift, outcome="success" if j == 0 else "truncated")
        for j, pair in enumerate((("38", "31"), ("40", "36"), ("40", "37"), ("", "9")))
        for v, shift in enumerate(pair)
    ]
    choice = films.choose(rows, calls, [forecast("short"), forecast("unknown")], [])
    assert [g["kind"] for g in choice] == ["short", "unknown", "training"]
    assert [t["index"] for t in choice[0]["clips"]] == [1, 1]
    assert [t["index"] for t in choice[1]["clips"]] == [3, 3]
    assert not choice[2]["same_layout"]


def test_keep_first_loss_and_gain_skip_failed_process():
    trials = []
    for i, pattern in enumerate(("MM", "SM", "MS", "MS", "EE")):
        for arm, c in zip(("record", "audit"), pattern, strict=True):
            result = {"S": "success", "M": "truncated", "E": "policy_error"}[c]
            trials.append(example(f"peg-{arm}-03", i, 0, stage="test", outcome=result))
    pairs = films.choose(trials, [], [], [])
    assert [p["kind"] for p in pairs] == ["loss", "gain"]
    assert [p["clips"][0]["index"] for p in pairs] == [1, 2]
    tied = films.choose(trials[:2], [], [], [])
    assert tied[0]["kind"] == "tie"


def test_repair_uses_the_same_layout_and_excludes_missing_controls():
    before, after = "peg-prefix-02", "peg-audit-03"
    calls = [{"repeat": 1, "name": name, "slot": i} for i, name in enumerate((before, after))]
    trials = [
        {**example(before, 1, 0, stage="prefix"), "arm_steps": "0"},
        example(after, 0, 0),
        example(after, 1, 2),
    ]
    response = {
        "id": after,
        "previous": before,
        "repeat": 1,
        "previous_finger_only": "True",
        "current_issued_arm": "True",
    }
    choice = films.choose(trials, calls, [], [response])
    assert len(choice) == 1 and choice[0]["kind"] == "motion"
    assert [t["index"] for t in choice[0]["clips"]] == [1, 1]
