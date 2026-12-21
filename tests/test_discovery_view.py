"""No analysis tool should execute response text."""

import json
import shlex
import sys
from html.parser import HTMLParser

import pytest

from benchmarks import deepseek
from discovery import design as d
from discovery import export, lab, program, view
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


def test_offline_planner_uses_real_free_cli_and_combined_cap(monkeypatch, capsys):
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("plan looked for a provider key"))
    options = view.previews()
    assert set(options) == {"reuse", "peers", "signals", "fields", "library"}
    for mode, cases in options.items():
        assert len(cases) == 3
        for n, plan in enumerate(cases, 1):
            words = shlex.split(plan["command"])
            assert words[:8] == [
                "uv",
                "run",
                "--locked",
                "--offline",
                "python",
                "-m",
                "discovery.lab",
                "plan",
            ]
            assert "--live-deepseek" not in words
            monkeypatch.setattr(sys, "argv", words[6:])
            lab.main()
            details = json.loads(capsys.readouterr().out)
            assert plan["requests"] == details["request_cap"] == 16 * n
            assert (
                plan["replays"]
                == details["max_diagnostic_replays"]
                == (48 * n if mode in ("signals", "fields") else 36 * n if mode == "library" else 0)
            )
            for key, limit in details["max_rollouts"].items():
                assert plan[key] == limit
            assert ("archive" in details) == (mode in ("reuse", "peers", "library"))
            if mode == "library":
                assert details["helper_observers_per_replay"] == 1
                assert details["spec"]["mode"] == "compare-library"
            if mode == "fields":
                assert details["diagnostic_observers_per_replay"] == 2
                assert details["spec"]["feedback"] == "compare-fields"
