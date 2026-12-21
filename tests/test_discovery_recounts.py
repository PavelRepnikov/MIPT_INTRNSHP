"""Independent, standard-library recount of the two follow-up panels."""

import csv
import io

from discovery import check, closed_loop, physics, results


def test_independent_csv_schedule_recovers_both_original_replay_panels():
    panel, repeats = check.replay_jobs(check.HERE)
    assert panel == [r for r in physics.schedule() if r["stage"] != "reference"]
    assert list(repeats.values()) == closed_loop.schedule()
    assert len(panel) == 5344
    assert len(repeats) == 1062
    assert sum(r["steps"] for r in repeats.values()) == 605777


def test_shorter_failure_and_genuine_outcome_change_are_separate():
    original = {
        "match": True,
        "outcome": "success",
        "repeat_outcome": "success",
        "same_success": True,
        "steps": 26,
        "repeat_steps": 26,
        "rounded_channels": 1,
    }
    shorter = {
        **original,
        "match": False,
        "repeat_steps": 14,
        "outcome": "policy_error",
        "repeat_outcome": "policy_error",
    }
    changed = {**original, "match": False, "same_success": False, "repeat_outcome": "truncated"}
    sample = [original, shorter, changed]
    text = results.tabular(sample).decode()
    rows = list(csv.DictReader(io.StringIO(text)))
    assert (
        check.summarize_repeats(rows)
        == closed_loop.summary(sample)
        == {
            "records": 3,
            "matched": 1,
            "same_success": 2,
            "same_outcome": 2,
            "commands": 78,
            "repeat_commands": 66,
            "rounded_resets": 3,
        }
    )
