"""Independent model histories, shared layout panels, one group budget and two barriers."""

import sys
from contextlib import contextmanager

import pytest

from benchmarks import deepseek
from discovery import collect, donors, lab, repeats, status
from search import model
from tests.test_discovery_lab import fake
from tests.test_discovery_loop import generated


def config():
    return lab.Experiment(
        ("peg", "kits"),
        seed=811,
        mode="compare-reuse",
        archive=donors.LABEL,
        common=2,
        rounds=5,
        train=6,
        validation=16,
        test=96,
    )


def test_whole_group_cap_and_shared_archive(monkeypatch, tmp_path):
    spec = config()
    single = lab.describe(spec)
    group = repeats.plan(single, 3)
    assert repeats.plan(single, 1) == single
    assert group["request_cap"] == 48 and group["requests_per_repeat"] == 16
    assert group["max_rollouts"] == {"training": 864, "validation": 2304, "test": 1152}
    assert group["archive"]["prior_calls"] == 60
    assert repeats.part(group, 1)["panels"] == repeats.part(group, 2)["panels"] == single["panels"]
    for count in (0, -1, True, 2.0, 4):
        with pytest.raises(ValueError):
            repeats.plan(single, count)
    monkeypatch.setattr(lab, "LAB", tmp_path)
    root = lab.directory("group")
    with pytest.raises(ValueError, match="allocation"):
        lab.execute(root, spec, workers=1, count=3, limit=16)
    assert not root.exists()


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    root = lab.directory("repeat")
    calls = []

    def propose(body):
        calls.append(body)
        return generated(identity=f"proposal-{len(calls)}")

    monkeypatch.setattr(model, "propose", propose)

    @contextmanager
    def controlled(folder, stage, key, starts, previous, exclude, workers):
        if workers and stage == "validation":
            assert (root / "fork.json").is_file()
            assert len(calls) == 12
        if workers and stage == "test":
            assert (root / "validation.json").is_file()
            assert all(
                (root / repeats.label(i) / "validation" / key / "seal.json").is_file()
                for i in [1, 2, 3]
            )
        with fake(folder, stage, key, starts, previous, exclude, workers) as book:
            summary = book.summary()
            book.summary = lambda: {**summary, "distinct": 1}
            yield book

    monkeypatch.setattr(lab, "stage_book", controlled)
    spec = lab.Experiment(
        ("peg",), seed=42, common=2, rounds=3, archive=donors.LABEL, train=2, validation=3, test=4
    )
    return root, spec, calls


def test_repeated_search_never_shares_earlier_replies_or_selects_the_best_repeat(
    prepared, monkeypatch, tmp_path
):
    root, spec, calls = prepared
    result = lab.execute(root, spec, workers=1, count=3, limit=12)
    assert len(calls) == result["requests"] == 12
    assert calls[0] == calls[1] == calls[4] == calls[8]
    assert "proposal-2" in str(calls[2]) and "proposal-2" not in str(calls[6])
    assert len(result["repeats"]) == 3
    assert result["paired"]["mean"] == {
        "difference_pp": [0, 0, 0],
        "mean_pp": 0,
        "sd_pp": 0,
        "positive": 0,
        "negative": 0,
        "tied": 3,
    }
    assert sum(t["input_tokens"] for t in result["usage"].values()) == 1200
    assert len({r["digest"] for r in result["repeats"]}) == 3
    report = status.inspect(root)
    assert report["budget"]["limit"] == report["budget"]["reserved"] == 12
    assert report["budget"]["replies"] == 12
    assert "repeat-03/" in status.format_report(report)
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unexpected call"))
    assert (
        lab.execute(root, spec, workers=1, count=3, limit=12)
        == lab.execute(root, spec, count=3)
        == result
    )
    target = tmp_path / "saved.py"
    args = ["discovery.lab", "export", root.name, "peg", "transfer", "--out", str(target)]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        lab.main()
    monkeypatch.setattr(sys, "argv", args + ["--repeat", "2"])
    lab.main()
    assert "proposal-7" in target.read_text() or "proposal-8" in target.read_text()
    with pytest.raises(ValueError, match="same invocation"):
        lab.execute(root, spec, workers=1, count=2, limit=8)
    (root / "fork.json").rename(tmp_path / "lost.json")
    with pytest.raises(ValueError, match="earlier repeats sealed"):
        lab.execute(root, spec, workers=1, count=3, limit=12)


def test_lost_reply_is_charged_once_across_repeats_and_parent_pause_works(prepared, monkeypatch):
    root, spec, calls = prepared
    original = model.propose

    def interrupted(body):
        if len(calls) == 4:
            calls.append(body)
            raise RuntimeError("interrupted")
        return original(body)

    monkeypatch.setattr(model, "propose", interrupted)
    with pytest.raises(RuntimeError, match="without resending"):
        lab.execute(root, spec, workers=1, count=3, limit=12)
    costs = status.inspect(root)["budget"]
    assert costs["reserved"] == 5 and costs["remaining"] == 7 and costs["unresolved"] == 1
    assert not (root / "fork.json").exists()
    (root / "PAUSE").touch()
    with pytest.raises(collect.Paused):
        lab.execute(root, spec, workers=1, count=3, limit=12)
    assert len(calls) == 5
    (root / "PAUSE").rename(root / "continued")
    actual = lab.execute(root, spec, workers=1, count=3, limit=12)
    assert len(calls) == 12 and actual["usage"]["prefix"]["replies"] == 5
    assert status.inspect(root)["budget"]["missing"] == 1
    assert lab.execute(root, spec, count=3) == actual


def test_same_mean_can_hide_opposing_search_results():
    pairs = [{"gains": g, "losses": l, "n": 20} for g, l in [(2, 0), (0, 2), (1, 1)]]
    scores = repeats.differences(pairs)
    assert scores["difference_pp"] == [10, -10, 0]
    assert scores["mean_pp"] == 0 and scores["sd_pp"] == 10
    assert scores["positive"] == scores["negative"] == scores["tied"] == 1


@pytest.mark.sim
def test_repeated_paired_execution_in_real_simulator_without_provider(monkeypatch, tmp_path):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    messages = []

    def propose(body):
        messages.append(body)
        return generated(f"""def act(obs):
    if mem: raise ValueError('end test')
    mem['n']={len(messages)}
    return [{len(messages)}/16]*7
""")

    monkeypatch.setattr(model, "propose", propose)
    spec = lab.Experiment(
        ("peg",), seed=813, rounds=3, common=2, train=1, validation=1, test=1, archive=donors.LABEL
    )
    root = lab.directory("test")
    outcome = lab.execute(root, spec, workers=1, limit=8, count=2)
    assert outcome["requests"] == len(messages) == 8
    assert outcome["paired"]["peg"]["tied"] == 2
    assert lab.execute(root, spec, count=2) == outcome
    assert status.inspect(root)["budget"]["remaining"] == 0
