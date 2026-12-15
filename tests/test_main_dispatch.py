"""Supplementary hardware check. Files can have identical times after extraction."""

import pytest

from report import dispatch
from search import logs
from study import design


def test_window_counts_actual_dispatches_and_resets():
    def row(task, stage="search", partial=0):
        return {
            "task": task,
            "stage": stage,
            "partial": partial,
            "dispatched": 8,
            "missing": partial,
        }

    rows = list(
        dispatch.positions(
            [
                *[row("kits")] * 5,
                row("kits", partial=1),
                row("kits"),
                row("peg"),
                row("kits"),
                row("kits", "test"),
            ]
        )
    )
    assert [r["position"] for r in rows] == [1, 2, 3, 4, 5, 6, 1, 1, 1, 1]
    result = list(dispatch.summarize(rows))
    assert len(result) == 4
    assert result[0]["stretches"] == 3 and result[0]["batches"] == 7
    assert result[1]["window"] == "6+" and result[1]["missing_scenes"] == 1
    assert sum(r["dispatched_scenes"] for r in result) == 80


def test_schedule_orders_checkpoints_numerically_and_preserves_partial_batches(tmp_path):
    plan = design.main_plan()
    jobs = list(design.jobs(plan))
    (tmp_path / "validation").mkdir()
    logs.write(tmp_path / "validation" / "seal.json", {})
    for job, checkpoint, start in [
        (jobs[1], 5, 0),
        (jobs[0], 10, 0),
        (jobs[0], 5, 8),
        (jobs[0], 5, 0),
    ]:
        path = (
            tmp_path / "dispatch" / "validation" / job.key / str(checkpoint) / f"batch-{start:03d}"
        )
        path.mkdir(parents=True)
        logs.write(
            path / "intent.json",
            {
                "batch": {
                    "path": f"{job.key}/{checkpoint}",
                    "key": job.key,
                    "stage": "validation",
                    "scenes": [10, 20],
                },
                "skip_first": start == 8,
                "utc": "2026-12-15T00:00:00+00:00",
            },
        )
        logs.write(path / "20.json", {})
    rows = dispatch.dispatches(tmp_path, plan, "validation")
    assert [(r["slot_or_checkpoint"], r["start"]) for r in rows] == [
        (5, 0),
        (5, 8),
        (10, 0),
        (5, 0),
    ]
    assert [r["missing_scenes"] for r in rows] == ["10", "", "10", "10"]
    assert rows[1]["partial"] and rows[1]["dispatched"] == 1
    logs.write(path / "complete.json", {})
    with pytest.raises(ValueError, match="Missing completed scene"):
        dispatch.dispatches(tmp_path, plan, "validation")
