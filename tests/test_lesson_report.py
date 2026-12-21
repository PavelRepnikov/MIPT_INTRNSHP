"""The offline readout is allowed to see held-out data only once all choices are sealed."""

import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from lessons import analysis, check, contrast, journal, probe, publish, selection, tables
from search import logs
from tests import test_lesson_evidence

empty = test_lesson_evidence.empty


def sample(name, arm, turn, wins, faults=0):
    return {
        "name": name,
        "arm": arm,
        "turn": turn,
        "versions": [
            {
                "name": name + ".0",
                "v": 0,
                "train": outcomes(6, wins, faults),
                "policy": "candidate:" + name,
            }
        ],
    }


def outcomes(n, wins, faults=0):
    return [
        {
            "steps": 10,
            "result": "success"
            if i < wins
            else "policy_error"
            if i < wins + faults
            else "truncated",
        }
        for i in range(n)
    ]


def test_ties_and_learning_include_rejected_programs_and_common_history():
    rows = {
        f"peg-{arm}-{turn:02d}": sample(f"peg-{arm}-{turn:02d}", arm, turn, 0)
        for turn, arm in enumerate(("prefix", "prefix", "prefix", "report", "report", "report"), 1)
    }
    rows["peg-lesson-06"] = sample("peg-lesson-06", "lesson", 6, 6)
    rows["peg-report-05"]["versions"] = []
    values = {k + ".0": outcomes(16, 0) for k, row in rows.items() if row["versions"]}
    values["peg-lesson-06.0"] = outcomes(16, 16)
    last = selection.explain(rows, values, "report", "peg-report-06.0")
    assert last["remaining"]["training_faults"] == 5 and last["remaining"]["turn"] == 1
    values["peg-prefix-02.0"] = outcomes(16, 2)
    assert selection.explain(rows, values, "report", "peg-prefix-02.0")["eligible"] == 5
    with pytest.raises(ValueError):
        selection.explain(rows, values, "report", "peg-lesson-06.0")
    curve = list(analysis.learning(rows, values, 1, "peg", "report"))
    assert [x["training_steps"] for x in curve] == [60, 120, 180, 240, 240, 300]
    assert [x["best_validation_posthoc"] for x in curve] == [0, 2, 2, 2, 2, 2]
    assert not any(x["best_training"] for x in curve)


def test_comparison_recovers_losses_and_lengths():
    assert tables.difference([[0]], [[0.00001], [1]]) == ("length_only", 1)
    assert tables.difference([[0]], [[0.000011]]) == ("changed", 0)
    assert tables.difference([], []) == ("same", None)
    assert tables.difference(None, []) == ("unavailable", None)
    a, b = [], []
    for i, (x, y, d, values) in enumerate(
        [
            ("truncated", "success", 3, (5, 6)),
            ("success", "truncated", 9, (7, 6)),
            ("policy_error", "success", 0, (None, 7)),
            ("success", "success", None, (6, 9)),
        ]
    ):
        for panel, outcome, value in ((a, x, values[0]), (b, y, values[1])):
            panel.append(
                {
                    "index": i,
                    "seed": i,
                    "outcome": outcome,
                    "steps": 10 if panel is b and d is not None else 9,
                    "v1_step": d,
                    "forecast_measure": value,
                }
            )
    counts = tables.paired(a, b)
    assert counts["gains"] == 2 and counts["losses"] == 1 and counts["both"] == 1
    assert counts["changed"] == 2 and counts["length_only"] == 1 and counts["same"] == 1
    pred = contrast.verdict(
        {"metric": "tag-1", "direction": "up"}, [(5, 6), (7, 6), (None, 7), (6, 9)]
    )
    tables.forecasts(a, b, pred)
    alternative = deepcopy(pred)
    alternative["missing"] = 0
    with pytest.raises(ValueError):
        tables.forecasts(a, b, alternative)
    with pytest.raises(ValueError):
        tables.paired(a, b[::-1])


def test_rejections_do_not_disappear_from_the_export(empty, tmp_path):
    choices = selection.document(empty)
    assert len(choices["choices"]) == 12 and not any(x["version"] for x in choices["choices"])
    logs.write(journal.RECEIPTS / "choices.json", choices)
    readings = {**probe.context(empty), "results": []}
    document = publish.outputs(empty, readings)
    dest = tmp_path / "results"
    publish.write(document, dest)
    publish.verify(document, dest)
    logs.write(tmp_path / "probe.json", readings)
    counts = check.verify(tmp_path)
    assert counts["arms"]["report"] == {"wins": 0, "faults": 768, "n": 768}
    script = tmp_path / "check.py"
    script.write_bytes(Path(check.__file__).read_bytes())
    subprocess.run([sys.executable, "-I", "-S", str(script)], check=True)
    summary = logs.read(dest / "summary.json")
    assert summary["usage"]["reserved"] == 60 and not summary["usage"]["replies"]
    assert summary["accounting"]["test"]["assignments"] == 1536
    assert summary["accounting"]["test"]["distinct"] == 0
    assert summary["uptake"]["all"]["status"] == {"rejected": 36}
    assert summary["primary"]["mean"]["difference_pp"] == [0] * 3
    with pytest.raises(ValueError):
        publish.csv_bytes([{"cell": " =SUM(A1)"}])
    (dest / "trials.csv").write_text("missing")
    with pytest.raises(ValueError):
        publish.verify(document, dest)


def test_independent_selection_and_mean_of_paired_searches():
    rows = {}
    validation = {}
    for arm in check.ARMS:
        for i, name in enumerate(check.lineage("peg", arm), 1):
            row = sample(name, name.split("-")[1], i, 1)
            code = f"# model response {name}\n"
            row["versions"][0]["policy"] = check.policy(code, 0)
            row.update(
                text=code,
                problem="",
                task="peg",
                shown=[],
                leader=None if i <= 2 else check.lineage("peg", arm)[i - 2] + ".0",
            )
            rows[name] = row
            validation[name + ".0"] = outcomes(16, 1)
    validation["peg-report-06.0"] = outcomes(16, 5)
    validation["peg-lesson-06.0"] = outcomes(16, 1, 1)
    _, choices = check.recount("peg", rows, validation)
    assert choices == {"report": "peg-report-06.0", "lesson": "peg-lesson-05.0"}
    rows["peg-lesson-06"]["shown"] = ["peg-report-05"]
    with pytest.raises(ValueError):
        check.recount("peg", rows, validation)
    rows["peg-lesson-06"]["shown"] = []
    rows["peg-lesson-05"]["text"] += "# a change"
    with pytest.raises(ValueError):
        check.recount("peg", rows, validation)
    counts = check.statistics([1.0, 0.0, -1.0])
    assert counts["mean_pp"] == 0 and counts["sd_pp"] == 1
    assert counts["positive"] == counts["tied"] == counts["negative"] == 1


def test_first_continuations_allow_only_source_substitution():
    def masked(text, block, tokens=50):
        req = {
            "body": {
                "messages": [
                    {"role": "system", "content": "test"},
                    {"role": "user", "content": text},
                ]
            },
            "input_estimate": tokens,
        }
        return check.apart_from_source(req, block)

    baseline = masked("left DATA right", "DATA")
    assert baseline == masked("left IDEA right", "IDEA")
    assert baseline != masked("left rightIDEA", "IDEA")
    assert baseline != masked("left IDEA right", "IDEA", 52)
    with pytest.raises(ValueError):
        masked("left IDEA IDEA right", "IDEA")
    with pytest.raises(ValueError):
        masked("left right", "IDEA")
