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
