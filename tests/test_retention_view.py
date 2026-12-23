"""The offline review presents recorded data only. No script tags supplied by a model."""

import json
from html.parser import HTMLParser

from retention import films, view


def test_untrusted_markup_is_text():
    sample = {"model": "</script><script>neither()</script>\n& <style>"}
    safe = view.encode(sample)
    assert "<" not in safe and "&" not in safe and json.loads(safe) == sample
    html = view.render(sample).decode()
    assert "<script>neither" not in html and "script-src 'sha256-" in html
    assert "innerHTML" not in html and "eval(" not in html
    assert 'id="data">' + safe + "</script>" in html


def test_paired_examples_use_matching_scenes():
    rows = []
    for arm, source in (("anchor", "A.0"), ("recent", "C.0"), ("hold", "D.0")):
        for index in (1, 2):
            win = int(arm == "recent" and index == 2)
            rows.append(
                {
                    "stage": "test",
                    "unit": "case-01/repeat-01",
                    "case": 1,
                    "repeat": 1,
                    "task": "peg",
                    "version": source,
                    "record": arm + str(index),
                    "index": index,
                    "arm": arm,
                    "seed": index,
                    "steps": 50,
                    "outcome": "success" if win else "truncated",
                    "success": win,
                    "lift": int(arm == "hold"),
                    "next": win,
                    "ordered": None,
                    "H": 0,
                    "after": win,
                    "own": None,
                    "fault": 0,
                    "reset": str(index),
                    "layout": str(index),
                    "policy": arm,
                }
            )
    choices = {
        "case-01/repeat-01": {"new": {"recent": "C.0", "hold": "D.0"}, "anchors": {"hold": "A.0"}}
    }
    groups = films.select(rows, choices)
    assert groups[0]["index"] == 2
    assert [g["kind"] for g in groups] == ["branches", "gain"]
    assert all(len({x["seed"] for x in g["clips"]}) == 1 for g in groups)


def test_published_view_if_available():
    if not view.PAGE.exists():
        return

    class Tags(HTMLParser):
        def __init__(self):
            super().__init__()
            self.names = set()

        def handle_starttag(self, tag, attrs):
            d = dict(attrs)
            if "id" in d:
                assert d["id"] not in self.names
                self.names.add(d["id"])

    payload = view.collect()
    assert view.PAGE.read_bytes() == view.render(payload)
    reader = Tags()
    reader.feed(view.PAGE.read_text())
    assert {"programs", "films", "evolution", "audit", "test", "data"} <= reader.names
    assert len(payload["units"]) == 10 and len(payload["movies"]["pairs"]) >= 2


def test_static_download_links_are_local_and_escape_labels():
    import pytest

    one = {"record": "abc", "name": "c1-fork-2-F.1-003"}
    variant = {"record": "abc", "version": "F.1<svg>"}
    pair = {"case": 1, "repeat": 2, "index": 3, "stage": "fork", "clips": [variant]}
    manifest = {"items": [one], "pairs": [pair, pair]}
    html = view.gallery(manifest)
    assert html.count(".mp4") == html.count(".png") == 1
    assert "<svg>" not in html and "&lt;svg&gt;" in html
    one["name"] = "../outside"
    with pytest.raises(ValueError, match="movie stem"):
        view.gallery(manifest)


def test_native_timeline_keeps_simultaneous_steps_and_single_condition_gaps():
    from intent import check as earlier
    from retention import check

    # End indices are inclusive and start at one. Exact zero passes the peg test.
    trial = {
        "repeat": 1,
        "task": "peg",
        "arm": "recent",
        "index": 1,
        "seed": 22,
        "version": "C.0",
        "record": "x",
        "outcome": "truncated",
        "steps": 4,
        "step_lifted": "1",
        "milestones": "lifted=1",
        "success": "0",
    }
    values = [[0.08, 0.02, 0.02], [0.07, 0.0, -0.02], [0.003, -0.1, 0.0], [0.0, 0.01, 0.0]]
    raw = earlier.condition_episode(trial, values)
    report = {k: "" if v is None else str(v) for k, v in raw.items()}
    flags = check.conditions(trial, values, report)
    assert view.timeline("peg", flags, report) == [
        [[1, 0], [3, 6], [4, 5]],
        [[0, 3, 3.0], [1, 4, 10.0]],
    ]

    # Assembly uses a strict threshold. A missed release has no metric excess.
    trial.update(
        task="assembly",
        milestones="first_piece_assembled=2",
        step_first_piece_assembled="2",
        step_piece_2_lifted="",
        step_lost_insert="",
        steps=2,
    )
    values = [[0.0, -0.03, -0.02, True, True], [-0.01, -0.03, -0.02, True, False]]
    raw = earlier.condition_episode(trial, values)
    report = {k: "" if v is None else str(v) for k, v in raw.items()}
    assert view.timeline("assembly", check.conditions(trial, values, report), report) == [
        [[1, 30], [2, 15]],
        [[0, 1, 0.0], [4, 2, None]],
    ]
