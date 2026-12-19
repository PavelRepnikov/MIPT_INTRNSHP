"""Independent outcome checks and constrained archive handling for the joint study."""

import copy

import pytest

from joint import check, design, evidence
from search import logs


@pytest.mark.parametrize(
    "stage,name",
    [
        ("propose", "propose/calls/g2026121910-0.json"),
        ("propose", "propose/calls/g2026121919-2.json"),
        ("refine", "refine/calls/refine-3.json"),
        ("search", "search/starts/1234567.bin"),
        ("assessment", f"assessment/raw/123456789/{'b' * 64}.json"),
    ],
)
def test_paths_only_admit_planned_records(stage, name):
    assert evidence.allowed(stage, name)
    assert not evidence.allowed("unplanned", name)
    assert not evidence.allowed(stage, name + "/../.env")
    assert not evidence.allowed(stage, "/" + name)
    assert not evidence.allowed(stage, name.replace("/", "//"))
    assert not evidence.allowed(stage, name.removeprefix(stage + "/"))


def test_recover_complete_transcript_exclusively(tmp_path):
    receipt = logs.read(design.RECEIPTS["propose"])
    summary = evidence.check("propose", out=tmp_path)
    assert summary["files"] == 31
    assert {p.stem for p in (tmp_path / "propose/calls").glob("*.json")} == set(receipt["calls"])
    assert check.records("propose", receipt) == {}
    with pytest.raises(FileExistsError):
        evidence.check("propose", out=tmp_path)
    with pytest.raises(FileExistsError):
        evidence.restore(tmp_path)


def test_archive_rejects_mismatched_hash(tmp_path):
    path = tmp_path / "propose.json"
    idx = logs.read(evidence.ARCHIVE / path.name)
    part = idx["parts"][0]
    part["sha256"] = "0" * 64
    logs.write(path, idx)
    blob = (evidence.ARCHIVE / part["name"]).read_bytes()
    (tmp_path / part["name"]).write_bytes(blob)
    with pytest.raises(ValueError):
        evidence.check("propose", tmp_path)


def test_independent_native_recount_includes_boundary():
    episode = {
        "task": "PegInsertionSide-v1",
        "limit": 100,
        "seed": 123,
        "actions": [[0] * 7] * 100,
        "state_hashes": ["state"] * 101,
        "outcome": "success",
        "truncated": True,
    }
    record = {
        "episode": episode,
        "radius": 0.018,
        "tip": [[-1, 0, 0]] * 99 + [[-0.015, -0.018, 0.018]],
    }
    assert check.outcome(record, 123) == ("W", 100)
    record["tip"][-1][1] = -0.0180001
    with pytest.raises(ValueError):
        check.outcome(record, 123)
    episode["outcome"] = "truncated"
    assert check.outcome(record, 123) == ("-", 100)
    episode["outcome"] = "policy_timeout"
    assert check.outcome(record, 123) == ("E", 100)


def test_independent_ranking_and_held_out_choice():
    def item(slot, name, wins):
        return {
            "slot": slot,
            "policy": name,
            "recipe": {"key": slot},
            "wins": wins,
            "errors": 0,
            "win_steps": 89 * wins,
        }

    rows = [item(0, "a", 7), item(1, "a", 7), item(2, "c", 5), item(3, "d", 4)]
    finalists = [item(0, "a", 5), item(2, "c", 11)]
    check.decision(rows, finalists, finalists[1])
    with pytest.raises(ValueError):
        check.decision(rows, finalists, finalists[0])
    tampered = copy.deepcopy(finalists)
    tampered[1]["slot"] = 3
    with pytest.raises(ValueError):
        check.decision(rows, tampered, tampered[1])


def test_pair_losses_not_erased_by_total():
    pairs = [({"outcomes": "W--E"}, {"outcomes": "E-WE"})]
    stats = {"n": 4, "gains": 1, "losses": 1, "delta": 0, "by_group": [0]}
    check.paired(pairs, stats)
    with pytest.raises(ValueError):
        check.paired(pairs, {**stats, "losses": 0, "gains": 0})
