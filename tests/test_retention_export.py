"""Audit projections that are never shown to the model."""

import pytest

from retention import archive, dataset, evidence, export, messages, plan
from search import logs


def test_transfer_labels_and_axis_mentions_are_different():
    for text, expected in [
        ("+X toward hole", 0),
        ("tool X along peg", 0),
        ("X axis", 0),
        ("X | visual estimate", 1),
        ("A.0, X suggests sampling", 1),
        ("ideas from X", 1),
    ]:
        assert export.transfer({"claims": {"transfer": text}}) == expected


def test_intervention_check_rejects_context_difference():
    def request(text, n):
        return {"body": messages.envelope(text, n), "leader": n, "context": logs.digest(text)}

    assert export.contrast([request("same", "C.0"), request("same", "E.1")]) == 1
    assert export.contrast([request("same", "C.0"), request("same", "C.0")]) == 0
    with pytest.raises(ValueError, match="only the recommendation"):
        export.contrast([request("same", "C.0"), request("bonus", "E.1")])


def test_archive_accepts_only_bound_paths():
    prefix = "case-01/repeat-02/"
    entry = "fork/peg/episodes/241/" + 64 * "0" + ".json"
    fixed = {"manifest.json"}
    assert evidence.allowed("fork", "manifest.json", fixed)
    assert evidence.allowed("fork", prefix + entry, fixed)
    for name in (
        "../.env",
        prefix + entry + "/..",
        prefix + "frames/starts/34.bin",
        prefix + entry + ".tmp",
        "case-31/repeat-02/" + entry,
        prefix + entry.replace("fork", "test"),
    ):
        assert not evidence.allowed("fork", name, fixed)
    assert not evidence.allowed("other", "manifest.json", fixed)
    if plan.LOCK.exists():
        for phase in plan.PHASES:
            names = evidence.fixed(phase)
            assert all(evidence.allowed(phase, f, names) for f in names)
            assert len([n for n in names if n.endswith(".bin")]) == plan.SIZES[phase] * 10


def test_archive_scoring_distinguishes_failure_after_lift():
    job = {"task": "assembly", "stage": "test", "index": 1, "distinct": True}
    marks = {"piece_1_lifted": 1, "first_piece_assembled": 2, "lost_insert": 3}
    sample = {
        "episode": {
            "outcome": "policy_error",
            "milestones": marks,
            "actions": [[0] * 7] * 3,
            "state_hashes": ["a", "b", "c", "d"],
        },
        "notes": None,
        "hand": [[0] * 4] * 4,
    }
    row = export.record(job, {"arm": "anchor"}, {}, sample)
    assert row["lift"] == row["next"] == row["fault"] == 1
    assert row["H"] == row["success"] == 0 and row["step_lost_insert"] == 3
    assert export.record(job, {"arm": "anchor"}, {}, None)["outcome"] == "interrupted"


def test_unit_order_and_selected_only():
    rows = {k: {"versions": [{"name": k + ".0"}]} for k in ("B", "A", "Z")}
    assert list(dataset.bound({"phase": "fork"}, rows)) == ["A.0", "B.0", "Z.0"]
    seal = {"phase": "test", "data": {"scores": {"Z.0": [], "B.0": []}}}
    assert list(dataset.bound(seal, rows)) == ["B.0", "Z.0"]
    assert len(archive.csv_bytes([{"a": "text", "b": "comma,and\nline"}]).splitlines()) == 3
