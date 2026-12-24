"""Replay selectors, unmodified model code and inert viewer payloads."""

import json
from html.parser import HTMLParser
from types import SimpleNamespace

import pytest

from contrast import credit, demo, films, signals, view
from evaluator import sandbox
from tests.test_contrast import material
from tests.test_discovery_loop import generated


def example(i, n, arm, **extra):
    return {
        "unit": "x",
        "stage": "test",
        "task": "peg",
        "case": 1,
        "repeat": 1,
        "index": i,
        "seed": i + 1,
        "record": n + "/" + str(i),
        "version": n,
        "arm": arm,
        "outcome": "truncated",
        "policy": "opaque",
        "fault": 0,
        "steps": 100,
        "layout": str(i),
        "reset": str(i + 100),
        **dict.fromkeys(("success", "H", "lift", "next", "after", "ordered"), 0),
        **dict.fromkeys(("run", "witness", "effect", "run_at", "effect_at")),
        **extra,
    }


def test_both_versions_on_first_and_success_scene_and_reject_wrong_camera():
    choices = {"x": {"new": {"standard": "C.1", "paired": "D.0"}}}
    rows = [example(i, "C.1", "standard") for i in (1, 2)]
    rows.extend(
        [example(1, "D.0", "paired"), example(2, "D.0", "paired", success=1, outcome="success")]
    )
    result = films.select(rows, choices, [])
    assert len(result) == 2 and result[0]["index"] == 1
    assert "first" in result[0]["reasons"]
    assert {"success", "branches"} <= set(result[1]["reasons"])
    rows[-1]["reset"] = "other"
    with pytest.raises(ValueError, match="observation"):
        films.select(rows, choices, [])


def test_lookup_uses_archived_and_new_logger_headers():
    cases, units = material()
    path, u = next(iter(units.items()))
    rows = credit.anchors(cases, u)
    slot = SimpleNamespace(name="C", turn=1, key=u["task"], arm="paired")
    text = "def act(obs):\n    trace(255,V-1,-1)\n    return [0]*7\n"
    rows["C"] = credit.propose(slot, {"leader": "B.0"}, {"generation": generated(text)}, rows)
    files = {
        "manifest.json": {"design": {"units": units}},
        "choices.json": {"choices": {path: {"new": {"paired": "C.2", "standard": None}}}},
        f"{path}/fork/{u['task']}/seal.json": {"data": {"rows": rows}},
    }
    assert demo.lookup(files, path, "paired")[2] == signals.bind(text, 2)
    assert (
        sandbox.identifier(demo.lookup(files, path, "B.0")[2]) == rows["B"]["versions"][0]["policy"]
    )
    with pytest.raises(ValueError, match="accepted version"):
        demo.lookup(files, path, "standard")


def test_markup_from_experimental_source_is_inert():
    bad = "</script><img src=x onerror=alert(1)>"

    class Inspect(HTMLParser):
        def handle_starttag(self, tag, attrs):
            assert tag != "img"
            assert not any(key.startswith("on") for key, _ in attrs)

    subject = {"text": bad, "movies": {"clips": {"r": {"name": 'a" onclick="bad'}}}}
    page = view.render(subject).decode()
    Inspect().feed(page)
    value = page.split('id="data">', 1)[1].split("</script>", 1)[0]
    assert json.loads(value) == subject and bad not in page
    assert "'sha256-" in page and "__HASH__" not in page
    assert "innerHTML" not in page


def test_case_studies_require_two_exactly_matched_training_executions():
    rows = [example(3, f"C.{i}", "paired", stage="fork", base="B.0") for i in [0, 1]]
    pair = ("estimate", "fork", 1, 3, "C.0", "C.1")
    films_list = films.select(rows, {}, [], [pair])
    assert len(films_list) == 1 and films_list[0]["reasons"] == ["estimate"]
    assert films_list[0]["stage"] == "fork" and films_list[0]["index"] == 3
    rows[1]["record"] = rows[0]["record"]
    with pytest.raises(ValueError, match="paired illustration"):
        films.select(rows, {}, [], [pair])


def test_identical_self_reports_can_accompany_opposite_outcomes_in_validation():
    rows = []
    for i, better in ((10, 2), (11, 0)):
        for v in (0, 2):
            rows.append(
                example(
                    i,
                    f"C.{v}",
                    "standard",
                    stage="validation",
                    effect=int(v == 0),
                    lift=1,
                    next=int(v == better),
                )
            )
    options = [item for item in films.ILLUSTRATIONS if item[0].startswith("refit_")]
    pairs = films.select(rows, {}, [], options)
    assert [r["index"] for r in pairs] == [10, 11]
    assert [[c["effect"] for c in r["clips"]] for r in pairs] == [[1, 0], [1, 0]]
    assert [[c["next"] for c in r["clips"]] for r in pairs] == [[0, 1], [1, 0]]
    with pytest.raises(ValueError, match="development panels"):
        films.select(rows, {}, [], [("example", "test", 1, 11, "C.0", "C.2")])


def test_policy_discrepancy_keeps_original_length(monkeypatch, tmp_path):
    trial = {
        "case": "7",
        "version": "B.0",
        "stage": "test",
        "index": "119",
        "record": "id",
        "steps": "9",
        "seed": "12",
        "outcome": "policy_error",
        "distinct": "1",
    }
    report = {
        "record": "id",
        "commands": "length_only",
        "repeat_steps": "6",
        "repeat_outcome": "policy_error",
        "match": "False",
        "same_prefix_states": "True",
        "same_success": "True",
        "first_action_difference": "6",
        "first_state_difference": "7",
    }
    episode = {
        "actions": [None] * 6,
        "outcome": "policy_error",
        "seed": 12,
        "error_type": "CandidateExited",
    }
    monkeypatch.setattr(view.check, "read", lambda _: {"summary": {"match": 0}})
    monkeypatch.setattr(view.check, "table", lambda _: [report])
    monkeypatch.setattr(
        view.check, "batches", lambda *a: iter([(trial, "id", {"new": {"episode": episode}})])
    )
    (row,) = view.deviations(tmp_path, [trial])
    assert (row["original"], row["repeat"], row["error"]) == (9, 6, "CandidateExited")
    assert row["prefix"] and row["same"] and row["v"] == "B.0"
    report["first_state_difference"] = "6"
    with pytest.raises(ValueError, match="matching states"):
        view.deviations(tmp_path, [trial])
    report["first_state_difference"] = "7"
    episode["seed"] = 20
    with pytest.raises(ValueError, match="same start"):
        view.deviations(tmp_path, [trial])
