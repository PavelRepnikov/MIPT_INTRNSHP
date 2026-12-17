"""The offline pilot viewer treats all model text as inert evidence."""

import base64
import hashlib
import json
import re
from html.parser import HTMLParser

import pytest

from search import logs
from wrist import view


def test_embed_sources_inert_and_keep_script_fingerprint():
    source = {"x": "</script><img src=x onerror=alert(1)> & µ\n"}
    html = view.page(source)
    raw = html.split('<script type="application/json" id="data">')[1].split("</script>")[0]
    assert json.loads(raw) == source and "<" not in raw and "&" not in raw
    script = html.split("<script>")[1].split("</script>")[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in html
    assert "default-src 'none'" in html
    assert all(t not in script for t in (".innerHTML", "eval(", "fetch(", "new Function("))


def test_html_has_unique_ids_and_matching_controls():
    class Markup(HTMLParser):
        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if "id" in values:
                assert values["id"] not in ids
                ids.add(values["id"])
            if tag == "label":
                labels.add(values["for"])
            if tag == "a" and values["href"].startswith("#"):
                labels.add(values["href"][1:])

    ids, labels = set(), set()
    html = view.page({})
    Markup().feed(html)
    assert labels <= ids
    assert set(re.findall(r'\bget\("([A-Za-z]+)"\)', html)) <= ids


def test_placement_code_range_uses_syntax_and_patch_uses_original_parent():
    source = 'def grasp():\n    return """\ndef place():\n    pass\n"""\ndef place():\n    return 0'
    assert view.placement_range(source) == [5, 7]
    changed = source.replace("return 0", "return 2")
    job = {
        "slots": [
            {"slot": 1, "anchor": None, "policy": "a"},
            {"slot": 2, "anchor": 1, "policy": ""},
            {"slot": 3, "anchor": 1, "policy": "b"},
        ]
    }
    view.patch(job, {"a": source, "b": changed})
    final = job["slots"][-1]
    assert "patch" not in job["slots"][1]
    assert final["patch"].startswith("--- slot 1\n+++ slot 3")
    assert "-    return 0" in final["patch"] and "+    return 2" in final["patch"]


def test_invalid_proposal_shows_just_the_diagnostic_and_extra_paragraph(tmp_path):
    folder = logs.folder(tmp_path / "search" / "j", 2)
    folder.mkdir(parents=True)
    req = {"body": {"messages": [{}, {"content": "policy\n\nexact words\n\nsignature"}]}}
    logs.write(folder / "request.json", req)
    row = {
        "job": "j",
        "slot": "2",
        "request": logs.digest(req),
        "status": "invalid",
        "policy": "",
        "added": "True",
    }
    logs.write(
        folder / "decision.json", {"status": "invalid", "diagnostic": "incomplete", "parent": 1}
    )
    data = view.attach_source(tmp_path, row, {})
    assert data["paragraph"] == "exact words" and data["note"] == "incomplete"
    row["request"] = "changed"
    with pytest.raises(ValueError, match="Different request"):
        view.attach_source(tmp_path, row, {})


def test_initial_placement_commands_and_public_arrivals_are_different(tmp_path):
    from wrist.release import founders

    (tmp_path / "results").mkdir()
    (tmp_path / "results/samples.csv").write_text(
        "job,slot,tick\nW1,1,0\nW1,1,4\nW1,1,\nW1,2,2\nW1,2,3\n"
    )
    row = {
        "rep": 1,
        "arm": "wrist",
        "edit_arrivals": [0, None, 1],
        "choice": "fresh",
        "mismatch": False,
    }
    (tmp_path / "allocation").mkdir()
    logs.write(tmp_path / "allocation/choices.json", {"choices": [row]})
    slots = [
        {"status": "evaluated", "samples": {"a": [0], "b": [4], "c": [None]}},
        {"status": "failed", "samples": {"a": [2], "b": [3]}},
        {"status": "evaluated", "samples": {}},
    ]
    gate = {"arrivals": row["edit_arrivals"], "choice": "fresh", "mismatch": False}
    groups = [{"wrist": {"key": "W1", "slots": slots, "gate": gate}}]
    assert founders(tmp_path, groups) == {
        "founder_place_commands": 1,
        "founder_arrivals": 0,
        "founder_commands_only": 1,
    }
    slots[0]["samples"]["a"] = [None]
    with pytest.raises(ValueError, match="commands"):
        founders(tmp_path, groups)
    slots[0]["samples"]["a"] = [0]
    gate["choice"] = "wrist"
    with pytest.raises(ValueError, match="allocation"):
        founders(tmp_path, groups)


def test_proposed_notes_require_same_parent_and_original_warning_count(tmp_path):
    original = tmp_path / "opportunity/results/requests.csv"
    later = tmp_path / "trajectory/results/requests.csv"
    for path in (original, later):
        path.parent.mkdir(parents=True)
    identity = "job,arm,slot,anchor,first,"
    message = identity + "editable,message,extra\nW1,wrist,4,2,True,3,check motion,12\n"
    update = identity + "tool,updated\nW1,wrist,4,2,True,3,5\n"
    original.write_text(message)
    later.write_text(update)
    assert view.motion_notes(tmp_path) == {
        "W1/4": {"tool": 3, "updated": 5, "note": "check motion", "extra": 12}
    }
    later.write_text(update.replace(",4,2,", ",4,1,"))
    with pytest.raises(ValueError, match="Mismatched placement"):
        view.motion_notes(tmp_path)
    later.write_text(update.replace(",3,5", ",1,5"))
    with pytest.raises(ValueError, match="Inconsistent original"):
        view.motion_notes(tmp_path)
    later.write_text(update + update.partition("\n")[2])
    with pytest.raises(ValueError, match="longer"):
        view.motion_notes(tmp_path)
    original.write_text(message + message.partition("\n")[2])
    with pytest.raises(ValueError, match="Inconsistent original"):
        view.motion_notes(tmp_path)
