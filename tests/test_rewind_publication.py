"""Reconcile the headline results, including the paired denominator and losses."""

import json
from collections import Counter

from rewind import contacts, design, direct, forward, intervals, retreat, scoring, view
from search import logs


def test_transfer_does_not_count_best_of_32_or_drop_the_untriggered_failures():
    pairs = view.rows("paired")
    trials = view.rows("assessment")
    parents = logs.read(design.SCREEN)["data"]["parents"]
    chosen = logs.read(design.SELECTION)["data"]["selected"]
    receipt = logs.read(design.FINAL)
    assert scoring.paired(trials, parents, chosen) == pairs
    assert scoring.assessment(pairs) == receipt["data"]
    intervals.verify(pairs, receipt["data"])
    originals = [t for t in trials if t["move"] == -2]
    assert len(originals) == 1280 and len(trials) == 2825
    assert all(t["changed"] == t["trigger"] + 1 for t in trials if t["move"] >= 0)
    assert Counter(t["outcome"] for t in originals if t["trigger"]) == {"truncated": 515}
    errors = [t for t in originals if t["outcome"] == "policy_error"]
    assert len(errors) == 5 and all(
        t["parent"] == 13 and t["trigger"] is None and t["steps"] == 48 for t in errors
    )
    for group, before, after, gained, layouts in (
        ("seen", 8, 83, 75, 40),
        ("new", 3, 64, 61, 33),
    ):
        panel = [r for r in pairs if r["group"] == group]
        assert len(panel) == 640
        gains = [r for r in panel if r["selected"] > r["original"]]
        assert len(gains) == gained and len({r["scene"] for r in gains}) == layouts
        assert len({r["parent"] for r in gains}) == 7
        assert sum(r["original"] for r in panel) == before
        assert sum(r["selected"] for r in panel) == after
        assert all(r["selected"] >= r["original"] == r["straight"] for r in panel)


def test_online_checks_bind_all_starts_and_ignore_no_differences():
    archive = logs.read(direct.DEST)
    assess = logs.read(forward.OUT)
    assert len(archive["rows"]) == 40 * 33
    assert len(assess["rows"]) == 20 * 64
    for data in (archive, assess):
        assert data["summary"]["mismatches"] == []
        assert data["summary"]["commands"] == sum(r["steps"] for r in data["rows"])
        assert data["summary"]["executions"] == len(data["rows"])
    assert archive["summary"]["successes"] == 73
    assert assess["summary"]["successes"] == 147


def test_published_viewer_reports_all_supplements_separately():
    data = view.evidence()
    assert data["stats"] == json.loads((design.HERE / "results/summary.json").read_text())
    assert view.render(data) == view.VIEWER.read_bytes()
    assert len(data["cases"]) == 40 and len(data["moves"]) == 32
    assert sum(len(v["clips"]) for v in data["videos"]) == 14
    intervals.verify_retreat(
        view.rows("paired"), view.rows("paired", retreat.DEST), data["retreat"]
    )
    assert data["contacts"]["trials"] == data["retreat"]["executions"] == 555
    for c in data["cases"]:
        assert c["zero"]["steps"] == c["trigger"] + len(c["zero"]["suffix"])
        assert c["zero"]["win"] == (c["zero"]["suffix"][-1] == 0)
    for p in ("new", "seen"):
        panel = data["contacts"]["by_group"][p]
        baseline = data["stats"]["transfer"][p]
        assert panel["win"]["trials"] == baseline["selected"]["gains"]
        assert panel["win"]["trials"] + panel["miss"]["trials"] == baseline["triggers"]


def test_two_fresh_programs_share_layout_but_do_not_share_a_history():
    rows = view.rows("trials", contacts.OUT)
    panel = {pid: {r["scene"]: r for r in rows if r["parent"] == pid} for pid in contacts.PAIR}
    common = panel[14].keys() & panel[15].keys()
    assert len(common) == 12
    assert [sum(panel[p][s]["win"] for s in common) for p in contacts.PAIR] == [0, 11]
    report = logs.read(contacts.OUT / "index.json")
    a, b = report["summary"]["videos"]
    assert a["scene"] == b["scene"] == report["binding"]["scene"] == 2124171405
    assert (a["trigger"], b["trigger"]) == (41, 73)
    assert (a["steps"], b["steps"]) == (100, 88)
    assert a["forces_n"][a["trigger"] + 12 - 1][0] > 1
    assert b["forces_n"][b["trigger"] + 12 - 1][0] <= 1
    assert b["gap_mm"][-1] == 0 and a["gap_mm"][-1] > 0
    assert (round(a["projection_mm"], 1), round(b["projection_mm"], 1)) == (88.3, 129.3)


def test_held_back_contact_and_projection_claims_use_only_the_switched_starts():
    data = view.evidence()
    trials = [r for r in view.rows("trials", contacts.OUT) if r["group"] == "new"]
    wins = [r for r in trials if r["win"]]
    misses = [r for r in trials if not r["win"]]
    assert (len(wins), len(misses)) == (61, 173)
    assert sum(r["camera_final_5_above_1n"] for r in misses) == 111
    assert sum(r["camera_peak_n"] > 1 for r in wins) == 11
    assert sum(r["camera_first_above_1n"] == r["steps"] for r in wins) == 10
    for group, pooled, same in (
        ("seen", (11777, 15450), (617, 1260)),
        ("new", (8550, 10553), (582, 900)),
    ):
        panel = data["projection"][group]["all"]
        for label, (higher, n) in (("pooled", pooled), ("same", same)):
            assert panel[label]["pairs"] == n
            assert panel[label]["higher"] == higher
            assert panel[label]["fraction"] == higher / n
    changed = data["projection"]["new"]["changed"]
    assert (changed["starts"], changed["wins"]) == (16, 11)
    assert (changed["same"]["programs"], changed["same"]["pairs"]) == (1, 6)
