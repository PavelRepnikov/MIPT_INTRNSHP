import pytest

from recovery import figures
from recovery import protocol as p


def test_plot_keeps_best_and_deployment_distinct():
    rows = []
    for slot in (1, 2):
        for arm, score, reason in zip(
            p.OPTIONS,
            (1, 0, 2, 3),
            ("original", "unavailable", "adopt", "lost_success"),
            strict=True,
        ):
            rows.append(
                {"slot": str(slot), "arm": arm, "challenge_wins": str(score), "gate": reason}
            )
    stats = figures.progress(rows)
    assert stats["masked"]["best"] == stats["masked"]["guarded"] == 12.5
    assert stats["usual"]["guarded"] == 25
    assert stats["context"] == {"baseline": 12.5, "best": 37.5, "guarded": 12.5}


def test_fault_curve_uses_fallback_when_best_insertion_is_zero():
    rows = [
        {"slot": "1", "arm": arm, "challenge_wins": 0, "challenge_faults": n, "gate": gate}
        for arm, n, gate in zip(
            p.OPTIONS,
            (6, 0, 8, 2),
            ("original", "unavailable", "no_reduction", "adopt"),
            strict=True,
        )
    ]
    axes = figures.effort(rows).axes
    assert [list(ax.lines[1].get_ydata()) for ax in axes] == [[75, 75], [75, 75], [75, 25]]
    assert all(list(ax.lines[0].get_ydata()) == [0, 0] for ax in axes)


def test_zero_insertion_difference_keeps_wins_and_shows_signed_faults():
    data = {
        "parents": 4,
        "primary": {"net_by_parent": [0] * 4},
        "secondary": {"net_by_parent": [71, -71, 0, 9]},
        "deployed": {
            k: {
                "wins_kept": 3,
                "wins_gained": 0,
                "wins_lost": 0,
                "parent_fault_to_success": 0,
                "parent_fault_to_clean_failure": n,
                "new_fault": 1,
            }
            for k, n in zip(p.ARMS, (0, 59, 118), strict=True)
        },
    }
    a, b, c, d = figures.assessment({"registered": data}).axes
    assert sum(t.get_text() == "3" for t in a.texts) == 3
    assert [r.get_width() for r in b.patches] == pytest.approx([0, 0.23, 0.46])
    assert list(c.get_yticks()) == [0]
    assert [line.get_ydata()[0] for line in d.lines if line.get_marker() == "o"] == [71, -71, 0, 9]
