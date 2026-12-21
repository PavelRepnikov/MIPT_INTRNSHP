"""The offline reader embeds plain-text model outputs, including on an all-rejection run."""

import json
from html.parser import HTMLParser

from lessons import journal, probe, publish, selection, ties, view
from search import logs
from tests import test_lesson_evidence

empty = test_lesson_evidence.empty


class Count(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.scripts.append(dict(attrs).get("type", "inline"))
        ident = dict(attrs).get("id")
        if ident:
            self.ids.append(ident)


def empty_reader(tmp_path, empty, monkeypatch):
    dest = tmp_path / "results"
    monkeypatch.setattr(publish, "OUT", dest)
    monkeypatch.setattr(probe, "OUT", tmp_path / "probe.json")
    monkeypatch.setattr(ties, "FROZEN", tmp_path / "alternatives.json")
    monkeypatch.setattr(ties, "OBSERVED", tmp_path / "observed.json")
    readings = {**probe.context(empty), "results": []}
    logs.write(probe.OUT, readings)
    logs.write(journal.RECEIPTS / "choices.json", selection.document(empty))
    logs.write(ties.FROZEN, ties.select(empty))
    logs.write(ties.OBSERVED, ties.observe(empty, logs.read(ties.FROZEN)))
    publish.write(publish.outputs(empty, readings), dest)
    data = view.details(logs.read(dest / "journal.json"), {"groups": [], "movies": []})
    data["checks"] = {}
    return data


def test_untrusted_strings_and_coded_journal(empty, tmp_path, monkeypatch):
    data = empty_reader(tmp_path, empty, monkeypatch)
    assert len(data["programs"]) == 54 and len(data["pairs"]) == 6
    assert len(data["curves"]) == 72 and len(data["transfer"]) == 36
    attack = "</script><script>window.injected=true</script>&\u2028"
    data["programs"]["1/peg-prefix-01"]["text"] = attack
    assert json.loads(view.encode(data)) == data
    html = view.render(data)
    assert attack.encode() not in html and b"__PAYLOAD__" not in html
    assert b"innerHTML" not in html and b"eval(" not in html
    parser = Count()
    parser.feed(html.decode())
    assert parser.scripts == ["application/json", "inline"]
    assert len(parser.ids) == len(set(parser.ids))
