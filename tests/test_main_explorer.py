"""The offline reader presents untrusted policy text without running it."""

import base64
import csv
import hashlib
import json
from types import SimpleNamespace

import pytest

from evaluator import sandbox
from report import explorer
from search import logs


def test_executable_content_cannot_terminate_the_local_data_element():
    payload = {"source": "</script><script>window.injected=true</script>&\n" + "\u2028"}
    doc = explorer.page(payload)
    assert doc.count("</script>") == 2
    raw = doc.split('id="data">', 1)[1].split("</script>", 1)[0]
    assert json.loads(raw) == payload and "<" not in raw
    script = doc.split("<script>", 1)[1].split("</script>", 1)[0]
    key = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{key}'" in doc
    assert "innerHTML" not in script


def example(tmp_path, monkeypatch):
    key = "task/1/fresh"
    plan = {"slots": 1, "panels": {"task": {"search": [42]}}}
    monkeypatch.setattr(explorer.design, "jobs", lambda _: [SimpleNamespace(key=key)])
    source = b"raise ValueError('never run this text')\n"
    place = logs.folder(tmp_path / "search" / key, 1)
    place.mkdir(parents=True)
    (place / "program.py").write_bytes(source)
    logs.write(tmp_path / "manifest.json", {"identity": {"plan": plan}})
    slot = {"slot": 1, "policy": sandbox.identifier(source), "status": "evaluated"}
    logs.write(place / "decision.json", slot)
    result = {"jobs": {key: {"task": "task", "slots": [slot]}}}
    with (tmp_path / "search_trials.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "job",
                "slot",
                "scene",
                "outcome",
                "steps",
                "first",
                "reason",
                "lift",
                "arrival",
                "clearance",
                "exception",
            ]
        )
        writer.writerow([key, 1, 42, "truncated", 6, "grasp", "no_lift", "", "False", "", ""])
    return result, place / "program.py", slot


def test_slot_is_bound_to_source_and_evidence(tmp_path, monkeypatch):
    data, path, slot = example(tmp_path, monkeypatch)
    explorer._attach(data, tmp_path, tmp_path)
    assert data["sources"][slot["policy"]] == path.read_text()
    assert slot["trials"] == [["42", "truncated", "6", "grasp", "no_lift", "", "False", "", ""]]
    path.write_text("# different program")
    with pytest.raises(ValueError, match="policy"):
        explorer._attach(data, tmp_path, tmp_path)


def test_lost_layout_halts_publication(tmp_path, monkeypatch):
    data, _, _ = example(tmp_path, monkeypatch)
    (tmp_path / "search_trials.csv").write_text("job,slot\n")
    with pytest.raises(ValueError, match="assignment"):
        explorer._attach(data, tmp_path, tmp_path)
