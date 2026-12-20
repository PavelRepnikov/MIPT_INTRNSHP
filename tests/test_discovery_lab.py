"""Development campaigns with simulated model responses and synthetic outcomes."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from benchmarks import deepseek, splits
from discovery import design as d
from discovery import lab
from search import logs, model
from tests.test_discovery_loop import generated, report


def test_new_runs_have_explicit_inputs_and_fresh_boards(tmp_path, monkeypatch):
    cfg = lab.Experiment(("peg", "kits"), seed=11)
    assert cfg.calls == 18
    assert lab.Experiment(("peg",), seed=1, mode="local").calls == 6
    items = [s for _, s in lab.schedule(cfg)]
    assert len(items) == 18
    assert not items[6].peers()
    assert items[7].peers() == {"kits": ["kits-prefix-01", "kits-prefix-02", "kits-prefix-03"]}
    assert items[7].history() == [s.name for s in items[:3]]
    assert items[-1].history() == [
        "kits-prefix-01",
        "kits-prefix-02",
        "kits-prefix-03",
        "kits-local-04",
        "kits-local-05",
    ]
    old = d.layouts()
    panels = lab.panels(cfg)
    boards = [splits.kit_for_seed(seed, 512) for group in panels["kits"].values() for seed in group]
    assert len(boards) == len(set(boards)) == 28 and set(boards).isdisjoint(
        old["kits"]["boards"].values()
    )
    assert panels == lab.panels(cfg)
    with pytest.raises(ValueError, match=r"must be <= 124"):
        lab.panels(lab.Experiment(("peg", "kits"), seed=13, train=4, validation=8, test=113))
    for invalid in ("../escape", ".", "with space", "bad*"):
        with pytest.raises(ValueError):
            lab.directory(invalid)
    monkeypatch.setattr(lab, "LAB", tmp_path)
    for cap in (None, 17, 19):
        with pytest.raises(ValueError):
            lab.execute(lab.directory("pilot"), cfg, workers=1, limit=cap)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "kwargs",
    [
        {"tasks": ("peg",)},
        {"tasks": ("kits", "kits")},
        {"tasks": ("peg", "unknown")},
        {"common": 1},
        {"common": 7},
        {"rounds": 41},
        {"train": 0},
        {"mode": "leak"},
    ],
)
def test_bad_budgets_are_refused(kwargs):
    settings = {"tasks": ("kits", "hang"), "seed": 13, **kwargs}
    with pytest.raises(ValueError):
        lab.Experiment(**settings)


@contextmanager
def fake(root, stage, key, starts, previous, exclude, workers):
    folder = root / stage / key
    if workers:
        folder.mkdir(parents=True, exist_ok=True)
        logs.write(folder / "timing.json", {"active_s": 0.0})

    def measure(programs, *, probe=False):
        return {
            name: report(int(raw.startswith(b"V = 2")), len(starts))
            for name, raw in programs.items()
        }, []

    yield SimpleNamespace(
        root=root,
        timer=SimpleNamespace(checkpoint=lambda: None),
        measure=measure,
        summary=lambda: {"layouts": dict.fromkeys(map(str, starts), stage)},
        seeds=starts,
    )


def test_one_command_loops_and_audits_without_double_request(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(lab, "stage_book", fake)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def propose(body):
        requests.append(body)
        return generated(identity=str(len(requests)))

    monkeypatch.setattr(model, "propose", propose)
    spec = lab.Experiment(
        ("peg", "kits"), seed=12, rounds=4, common=2, train=2, validation=3, test=4
    )
    root = lab.directory("smoke")
    result = lab.execute(root, spec, workers=1, limit=spec.calls)
    assert len(requests) == spec.calls == 12
    assert result["selected"]["peg"]["transfer"] == "peg-transfer-04.2"
    assert result["test_scores"]["kits"]["local"] == {"success": 1, "fault": 0, "n": 4}
    assert result["paired"]["kits"] == lab.paired(
        {"local": report(1, 4), "transfer": report(1, 4)}, "local", "transfer"
    )
    assert result["usage"]["prefix"]["reserved"] == 4
    assert result["usage"]["local"]["training_assignments"] == 4 * 3 * 2
    for (_, slot), req in zip(lab.schedule(spec), requests, strict=True):
        assert ("Independent reports from other tasks" in str(req)) == (slot.arm == "transfer")
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unwanted request"))
    assert lab.execute(root, spec) == result == lab.execute(root, spec, workers=1, limit=spec.calls)
    with pytest.raises(ValueError):
        lab.execute(root, lab.Experiment(("peg", "kits"), seed=13))
    path = root / "requests/peg-prefix-01/request.json"
    logs.write(path, {**logs.read(path), "shown": ["modified"]})
    with pytest.raises(ValueError):
        lab.execute(root, spec)


def test_compare_feedback_holds_peer_access_fixed_and_charges_the_shared_beginning_once():
    with pytest.raises(ValueError, match="fixed context"):
        lab.Experiment(("peg", "kits"), seed=13, feedback="compare")
    spec = lab.Experiment(("peg", "kits"), seed=13, mode="transfer", feedback="compare")
    slots = [s for _, s in lab.schedule(spec)]
    assert len(slots) == spec.calls == 18
    assert lab.describe(spec)["max_diagnostic_replays"] == 36
    for s in slots:
        assert s.show_diagnostics == (s.arm == "execution")
        assert s.measure_diagnostics == (s.arm != "standard")
        assert len(s.history()) == s.turn - 1
        assert all(n.split("-")[1] in ("prefix", s.arm) for n in s.history())
        assert (s.key in s.peers()) is False
        assert len(s.peers()) == int(s.arm != "prefix")
        if s.arm == "standard":
            other = next(
                a for a in slots if a.key == s.key and a.turn == s.turn and a.arm == "execution"
            )
            assert s.peers() == other.peers()
            if s.turn == spec.common + 1:
                assert s.history() == other.history()


def test_pair_counts_include_regressions_and_faults():
    labels = {"standard": report(2, 5), "execution": report(3, 5)}
    labels["execution"].reverse()
    labels["standard"][3] = {"result": "policy_timeout"}
    assert lab.paired(labels, *lab.FEEDBACK_ARMS) == {
        "control": "standard",
        "intervention": "execution",
        "n": 5,
        "gains": 3,
        "losses": 2,
        "neither": 0,
        "both": 0,
        "difference_pp": 20.0,
    }
