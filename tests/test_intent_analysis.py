import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from intent import analysis, check, markers, measure, progress, publish, runtime, view
from lessons import publish as files
from search import logs
from tests.test_intent_evidence import experiment


def record(turn, text, left, right, arm="audit", state="motion"):
    def episode(z):
        action = [0.1 if state == "motion" else 0] * 6 + [-1]
        return [action], [[0, 0, z, 40], [0, 0, z, 30]], "truncated"

    name = f"peg-{arm}-{turn:02d}"
    audit = measure.assess(
        "# EXPECT: " + text + "\ndef act(o):return [V]*7",
        "",
        [[episode(x)] for x in (left, right, 0)],
    )
    return {
        "name": name,
        "text": text,
        "turn": turn,
        "task": "peg",
        "arm": arm,
        "versions": [{}, {}, {}],
        "audit": audit,
    }


@pytest.mark.parametrize(
    "text, start, end, new, previous",
    [
        ("close_z_mm down 2", 20, 18, "met", "short"),
        ("close_z_mm up 2", 17, 19, "met", None),
        ("min_z_mm down 2", 17, 15, "met", None),
        ("close_z_mm down 12", 21, 13, "short", "met"),
    ],
)
def test_changed_goals_cannot_be_mistaken_for_a_repair(text, start, end, new, previous):
    before = record(2, "close_z_mm down 8", 21, 17, "prefix", "no arm")
    curr = record(3, text, start, end)
    row = analysis.follow(1, {before["name"]: before}, curr)
    assert row["previous_verdict"] == "short" and row["current_verdict"] == new
    assert row["against_original_minimum"] == previous
    totals = analysis.transitions([row])
    assert totals["finger_only"] == totals["issued_after_idle"] == 1
    assert totals["newly_met"] == int(previous == "met")


def test_forecast_does_not_require_a_held_out_success():
    row = record(4, "close_step up 1", 12, 20)
    row["text"] = "# EXPECT: close_step up 1"
    a, b, c = row["versions"]
    a["name"], b["name"], c["name"] = "a", "b", "c"
    values = {
        "a": [{"close_step": None, "seed": 45}, {"close_step": 8, "seed": 46}],
        "b": [{"close_step": 30, "seed": 45}, {"close_step": 16, "seed": 46}],
    }
    forecast = analysis.forecast(row, values)
    assert forecast["n"] == 1 and forecast["verdict"] == "met"
    values["a"].reverse()
    with pytest.raises(ValueError, match="paired variants"):
        analysis.forecast(row, values)


def test_an_average_can_reach_its_threshold_on_one_of_six_starts():
    values = [[None, None], [None, None], [10, 10], [8, 8], [33, None], [48, 27]]
    assert check.judgment(values, "down", 5) == ("met", 3, -7)
    assert check.support(values, "down", 5) == {
        "assigned": 6,
        "eligible": 3,
        "reached": 1,
        "complete": 0,
        "every_start": 0,
    }
    assert check.support([[0, 1]] * 6, "up", 1)["every_start"] == 1
    assert check.support([[0, 1]] * 6, "up", 1.001)["reached"] == 0


def test_sealed_tables_cover_every_slot_even_with_sparse_replies(tmp_path, monkeypatch):
    root = experiment(tmp_path, monkeypatch)
    dest = tmp_path / "results"
    data = publish.outputs(root)
    files.write(data, dest)
    files.verify(data, dest)
    summary = logs.read(dest / "summary.json")
    assert summary["usage"]["reserved"] == 60
    assert summary["usage"]["replies"] == 7
    assert sum(group["wins"] for group in summary["arms"].values()) == 1
    assert sum(group["n"] for group in summary["arms"].values()) == 1536
    assert sum(group["n"] for group in summary["programs"].values()) == 60
    assert sum(group["n"] for group in summary["transitions"]["all"].values()) == 48
    assert sum(group["n"] for group in summary["transitions"]["first"].values()) == 12
    assert (
        sum(group["status"].get("met", 0) for group in summary["forecasts"]["train"].values()) == 1
    )
    index = {"test": summary["test"], "groups": [], "movies": []}
    browser = view.content(dest, index)
    assert len(browser["programs"]) == 60 and len(browser["test"]) == 12
    assert {len(scenes) for scenes in browser["test"].values()} == {128}
    assert browser["programs"]["1/peg-prefix-01"]["text"] == ""
    p = browser["programs"]["1/peg-record-03"]
    assert p["forecast"]["train"]["verdict"] == "met"
    assert p["record"]["arm"] == "record"
    assert p["record"]["text"]["record"] in p["prompt"]
    assert p["record"]["text"]["audit"] not in p["prompt"]
    assert len(p["versions"][1]["validation"]) == 16
    assert p["versions"][1]["train"][0]["value"] == 1
    assert b"__DATA__" not in view.render(browser)
    with pytest.raises(ValueError, match="same held-out data"):
        view.content(dest, {**index, "test": "other"})
    # Secondary checks should work even if several selections share one recording.
    timing = runtime.choose(root)
    assert (timing["attempts"], timing["lost"]) == (18, 0)
    assert len(timing["jobs"]) == len(list(runtime.runtime.jobs(root, timing))) == 3
    with pytest.raises(ValueError, match="timing sample before validation"):
        runtime.freeze(root, timing)
    training = markers.prepare(root)
    logs.write(markers.saved(), training)
    with pytest.raises(ValueError, match="precede validation"):
        markers.freeze(root)
    extra = progress.outputs(root, dest)
    folder = tmp_path / "diagnostics"
    files.write(extra, folder)
    assert len(check.table(folder / "accuracy.csv")) == 18
    assert len(check.table(folder / "choices.csv")) == 36
    assert len(check.table(folder / "signals.csv")) == sum(
        x["distinct"] for x in summary["accounting"].values()
    )
    outcomes = logs.read(folder / "summary.json")
    assert outcomes["training_ties"]["hold"]["n"] == 12 * 16
    assert outcomes["forecast_progress"]["command"]["validation"]["success"] == 1
    assert outcomes["forecast_progress"]["hand"]["validation"]["paired"] == 0
    logs.write(markers.saved(), {**training, "choices": []})
    with pytest.raises(ValueError, match="published markers"):
        progress.outputs(root, dest)
    logs.write(markers.saved(), training)
    shutil.copyfile(markers.__file__, tmp_path / "markers.py")
    shutil.copyfile(markers.SCOPE, tmp_path / "SIGNALS_RU.md")
    shutil.copyfile(check.__file__, tmp_path / "check.py")
    result = json.loads(
        subprocess.check_output([sys.executable, "-I", "-S", tmp_path / "check.py", "--signals"])
    )
    assert result["signals"]["paired_forecast_panels"] == 2
    assert result["signals"]["single_layout"]["requests"] == 48
    assert result["signals"]["single_layout"]["shown"] == 0
    assert result["arms"] == summary["arms"]
    counts = folder / "accuracy.csv"
    counts.write_bytes(counts.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="signal table accuracy"):
        check.signals(tmp_path)
    assert result["forecasts"]["validation"]["met"] == 1
    assert result["support_among_met"]["validation"]["assigned"] == 16
    pairs = dest / "pairs.csv"
    original = pairs.read_bytes()
    altered = original.replace(b"peg-record-03.1", b"peg-record-03.0", 1)
    assert original != altered
    pairs.write_bytes(altered)
    logs.write(
        dest / "summary.json",
        {
            **summary,
            "files": {**summary["files"], "pairs.csv": hashlib.sha256(altered).hexdigest()},
        },
    )
    with pytest.raises(ValueError, match="paired versions and scores"):
        check.verify(tmp_path)
    pairs.write_bytes(original)
    data = (dest / "forecasts.csv").read_bytes()
    forged = data.replace(b",met,", b",short,", 1)
    assert data != forged
    (dest / "forecasts.csv").write_bytes(forged)
    summary["files"]["forecasts.csv"] = hashlib.sha256(forged).hexdigest()
    logs.write(dest / "summary.json", summary)
    with pytest.raises(ValueError, match="forecast from recorded measurements"):
        check.verify(tmp_path)
    chosen = next(
        iter((root / "search" / "repeat-01" / "requests").glob("peg-audit-03/request.json"))
    )
    req = logs.read(chosen)
    req["body"]["messages"][0]["content"] += " unexpected"
    logs.write(chosen, req)
    reply = chosen.with_name("response.json")
    logs.write(reply, {**logs.read(reply), "request": logs.digest(req)})
    with pytest.raises(ValueError, match="first continuations"):
        list(analysis.generations(root))
