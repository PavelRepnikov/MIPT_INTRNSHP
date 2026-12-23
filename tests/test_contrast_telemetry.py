"""An offline suggestion must use only matched training coverage of that history."""

from copy import deepcopy

import pytest

from contrast import telemetry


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
