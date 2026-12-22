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


def test_separate_counterexamples_are_training_only_and_show_the_same_version():
    import pytest

    trials = [
        {
            **example(f"peg-{arm}-03", index, 0),
            "repeat": repeat,
            "close_step": "8" if index in (2, 4) else "",
        }
        for repeat, arm in ((1, "audit"), (3, "record"))
        for index in range(6)
    ]
    extra = {**trials[1], "stage": "validation", "close_step": "3"}
    cases = list(films.counterexamples([extra, *reversed(trials)]))
    assert len(cases) == 2
    for case in cases:
        assert case["closed"] == 2 and case["starts"] == 6
        assert [x["index"] for x in case["clips"]] == [0, 2]
    trials[0]["close_step"] = "0"
    with pytest.raises(ValueError, match="first layout"):
        list(films.counterexamples(trials))


def test_extra_illustrations_are_selected_from_committed_validation_alternatives():
    import pytest

    choices = []
    trials = []
    for repeat, task, arm, index, left, right in (
        (2, "peg", "audit", 0, "", "lifted=1 entered=5"),
        (1, "peg", "audit", 11, "lifted=12", ""),
        (1, "assembly", "record", 0, "", "piece_1_lifted=4 first_piece_assembled=7"),
        (1, "assembly", "record", 4, "", "piece_1_lifted=6 first_piece_assembled=7 lost_insert=9"),
    ):
        before, after = f"{task}-{arm}-06", f"{task}-prefix-01"
        if index != 4:
            choices.append(
                {
                    "repeat": repeat,
                    "task": task,
                    "arm": arm,
                    "selected": {"native": before + ".0", "hold": after + ".1"},
                }
            )
        for version, (name, marks) in enumerate(((before, left), (after, right))):
            row = example(name, index, version, task=task, stage="validation")
            row.update(repeat=repeat, milestones=marks)
            trials.extend((row, {**row, "stage": "test", "seed": 32}))
    result = list(films.validation_examples(trials, choices))
    assert [g["kind"] for g in result] == ["founder", "lost_lift", "seat", "displaced"]
    for entry in result:
        first, second = entry["clips"]
        assert first["seed"] == second["seed"]
        assert first["stage"] == second["stage"] == "validation"
        assert second["arm"] == "prefix"

    bad = [dict(t) for t in trials]
    bad[0]["seed"] += 1
    with pytest.raises(ValueError, match="selection illustration"):
        list(films.validation_examples(bad, choices))
    trials[0]["milestones"] = "lifted=4"
    with pytest.raises(ValueError, match="selection illustration"):
        list(films.validation_examples(trials, choices))


def test_look_past_a_lift_with_two_uses_of_one_record_and_out_of_order_events():
    import pytest

    from intent import check

    trials = []
    for i in range(16):
        row = example("assembly-prefix-02", i, 0, task="assembly", stage="validation")
        row["milestones"] = {
            0: "piece_1_lifted=3 first_piece_assembled=5 lost_insert=9",
            1: "first_piece_assembled=2 piece_1_lifted=7",
            2: "piece_1_lifted=4 first_piece_assembled=9 piece_2_lifted=12",
        }.get(i, "")
        trials.append(row)
    choices = [
        {
            "arm": a,
            "candidate": "assembly-prefix-02.0",
            "repeat": 1,
            "task": "assembly",
            "rule": "hold",
            "lifts": 3,
        }
        for a in check.ARMS
    ]
    report = check.selection_events(trials, choices)
    assert report["hold"]["assembly"] == {
        "records": 32,
        "distinct": 16,
        "lifts": 6,
        "distinct_lifts": 3,
        "after_lift": 4,
        "distinct_after_lift": 2,
        "later_lost": 2,
        "then_cap": 2,
    }
    choices[0]["lifts"] = 4
    with pytest.raises(ValueError, match="selected target lifts"):
        check.selection_events(trials, choices)


def test_late_examples_skip_a_lost_insert_and_require_the_same_test_seed():
    import pytest

    trials = []
    for scene, marks in enumerate(
        (
            "first_piece_assembled=3 lost_insert=7 piece_2_lifted=8",
            "first_piece_assembled=3 piece_2_lifted=9",
            "first_piece_assembled=7 piece_2_lifted=12",
            "lifted=3 entered=6",
        )
    ):
        task = "peg" if scene == 3 else "assembly"
        for arm in ("audit", "record"):
            entry = example(f"{task}-{arm}-06", scene, 0, task=task, stage="test")
            entry["milestones"] = marks if arm == "audit" else ""
            trials.append(entry)
    seen = list(films.progress_examples(list(reversed(trials))))
    assert [(g["kind"], g["side"], g["frame"]) for g in seen] == [("opening", 1, 6), ("cap", 1, 9)]
    assert [g["clips"][0]["index"] for g in seen] == [3, 1]
    trials[-1]["seed"] = 900
    with pytest.raises(ValueError, match="different selected"):
        list(films.progress_examples(trials))


def test_all_22_real_equal_offset_comparisons_and_both_extra_closes():
    import pytest

    trials = films.rows()
    cases = list(films.retry_examples(trials))
    assert [(g["clips"][0]["stage"], g["clips"][1]["index"]) for g in cases] == [
        ("fork", 2),
        ("validation", 6),
    ]
    for g in cases:
        before, after = g["clips"]
        assert before["version"] == "assembly-audit-06.2"
        assert after["version"] == "assembly-audit-06.1"
        assert before["seed"] == after["seed"]
    for row in trials:
        if row["record"] == cases[-1]["clips"][1]["record"]:
            row["close_runs"] = "2"
    with pytest.raises(ValueError, match="additional closing"):
        list(films.retry_examples(trials))
