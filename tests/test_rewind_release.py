"""Recount tests deliberately separate from the locked scoring code."""

import json
from itertools import combinations
from statistics import mean

import pytest

from rewind import check, engine, evidence, export, movies, scoring
from search import logs


@pytest.mark.parametrize(
    ("name", "stage", "ok"),
    [
        ("assessment/raw/21/0000100000/31.json", "assessment", True),
        ("search/raw/01/0100000000/-1.json", "search", True),
        ("screen/starts/1234567890.bin", "screen", True),
        ("assessment/starts/1234567.bin", "assessment", True),
        ("screen/raw/01/0000100000/-2.json", "screen", True),
        ("search/timing.json", "search", True),
        ("screen/raw/00/0000100000/-2.json", "screen", False),
        ("assessment/raw/01/0000100000/-1.json", "assessment", False),
        ("search/raw/01/0000100000/32.json", "search", False),
        ("search/raw/02/0000100000/1.json", "screen", False),
        ("../screen/timing.json", "screen", False),
        ("screen/starts/../bad.bin", "screen", False),
        ("/screen/timing.json", "screen", False),
        ("search/starts/12345678.bin", "search", False),
        ("search/extra.txt", "search", False),
        ("..", "other", False),
    ],
)
def test_archive_members_are_restricted(name, stage, ok):
    assert evidence.allowed(stage, name) is ok


def test_bad_files_in_journal_fail_closed(tmp_path):
    p = tmp_path / "screen"
    p.mkdir()
    existing = p / "timing.json"
    existing.touch()
    assert list(evidence.names(tmp_path, "screen")) == ["screen/timing.json"]
    (p / "alias").symlink_to(existing)
    with pytest.raises(ValueError, match="symlink"):
        list(evidence.names(tmp_path, "screen"))
    with pytest.raises(FileExistsError):
        evidence.restore(p)


def test_tampering_is_detected_and_identity_is_stable(tmp_path):
    p = tmp_path / "run.json"
    packet = {"parent": 8, "move": 2, "tip": [0.1, 0, 0]}
    logs.write(p, packet)
    assert check.digest(packet) == logs.digest(packet)
    assert check.read(p.read_bytes()) == packet
    changed = json.loads(p.read_bytes())
    changed["move"] = 3
    with pytest.raises(ValueError, match="checksum"):
        check.read(json.dumps(changed))


def test_independent_trigger_agrees_at_boundary_and_declines_fallback():
    frames = [[0, [0, 0, 0], [i, 0, 0]] for i in range(7)]
    public = {"frames": frames, "axis": [1, 0, 0], "radius": 17}
    episode = {"actions": [[0.1, 0, 0, 0, 0, 0, -1]] * 6, "terminated": True, "truncated": False}
    assert check.warning(episode, public) == engine.trigger(public, episode) == 5
    frames[0][2] = None
    assert check.warning(episode, public) is engine.trigger(public, episode) is None
    frames[0][2] = [0, 0, 0]
    episode["actions"] = episode["actions"][:-1]
    frames.pop()
    assert check.warning(episode, public) is engine.trigger(public, episode) is None


def test_chance_for_k_draws_matches_enumeration():
    cases = [{"draw_wins": n} for n in (0, 1, 2, 30)]
    scores = [1 + (i == 0) + (i < 2) for i in range(30)]
    rows = export.curve(cases, [{}, {}] + [{"wins": n} for n in scores])
    assert rows[0]["expected_cases"] == 0
    assert rows[-1]["expected_cases"] == 3
    for k in (1, 2, 3):
        value = mean(
            sum(min(sample) < r["draw_wins"] for r in cases)
            for sample in combinations(range(30), k)
        )
        assert rows[k]["expected_cases"] == pytest.approx(value)
        best = mean(max(scores[i] for i in sub) for sub in combinations(range(30), k))
        assert rows[k]["expected_best_single"] == pytest.approx(best)


def test_selection_recount_omits_reference_and_resolves_ties():
    runs, data = [], {}
    cases = [(p, 5 * p + i) for p in range(1, 11) for i in range(4)]
    for p, s in cases:
        for m in range(-1, 32):
            win = int(m == 0 or (m in {3, 5, 6} and s % 5 == 0))
            steps = (50 if m == 3 else 40) if win else 100
            outcome = "success" if win else "truncated"
            data[p, s, m] = (None, 31, win, steps, outcome)
            runs.append(
                {
                    "parent": p,
                    "scene": s,
                    "move": m,
                    "trigger": 31,
                    "steps": steps,
                    "outcome": outcome,
                    "win": win,
                    "nearest_mm": 1.0,
                    "prefix": "abc",
                    "actions": str(m),
                }
            )
    summary = scoring.search(runs)
    assert check.choose(data, cases, summary) == 5
    with pytest.raises(ValueError, match="selection"):
        check.choose(data, cases, {**summary, "selected": 0})


def test_videos_take_first_stalls_in_numerical_order():
    def case(p, s, draws):
        return {
            "parent": p,
            "scene": s,
            "winners": draws,
            "trigger": 41,
            "selected": 4 in draws,
            "draw_wins": len(draws),
            "straight": 0,
            "center": 0,
            "rescued": bool(draws),
        }

    data = {
        "selected": 4,
        "cases": [
            case(3, 1, [4]),
            case(2, 11, [4]),
            case(2, 5, [3, 4]),
            case(1, 25, [7]),
            case(3, 8, []),
        ],
    }
    examples = list(movies.examples(data))
    assert [(r["parent"], r["scene"]) for r in examples] == [(2, 5), (1, 25), (3, 8)]
    assert examples[0]["moves"] == [-1, 4, 0, 1, 3]
    assert examples[1]["moves"] == [-1, 4, 0, 1, 7]
    assert examples[2]["moves"] == [-1, 4, 0, 1]
