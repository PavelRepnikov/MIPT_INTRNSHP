"""Print curves must include every repetition, even if a later leader regresses."""

import pytest

from wrist import figures


def test_plot_running_max_before_averaging():
    checkpoints = [
        {"arm": a, "rep": i, "charged": n, "validation_wins": int((n == 40) == (i % 2 == 0))}
        for a in figures.ARMS
        for i in range(1, 41)
        for n in (40, 80)
    ]
    assert figures.curves(checkpoints) == {k: [0, 2.5, 5] for k in figures.ARMS}
    with pytest.raises(ValueError, match="Repeated checkpoint"):
        figures.curves(checkpoints + [checkpoints[0]])
    with pytest.raises(ValueError, match="complete runs"):
        figures.curves(checkpoints[1:])


def test_empty_readings_and_flat_results_have_valid_axes():
    figures.pipeline()
    rows = [{"arm": a, "rep": i, "wins": 0} for a in figures.ARMS for i in range(1, 41)]
    checks = [{**r, "charged": n, "validation_wins": 0} for r in rows for n in (40, 80)]
    plot = figures.discovery(checks, rows)
    assert plot.axes[1].get_ylim()[0] < 0 < plot.axes[1].get_ylim()[1]
    stats = {
        k: {
            "counts": dict.fromkeys(
                ("archive_direct", "archive_motion", "archive_useful", "selected_useful"), 0
            )
        }
        for k in figures.ARMS
    }
    assert len(figures.evidence([], stats).axes) == 2


def test_sparse_differences_are_labeled_and_zero_validation_is_visible():
    rows = [
        {"arm": a, "rep": i, "wins": int(a == "wrist" and i == 17) + int(a == "phase" and i == 18)}
        for a in figures.ARMS
        for i in range(1, 41)
    ]
    checks = [{**r, "charged": n, "validation_wins": 0} for r in rows for n in (40, 80)]
    left, right = figures.discovery(checks, rows).axes
    assert left.get_ylim()[0] < 0
    assert [t.get_text() for t in right.texts] == ["17 (+1)", "18 (−1)"]
