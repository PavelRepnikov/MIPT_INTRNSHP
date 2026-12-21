"""Multiple trace writes are observable without changing any evaluated controller."""

from copy import deepcopy

import pytest

from benchmarks import deepseek
from discovery import contrast, execution, instruments, lab, probes, program, prompts, telemetry
from search import model
from tests.test_discovery_loop import fixture, generated
from tests.test_discovery_program import Sensors

TEXT = """alias=trace
def another(n):
    trace(6, n * 0.125, -1.5)
def act(obs):
    step = mem.get("step", 0)
    mem["step"] = step + 1
    if step==0:
        trace(8, 1024)
        another(5)
        alias(1, -0.5)
    elif step==1:
        for i in range(5): trace(8+i,i)
    elif step==2:
        trace(7)
        trace(7, 0)
    elif step==3:
        trace(255,1,2,3,4,5,6)
    return [step/8]*7
"""


def episode():
    return {
        "episode": {
            "actions": [[i / 8] * 7 for i in range(5)],
            "milestones": {"private": 7},
            "seed": 88114747,
        },
        "notes": {
            "status": "matched",
            "events": [
                [0, 1, -0.5, 0, 0, 0, 0, 0],
                [1, 12, 4, 0, 0, 0, 0, 0],
                [2, 7, 0, 0, 0, 0, 0, 0],
                [3, 255, 1, 2, 3, 4, 5, 6],
            ],
        },
    }


def observe(expected, code=TEXT):
    program.inspect(code)
    env = Sensors()
    obs, _ = env.reset(1, {"reconfigure": True})
    marked = execution.instrument(code, 0, signals=True)
    source, returns = marked
    with probes.worker(env.spec.id, source) as worker:
        observer = instruments.Observer(worker, expected, returns, telemetry.sites(code))
        for _ in range(len(expected["episode"]["actions"]) + 1):
            observer.observe(obs)
        audit = observer.finish()
    return audit, marked


def test_recover_lost_values_and_preserve_aliases_clipping_and_final_events():
    result = episode()
    original = deepcopy(result)
    audit, marked = observe(result)
    assert audit["status"] == "matched"
    lines = instruments.verify(audit, result, marked, TEXT)
    assert lines == [18] * 5
    stream = audit["stream"]
    assert stream[0][3][0][:3] == [8, 8, 1024]
    assert stream[0][3][1][:4] == [3, 6, 0.625, -1.5]
    assert stream[0][3][2][:3] == [0, 1, -0.5]
    assert stream[1][2] == 5 and [r[1] for r in stream[1][3]] == [8, 9, 10, 12]
    assert stream[4][3] == []
    view = instruments.public(stream)
    assert view["clipped_steps"] == 1
    assert [3, 6, 1, 0, 0, 0, [0.625, -1.5], [0.625, -1.5]] in view["writes"]
    assert [0, 1, 1, 1, 0, 0, [-0.5], [-0.5]] in view["writes"]
    assert "private" not in str(view) and "88114747" not in str(view)
    assert original == result


@pytest.mark.parametrize("kind", ["action", "final", "invalid"])
def test_a_single_mismatch_discards_all_writes(kind):
    result = episode()
    if kind == "action":
        result["episode"]["actions"][-1][1] = 0.4375
    if kind == "final":
        result["notes"]["events"][-1][2] = 7
    source = TEXT if kind != "invalid" else TEXT.replace("trace(7)", "trace(7,1025)")
    audit, marked = observe(result, source)
    assert audit["stream"] == [] and audit["status"] != "matched"
    assert instruments.verify(audit, result, marked, source) is None


def test_checked_numeric_format_and_camera_observations():
    data = [[8, 3**5 + 6, 0, []], [8, 3, 1, [[8, 8, 2, 0, 0, 0, 0, 0]]]]
    assert list(instruments.calls(data)) == [
        [0, "track_peg", False],
        [0, "box_pose", True],
        [1, "track_peg", True],
    ]
    assert instruments.public(data)["vision"]["track_peg"] == [2, 1, 0, 1, 1]
    result = {"episode": {"actions": [[0] * 7] * 2}}
    assert instruments.validate(data, result, [8], [(8, 8)]) == [8, 8]
    assert instruments.unpack([255, 0.25, 728 + 127 / 128, 0, 0, 0, 768]) == (
        8,
        728,
        127,
        [0, 0, 0, 24576],
    )
    for header in [
        None,
        [255, 1],
        [1, 1, 0, 0, 0, 0, 0],
        [255, 1, 729, 0, 0, 0, 0],
        [255, 1, 0, 1, 0, 0, 0],
        [255, 1.3, 0, 0, 0, 0, 0],
    ]:
        with pytest.raises(ValueError):
            instruments.unpack(header)
    for i, value in [
        (0, 9),
        (1, 729),
        (2, 0),
        (3, [[8, 8, 0, 0, 0, 0, 0, float("nan")]]),
        (3, [[8, 8, 2048, 0, 0, 0, 0, 0]]),
        (3, [[8, 9, 0, 0, 0, 0, 0, 0]]),
    ]:
        altered = deepcopy(data)
        altered[1][i] = value
        with pytest.raises(ValueError):
            instruments.validate(altered, result, [8], [(8, 8)])


def test_signals_are_visible_only_for_shown_experiments_in_intervention():
    spec = lab.Experiment(
        ("peg", "kits"), seed=13, mode="contrast", feedback="compare-signals", common=3, rounds=5
    )
    assert spec.arms == ("execution", "signals")
    assert lab.describe(spec)["max_diagnostic_replays"] == spec.calls * 3
    rows = {}
    for _, slot in lab.schedule(spec):
        entry = fixture(slot)
        entry.update(
            execution={"layout": 0},
            signals={"tag": "site of " + slot.name},
            diagnostics={"private": "hidden"},
        )
        req = contrast.request(slot, rows) if slot.test_reuse else execution.request(slot, rows)
        text = req["body"]["messages"][-1]["content"]
        if slot.turn <= 2:
            assert req == prompts.request(slot, rows)
        else:
            assert "Execution evidence" in text
        assert "hidden" not in text
        assert ("Extra signal audit" in text) == (slot.arm == "signals")
        assert ("Offered IDs" in text) == (slot.arm != "prefix")
        for name in rows:
            assert ("site of " + name in text) == (slot.arm == "signals" and name in req["shown"])
        rows[slot.name] = entry
    with pytest.raises(ValueError):
        lab.Experiment(("peg", "kits"), seed=13, feedback="compare-signals", mode="paired")


@pytest.mark.sim
def test_two_feedback_conditions_observe_identical_sources_then_reaudit(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "LAB", tmp_path)
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    requests = []

    def reply(body):
        requests.append(body["messages"][-1]["content"])
        return generated(f"""test_label={len(requests)}
def act(obs):
    if mem: raise ValueError('end test')
    mem['n']=1
    robot.landmarks(obs,'peg')
    trace(1,0.125)
    trace(2,0.375)
    return [0.]*7
""")

    monkeypatch.setattr(model, "propose", reply)
    config = lab.Experiment(
        ("peg",),
        seed=9207,
        rounds=3,
        common=2,
        mode="local",
        feedback="compare-signals",
        train=1,
        validation=1,
        test=1,
    )
    root = lab.directory("signals")
    result = lab.execute(root, config, workers=1, limit=config.calls)
    assert len(requests) == config.calls == 4
    assert result["diagnostics"]["matched"] == 4
    assert result["paired"]["peg"]["intervention"] == "signals"
    assert requests[2].split("\nExtra signal audit")[0] == requests[3]
    assert '"writes":[[6,1,1,0,0,0,[0.125],[0.125]]' in requests[2]
    assert '"vision":{"landmarks":[1,' in requests[2]
    assert "Extra signal audit" not in requests[3]
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("unwanted new call"))
    assert (
        lab.execute(root, config)
        == lab.execute(root, config, workers=1, limit=config.calls)
        == result
    )
