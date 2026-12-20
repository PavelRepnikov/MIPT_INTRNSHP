"""Exercise individual episode lookup using synthetic records, without a model or simulator."""

from types import SimpleNamespace

import pytest

from discovery import replay


def test_replay_labels_are_scoped_to_stage_and_selected_pool():
    start = {"name": "peg-prefix-02.0", "train": [{"result": "success"}] * 6}
    later = {"name": "peg-local-08.1", "train": [{"result": "terminated"}] * 6}
    common = {"peg-prefix-02": {"versions": [start]}}
    fork = {"peg-local-08": {"versions": [later]}}
    rows = {**common, **fork}
    test = {"selected": {"local": start["name"]}, "outcomes": {"local": start["train"] * 22}}
    val = {"outcomes": {later["name"]: later["train"] * 3}}
    for stage, source, key, i, v, panel in (
        ("prefix", {"rows": common}, start["name"], 5, start, "train"),
        ("fork", {"rows": fork}, later["name"], 0, later, "train"),
        ("validation", val, later["name"], 15, later, "validation"),
        ("test", test, "local", 127, start, "test"),
    ):
        assert replay.resolve(rows, source, stage, key, i) == (panel, v, v["train"][0])
    for stage, source, key, i in (
        ("test", test, "local", -1),
        ("test", test, "local", 128),
        ("test", test, "../other", 0),
        ("validation", val, later["name"], 16),
        ("fork", {"rows": fork}, start["name"], 0),
        ("prefix", {"rows": common}, later["name"], 0),
    ):
        with pytest.raises(ValueError):
            replay.resolve(rows, source, stage, key, i)
    test["outcomes"]["local"][0] = {"result": "interrupted"}
    with pytest.raises(ValueError, match="action stream"):
        replay.resolve(rows, test, "test", "local", 0)


def test_timeline_has_terminal_state_without_a_fake_command():
    step = [0.125] * 7
    item = {
        "episode": {"actions": [step, step], "milestones": {"near": 1, "grasped": 2}},
        "hand": [[1] * 4, [2] * 4, [3] * 4],
        "notes": {"status": "matched", "events": [[1, 4, 2, 0, 0, 0, 0, 0]]},
    }
    start, move, end = replay.timeline(item)
    assert start["action"] == step and start["milestones_at_state"] == []
    assert move["model_tag_and_values"] == [4, 2, 0, 0, 0, 0, 0]
    assert move["hand_and_gap_mm"] == [2] * 4 and move["milestones_at_state"] == ["near"]
    assert end["milestones_at_state"] == ["grasped"] and "action" not in end
    item["notes"]["status"] = "diverged"
    assert all("model_tag_and_values" not in r for r in replay.timeline(item))
    item["hand"].pop()
    with pytest.raises(ValueError, match="one more state"):
        replay.timeline(item)


def test_replay_closes_on_divergence_and_never_uses_an_agent(monkeypatch, tmp_path):
    closed = []
    env = SimpleNamespace(close=lambda: closed.append(True))
    monkeypatch.setattr(replay.sim, "make_env", lambda *a: env)
    monkeypatch.setattr(replay, "Episode", lambda **kw: kw)

    def simulate(frozen, ep, info, video):
        assert frozen.replay and frozen.env is env
        assert frozen.path == tmp_path / "frames/peg/starts"
        assert ep == {"seed": 17} and info == {} and video is None
        raise ValueError("state mismatch")

    monkeypatch.setattr(replay.recording, "replay", simulate)
    with pytest.raises(ValueError, match="state mismatch"):
        replay.simulate(tmp_path, "peg", {"episode": {"seed": 17}, "simulator": {}}, None)
    assert closed == [True]
