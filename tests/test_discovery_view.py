"""No analysis tool should execute response text."""

import json
from html.parser import HTMLParser

import pytest

from discovery import design as d
from discovery import export, program, view
from evaluator import sandbox
from tests.test_discovery_loop import fixture


class Count(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "script":
            self.scripts.append(attr.get("type", "js"))
        if "id" in attr:
            assert attr["id"] not in self.ids
            self.ids.add(attr["id"])


def test_render_never_evaluates_or_displays_programs_as_markup():
    data = {"source": "<script>alert(1)</script></script> <!-- hi --> &", "text": "АБВ"}
    html = view.render(data).decode()
    reader = Count()
    reader.feed(html)
    assert reader.scripts == ["application/json", "js"]
    assert {
        "step",
        "branches",
        "samples",
        "source",
        "prompt",
        "code",
        "result",
        "replay",
    } <= reader.ids
    encoded = html.split('id="state">')[1].split("</script>")[0]
    assert "<" not in encoded and json.loads(encoded) == data
    assert "innerHTML" not in html and "eval(" not in html
    assert view.edits("a\nb\nc\n", "b\nx\nc\n") == [2]


def test_safe_recreation_preserves_worker_bytes_and_never_overwrites(tmp_path):
    slot = d.Slot("peg", "prefix", 1)
    row = fixture(slot)
    obj = {
        "decisions": {
            "prefix": {"peg": {"rows": {slot.name: row}}},
            "fork": {"peg": {"rows": {}}},
            "validation": {"peg": {"selected": {"local": slot.name + ".1"}}},
        },
        "calls": {slot.name: {"response": {"generation": {"source": row["text"]}}}},
    }
    chosen, source = export.rebuild(obj, "peg", "local")
    assert chosen == slot.name + ".1" and source == program.bind(row["text"], 1)
    assert export.rebuild(obj, "peg", version=chosen)[1] == source
    dest = tmp_path / "candidate.py"
    export.save(dest, source)
    assert sandbox.load_source(dest) == source
    with pytest.raises(FileExistsError):
        export.save(dest, source)
    with pytest.raises(ValueError):
        export.save(tmp_path / "data.txt", source)
    with pytest.raises(ValueError):
        export.rebuild(obj, "peg", version="unknown")
    row["text"] += "# added text"
    with pytest.raises(ValueError):
        export.rebuild(obj, "peg", "local")
