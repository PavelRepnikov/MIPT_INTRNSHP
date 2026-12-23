"""An offline suggestion must use only matched training coverage of that history."""

from copy import deepcopy

import pytest

from contrast import around, intervals, signals, telemetry


def history():
    u = "u"
    folder = u + "/requests/F"
    spec = {
        "sites": [
            {"kind": "trace255", "line": 88},
            {"kind": "then", "line": 31},
            {"kind": "Assign", "line": 50},
        ],
        "eligible": 3,
        "variants": {"D.0": "hash"},
    }
    obs = {"stage": "fork", "unit": u, "shadow": "hash", "version": "D.0", "status": "matched"}
    measured = [{**obs, "index": i, "hit": f"{n:030x}"} for i, n in enumerate([2, 4, 0, 0, 7], 1)]
    measured[3]["status"] = "diverged"
    v = {
        "name": "D.0",
        "v": 0,
        "train": [{"result": r} for r in ["truncated"] * 4 + ["policy_error", "interrupted"]],
    }
    rows = {
        "D": {"arm": "standard", "turn": 1, "versions": [v]},
        "F": {"turn": 2, "arm": "standard"},
    }
    req = {
        "aliases": {"D": "C"},
        "latest": "C",
        "arm": "standard",
        "shown": ["C"],
        "cuts": [],
        "input_estimate": 10,
        "body": {
            "messages": [{"content": "system"}, {"content": "example" + telemetry.LABEL + "C.0"}]
        },
    }
    files = {
        "manifest.json": {"design": {"units": {u: {"task": "peg"}}, "ledger": [folder]}},
        u + "/fork/peg/seal.json": {"data": {"rows": rows}},
        folder + "/request.json": req,
    }
    return files, {u: {"D": spec}}, measured


def test_private_events_seeds_later_stages_cameras_and_other_arms_excluded():
    data = history()
    before = deepcopy(data)

    def project(parts):
        return telemetry.project(*parts, count=lambda b: 10)

    r = project(data)
    assert data == before
    card = r["maps"]["by_slot"]["1"]
    assert card["experiment"] == "C" and card["log"] == ["000???"]
    assert card["edit"] == ["110???"] and card["locations"][0] == ["log", [88], ["000???"]]
    assert card["locations"][1] == ["then", [31], ["100???"]]
    assert r["map_cost"][0]["usable"] == 1
    _, _, measured = data
    for m in measured:
        m.update(seed=28, next=1, private=9999, hit=f"{int(m['hit'], 16) | (1 << 119):030x}")
    measured.extend([dict(measured[0], stage=p) for p in ("validation", "test")])
    measured.append(dict(measured[0], version="C.0", hit="ff"))
    assert project(data) == r
    files = data[0]
    files["u/requests/F/request.json"]["cuts"] = ["C"]
    assert project(data)["map_cost"][0]["usable"] == 0
    files["u/fork/peg/seal.json"]["data"]["rows"]["D"]["arm"] = "paired"
    with pytest.raises(ValueError, match="predecessor"):
        project(data)


def test_partial_line_maps_must_not_suggest_absent_sites_were_unreachable():
    files, specs, measured = history()
    sites = specs["u"]["D"]
    assert telemetry.card("C", {**sites, "sites": []}, [[None] * 6])["log"] == []
    measured[0]["shadow"] = "wrong_source"
    with pytest.raises(ValueError, match="same training version"):
        telemetry.project(files, specs, measured, count=lambda b: 10)


def test_token_ceiling_applies_to_the_complete_body():
    files, specs, measured = history()

    def cost(body):
        return 24001 if telemetry.HEADER in body["messages"][1]["content"] else 10

    result = telemetry.project(files, specs, measured, count=cost)
    row = result["map_cost"][0]
    assert row["fits"] == row["usable"] == 0 and row["added_tokens"] == 23991


def windows():
    files, _, _ = history()
    v = files["u/fork/peg/seal.json"]["data"]["rows"]["D"]["versions"][0]
    v["signals"] = [{"self": {"effect_at": s}} for s in (10, 4, None, None, 10, None)]
    for t in v["train"]:
        t["steps"] = 20 if t is v["train"][0] else 5
    rows = []
    for i, t, offsets in ((1, 10, (-5, 0, 10)), (2, 4, (0,))):
        for delta in offsets:
            rows.append(
                {
                    "unit": "u",
                    "stage": "fork",
                    "index": i,
                    "version": "D.0",
                    "step": t + delta,
                    "offset": delta,
                    "z_mm": 95 + delta,
                    "gap_mm": 25 - delta,
                    "next_grip_sign": "" if delta == 10 else -1,
                    "fault": 0,
                }
            )
    return files, rows, {"1": {"experiment": "C", "locations": []}}


def test_exact_visible_measurements_and_clipped_windows(monkeypatch):
    example = {
        "hand": [[10, 1, 2, 95, 25, -1], [20, 1, 3, 105, 15, None]],
        "readings": [[10, 255, 1]],
    }
    monkeypatch.setattr(
        around.export,
        "samples",
        lambda r: {"C.0": {"1": example, "2": {"readings": "unavailable"}}},
    )
    files, rows, maps = windows()
    before = deepcopy((files, rows, maps))

    def count(body):
        text = body["messages"][1]["content"]
        return 10 + (1 if around.HEADER in text else 0) + (23990 if telemetry.HEADER in text else 0)

    result = around.project(files, rows, maps, count=count)
    assert (files, rows, maps) == before
    assert result["around"]["by_slot"]["1"]["rows"] == [
        [0, 1, 10, [90, 30, -1], [95, 25, -1], [105, 15, None]],
        [0, 2, 4, None, [95, 25, -1], None],
    ]
    left, right = result["around_delivery"]
    assert left["both"] == left["tag_at_L"] == left["available_ten"] == 1
    assert right["both"] == right["hand"] == right["available_ten"] == right["tag_at_L"] == 0
    assert [(r["mode"], r["fits"]) for r in result["around_cost"]] == [("hand", 1), ("both", 0)]
    rows.extend(dict(rows[0], stage=s, z_mm=200) for s in ("test", "validation"))
    rows.extend([dict(rows[0], version="C.0"), dict(rows[0], unit="other")])
    for r in rows:
        r.update(seed=11, grasp=1, score=1)
    assert around.project(files, rows, maps, count=count) == result
    example["hand"][0][4] += 1
    with pytest.raises(ValueError, match="agree"):
        around.project(files, rows, maps, count=count)


def test_hand_measurement_requires_precise_origin(monkeypatch):
    files, rows, maps = windows()
    monkeypatch.setattr(around.export, "samples", lambda r: {})
    with pytest.raises(ValueError, match="one record"):
        around.training(rows + [rows[0]])
    with pytest.raises(ValueError, match="available observations"):
        around.project(files, rows[1:], maps)
    with pytest.raises(ValueError, match="public sample"):
        around.training([dict(rows[0], gap_mm=12345)])


def packet(events, n=25):
    return {
        "notes": {"status": "matched", "events": events},
        "hand": [[0, 0, i, 300 - i] for i in range(n + 1)],
        "episode": {"actions": [[0, -1] for _ in range(n)]},
    }


@pytest.mark.parametrize(
    ("events", "kind", "expected"),
    [
        ([(0, 255, 1, 1), (2, 255, 1, 0), (3, 255, 1, 1)], "L+", 3),
        ([(0, 255, 1, 0), (7, 255, 1, -1), (8, 255, 0, 0), (12, 255, 1, 0)], "L0", 8),
        ([(0, 255, 1, 1), (5, 255, 0, -1)], "R", 0),
        ([(2, 255, 0, 0)], "R0", None),
        ([(0, 255, 0, 4)], "?", None),
        ([], "?", None),
    ],
)
def test_control_changes_only_time_and_samples(events, kind, expected):
    item = packet(events)
    mark = signals.read(item)
    a, b = intervals.compare("u", 1, 2, 1, {"result": "truncated", "steps": 25}, mark, item)
    assert a[:4] == b[:4] == [2, 1, kind, expected]
    if expected is not None:
        assert a[4] == expected
    else:
        assert a == b
    assert b[4] == intervals.random_time("u", 1, 1, 25)
    assert [r[0] for r in a[-1]] == [r[0] for r in b[-1]]
    for x in (a, b):
        for offset, z, gap, sign in x[-1]:
            assert z == offset + x[4] and gap == 300 - z and sign == (None if z == 25 else -1)


def test_control_keeps_both_endpoints_without_fabricating_data():
    for steps in (1, 9, 15, 16, 100, 1000):
        for tick in (0, steps - 1):
            t = packet([(tick, 255, 1, 0)], steps)
            a, b = intervals.compare(
                "u", 1, 0, 6, {"result": "success", "steps": steps}, signals.read(t), t
            )
            assert len(a[-1]) == len(b[-1]) > 0
            assert a[4] == tick and 0 <= b[4] < steps
            assert all(0 <= x[4] + obs[0] <= steps for x in (a, b) for obs in x[-1])


def test_only_same_history_training_measurements_may_shift_the_window(monkeypatch):
    files, _, _ = history()
    v = files["u/fork/peg/seal.json"]["data"]["rows"]["D"]["versions"][0]
    t = packet([(0, 255, 1, 0), (7, 255, 1, 0)])
    trials = []
    for i, r in enumerate(v["train"], 1):
        r["steps"] = 25
        trials.append(
            {
                "unit": "u",
                "task": "peg",
                "arm": "standard",
                "version": "D.0",
                "stage": "fork",
                "outcome": r["result"],
                "index": i,
            }
        )
    v["signals"] = [{"self": signals.read(t)} for _ in trials]

    def fetch(row):
        assert row["stage"] == "fork" and row["index"] <= 4 and row["version"] == "D.0"
        return t

    def count(body):
        text = body["messages"][1]["content"]
        return 10 if intervals.HEADER not in text else 24000

    result = intervals.schedule(files, trials, fetch, count=count)
    assert result["interval_cost"][0]["usable"] == 1
    assert [r["kind"] for r in result["interval_events"]] == ["L0"] * 4 + ["fault"] * 2
    trials.extend(
        [
            dict(trials[0], stage="validation"),
            dict(trials[0], stage="test"),
            dict(trials[0], version="C.0"),
        ]
    )
    t["episode"].update(seed=98, milestones={"lift": 10}, layout_hash="unrelated")
    for hand in t["hand"]:
        hand[:2] = [20, 30]
    assert intervals.schedule(files, trials, fetch, count=count) == result
    monkeypatch.setattr(intervals.d, "MAX_BYTES", 30)
    assert intervals.schedule(files, trials, fetch, count=count)["interval_cost"][0]["usable"] == 0
    trials[1]["arm"] = "paired"
    with pytest.raises(ValueError, match="matching history"):
        intervals.schedule(files, trials, fetch, count=count)
