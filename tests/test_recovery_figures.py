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
