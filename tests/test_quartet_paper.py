"""Plot and table regression tests using illustrative scores only."""

from matplotlib.backends.backend_agg import FigureCanvasAgg

from quartet import figures, paper
from wrist.figures import save


def test_interval_signs_and_missing_values():
    assert paper.interval([-0.003, 1.4]) == r"$[0.00, +1.40]$"
    assert paper.interval(None) == "---"
    assert paper.signed(-2.024) == "-2.02"
    assert paper.number(2277) == "2,277"


def test_method_table_displays_nonzero_risk_and_expected_charges():
    m = {
        "rate_percent": 2,
        "deployed": {
            "median_wins": 1,
            "zero_percent": 48,
            "at_least_one_percent": 52,
            "at_least_five_percent": 5,
        },
        "any_candidate": {"at_least_one_percent": 75},
        "single_percent": 1,
        "hindsight_percent": 4,
    }
    keys = [key for key, _ in paper.NAMES]
    text = paper.methods(
        {
            "methods": dict.fromkeys(keys, m),
            "cost_per_quartet": {key: {"input": 9383, "output": 1321.2} for key in keys},
        }
    )
    assert "Founder rule & 2.00 & 48.00 & 5.00 & 1" in text
    assert "Same count & 1.00 & 2.00 & 4.00 & 75.00 & 52.00 & 9,383 & 1,321" in text


def test_render_all_ties_and_constant_zero_curves(tmp_path):
    curves = [
        {"charged_per_search": 8 * i, "best_percent": 0, "arm": arm}
        for arm in ("fresh", "wrist")
        for i in range(1, 11)
    ]
    groups = [{"group": i, "edits": i % 5} for i in range(1, 13)]
    methods = {
        k: dict.fromkeys(("single_percent", "rate_percent", "hindsight_percent"), 0)
        for k, _ in paper.NAMES
    }
    zero = {"effect_pp": 0, "student_95_pp": None, "group_pp": [0] * 12}
    tests = {"primary": zero, "secondary": zero}
    records = [
        {
            "rep": str(i + 1),
            "counts": ["0", "", str(3 if b == "W" else 0)],
            "branch": b,
            "W": "0",
            "E": str(int(i == 3)),
            "wins": "1",
            "deployed": i == 3,
        }
        for i, b in enumerate("WEWE")
    ]
    assignments = ["EEWW", "EWEW", "EWWE", "WEEW", "WEWE", "WWEE"]
    save(
        tmp_path,
        {
            "example": (figures.example, (records, assignments)),
            "effects": (figures.effects, (groups, tests)),
            "efficiency": (figures.discovery, (curves, methods)),
        },
    )
    for name in ("example", "effects", "efficiency"):
        assert (tmp_path / f"{name}.pdf").read_bytes().startswith(b"%PDF")
    fig = figures.effects(groups, tests)
    FigureCanvasAgg(fig).draw()
    assert len(fig.axes) == 2
    assert fig.axes[0].get_xlim() == fig.axes[1].get_xlim()
