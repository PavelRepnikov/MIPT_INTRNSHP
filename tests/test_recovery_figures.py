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
