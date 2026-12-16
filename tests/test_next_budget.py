"""An exact check of the illustrative empirical design calculation."""

from itertools import product
from statistics import mean, pvariance

import pytest

from report import next_budget as calc


@pytest.mark.parametrize(
    "a",
    [
        [[-100, 100], [0, 0]],
        [[1, 1], [3, 3]],
        [[0, -2, 7], [0, -2, 7]],
        [[4, 4], [4, 4]],
        [[-1, 1], [1, -1]],
        [[0], [3]],
        [[-2, 5]],
    ],
)
def test_empirical_variance_is_exact_over_all_paired_draws(a):
    observed = calc.decompose(a)
    for m, n in ((1, 1), (2, 2), (2, 3), (3, 2)):
        estimates = [
            mean(a[i][j] for i in rows for j in cols)
            for rows in product(range(len(a)), repeat=m)
            for cols in product(range(len(a[0])), repeat=n)
        ]
        data = calc.precision(observed, m, n)
        assert observed["effect_pp"] == pytest.approx(mean(estimates))
        assert data["sd_pp"] ** 2 == pytest.approx(pvariance(estimates))
        shares = sum(data[k + "_percent"] for k in calc.COMPONENTS)
        assert shares == pytest.approx(100 if pvariance(estimates) else 0)


def test_same_simulator_assignments_can_change_request_ceiling():
    values = [calc.budget(m, n) for m, n in calc.SCENARIOS[:4]]
    assert {v["assigned"] for v in values} == {19800}
    assert [v["requests"] for v in values] == [480, 720, 960, 1200]
    for v in values:
        assert v["assigned"] == v["search"] + v["validation"] + v["assessment"]
        assert v["slots"] == 30 * v["repetitions"]
    for m, n in [(0, 1), (3, -1), (3.1, 2), (True, 1)]:
        with pytest.raises(ValueError):
            calc.budget(m, n)
    for panel in [[], [[]], [[0], [1, 2]]]:
        with pytest.raises(ValueError):
            calc.decompose(panel)


def test_missing_shared_source_is_scored_once_without_breaking_pairing():
    task = calc.design.PRIMARY[0]
    programs = [
        {
            "role": "selected",
            "job": f"{task}/1/{m}",
            "repetition": 1,
            "conditions": {"full": p, "hide_peg": "hidden"},
        }
        for m, p in (("phase", "a"), ("fresh", "f"))
    ]
    cases = [
        {
            "policy": p,
            "scene": s,
            "native": (p, s) in {("a", 1), ("f", 2), ("hidden", 1)},
            "lost": (p, s) == ("f", 1),
        }
        for p in ("f", "a", "hidden")
        for s in (1, 2)
    ]
    a, b = (calc.contrast(programs, cases, [2, 1], score_lost=key) for key in (False, True))
    assert a["phase"] == [[-100, 100]]
    assert b["phase"] == [[-100, 0]]
    assert a["estimate"] == b["estimate"] == [[0, 0]]
    with pytest.raises(ValueError, match="unique"):
        calc.contrast(programs, cases + cases[:1], [1, 2])
    with pytest.raises(ValueError, match="distinct"):
        calc.contrast(programs, cases, [2, 2])


def test_rebuild_uses_the_original_panel_and_rejects_tampering(tmp_path):
    path = tmp_path / "local"
    results = calc.publish(path, verify=False)
    assert calc.publish(path, verify=True) == results
    assert len(calc.rows(path / "paired.csv")) == 30 * 108 * 2
    assert "__EVIDENCE_JSON__" not in (path / "index.html").read_text()
    with pytest.raises(FileExistsError):
        calc.publish(path, verify=False)
    (path / "scenarios.csv").write_text("empty\n")
    with pytest.raises(ValueError, match="scenarios"):
        calc.publish(path, verify=True)
