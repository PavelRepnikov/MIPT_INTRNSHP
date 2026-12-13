"""An offline snapshot contains report fields only and never modifies a run."""

import json
from html.parser import HTMLParser

import pytest

from experiments import dashboard, records, runner
from experiments.__main__ import dispatch, parser
from tests.test_experiments import save, spec
from tests.test_search import mock_search, source


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.data = ""
        self.reading = False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self.reading = tag == "script" and dict(attrs).get("id") == "data"

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.data += data


def test_read_only_offline_dashboard_and_safe_notes(tmp_path, monkeypatch):
    calls, responses = mock_search(monkeypatch)
    attack = '</script><img src="network" onerror="bad()">&'
    design = spec(hypothesis=attack)
    path = save(tmp_path, design)
    responses.extend([source(), "invalid"])
    root, partial = runner.start(path, tmp_path / "study", live=True, stop_after=1)
    assert partial is None
    status = dashboard.snapshot(tmp_path)
    assert len(status) == 1 and not status[0]["finished"] and status[0]["proposals"] == 1
    assert "jobs" not in status[0]
    runner.advance(root, live=True)
    records.conclude(root, "analysis-only", attack, "future-only")
    digest = records.evidence_hash(root)
    dispatch(parser().parse_args(["dashboard", str(tmp_path)]))
    output = tmp_path / "index.html"
    raw = output.read_text()
    page = Page()
    page.feed(raw)
    assert len([tag for tag, _ in page.tags if tag == "script"]) == 2
    assert not any(tag == "img" or "src" in attrs for tag, attrs in page.tags)
    assert all(
        private not in raw
        for private in (
            str(root),
            attack,
            "analysis-only",
            "future-only",
            "private-token",
            "private-trace",
            "private-simulator-field",
            "layout_hash",
            "state_hashes",
            "def perceive(",
            "__EXPERIMENTS__",
        )
    )
    (row,) = json.loads(page.data)
    assert row["finished"] and row["finding"] == row["hypothesis"] == attack
    assert row["cost"]["live_calls"] == 2
    assert row["jobs"][0]["research"]["slot"] == 1
    assert dashboard.render(tmp_path).read_text() == raw
    assert records.evidence_hash(root) == digest and len(calls) == 2


def test_dashboard_refuses_overwrite_or_missing_runs(tmp_path):
    with pytest.raises(ValueError, match="No experiment"):
        dashboard.render(tmp_path)
    path = tmp_path / "custom.html"
    path.write_text("existing work")
    with pytest.raises(FileExistsError):
        dashboard.render(tmp_path, path)
    assert path.read_text() == "existing work"
    with pytest.raises(FileExistsError):
        dashboard.render(tmp_path, dashboard.TEMPLATE)
    with pytest.raises(ValueError, match="html"):
        dashboard.render(tmp_path, tmp_path / "data.json")
