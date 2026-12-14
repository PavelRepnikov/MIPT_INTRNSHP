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
    job = row["jobs"][0]
    assert row["layouts"][job["task"]] == design["tasks"][job["task"]]["research"]
    assert job["program"] == 1
    assert [c["status"] for c in job["progress"]] == ["evaluated", "invalid"]
    assert job["progress"][1]["reached"] is None
    expected = {"operation", "slot", "parent", "status", "reached", "successes"}
    assert all(c.keys() == expected for c in job["progress"])
    assert len(job["scores"]) == job["research"]["episodes"]
    assert sum(job["scores"]) == job["research"]["successes"]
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


def test_layout_order_repeated_programs_and_interrupted_panels(tmp_path, monkeypatch):
    _, responses = mock_search(monkeypatch)
    responses.extend([source(), "invalid"])
    _, result = runner.start(save(tmp_path, spec()), tmp_path / "study", live=True)
    job = result["jobs"][0]
    panel = job["research"]
    trial = panel["trials"][0]
    panel.update(
        successes=1,
        episodes=2,
        trials=[
            {**trial, "seed": 4, "feedback": {"outcome": "truncated"}},
            {**trial, "seed": 8, "feedback": {"outcome": "success"}},
        ],
    )
    programs = {}
    a = dashboard._job(job, [8, 4], programs)
    b = dashboard._job(job, [4, 8], programs)
    assert a["scores"] == [1, 0] and b["scores"] == [0, 1]
    assert a["program"] == b["program"] == 1
    panel.update(policy="other", status="interrupted", successes=0)
    skip = dashboard._job(job, [8, 4], programs)
    assert skip["scores"] == [None, None] and skip["program"] == 2
    panel.update(policy=None, status="empty", trials=[])
    assert dashboard._job(job, [8, 4], programs)["program"] is None
    panel["successes"] = 1
    with pytest.raises(ValueError, match="scoring mismatch"):
        dashboard._job(job, [8, 4], programs)
