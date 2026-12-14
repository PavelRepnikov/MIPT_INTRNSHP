"""Audit public declarations independently of the original working directories."""

import csv
import json

import pytest

from experiments import branches, records
from report import autonomous, discovery, evidence, provenance
from search import logs


def test_reconstruct_live_requests_on_fresh_extraction(tmp_path):
    study = tmp_path / "study"
    evidence.unpack(autonomous.DATA / "assembly-probe.tar.xz", study)
    manifest = logs.read(study / "manifest.json")
    before = records.evidence_hash(study)
    assert provenance.proposals(study, manifest) == {
        "requests": 3,
        "programs": 2,
        "founder_requests": 2,
    }
    assert before == records.evidence_hash(study)
    with pytest.raises(ValueError, match="clean checkout"):
        provenance.proposals(study, {**manifest, "git": {"dirty": True}})
    with pytest.raises(ValueError, match="invalid Git"):
        provenance.verify_version({**manifest, "git": {"commit": "HEAD"}})
    ck = next((study / "searches").rglob("checkpoint.json"))
    archive = logs.read(ck)
    archive["history"][0]["diagnostic"] = "different reason for rejection"
    logs.write(ck, archive)
    with pytest.raises(ValueError, match="proposal rejection"):
        provenance.proposals(study, manifest)
    archive["history"][0]["origin"] = "shared"
    logs.write(ck, archive)
    with pytest.raises(ValueError, match="different request or source"):
        provenance.proposals(study, manifest)


def test_paired_design_keeps_the_fifth_pilot_and_uses_whole_search_forecast():
    spec = autonomous.EXPERIMENTS / "designs/paired-mechanism.json"
    design = branches.read(spec)
    sample = design["collection"]
    pilot = json.loads((autonomous.EXPERIMENTS / "configs/peg-symmetry.json").read_text())
    changed = {k for k in pilot if pilot[k] != sample[k]}
    assert changed == {"id", "motivation", "hypothesis", "seeds", "budget"}
    assert sample["seeds"] == list(range(1100, 1124))
    assert design["scenes"] == [12, 13, 14, 15, 60, 61, 62, 63]
    assert design["children"] == 2 and design["min_unique_per_group"] == 1
    assert branches.plan(design)["combined"] == {
        "episodes": 3168,
        "live_calls": 336,
        "completion_tokens": 1376256,
    }
    with (autonomous.DATA / "searches.csv").open() as stream:
        pilot_rows = [
            {**r, "first_flag": int(r["first_flag"]) if r["first_flag"] else None}
            for r in csv.DictReader(stream)
            if r["study"] == pilot["id"]
        ]
    assert len(pilot_rows) == 12
    before = discovery.project(pilot_rows, 21)
    planned = discovery.project(pilot_rows, len(sample["seeds"]))
    assert before["two_each"] < 0.9 < planned["two_each"]
    assert planned["expected_flagged"] == 4 and planned["expected_unflagged"] == 12
    excluding_one = [
        discovery.project([r for r in pilot_rows if r != omit], 24)["two_each"]
        for omit in pilot_rows
    ]
    assert min(excluding_one) == pytest.approx(0.6548128)


def test_comparison_includes_empty_cells_and_all_rows(tmp_path):
    path = tmp_path / "check.csv"
    path.write_text("a,b\n1,\n2,0\n")
    rows = [{"a": 1, "b": None}, {"a": 2, "b": 0}]
    autonomous._csv(path, rows)
    with pytest.raises(ValueError, match="journals"):
        autonomous._csv(path, rows[:1])
    with pytest.raises(ValueError, match="journals"):
        autonomous._csv(path, [{"a": 1, "b": 0}, rows[1]])


def test_founder_balance_requires_a_rotation_in_each_search():
    rows = [
        {"job": str(i), "slot": j + 1, "prompt": (i + j) % 3} for i in range(3) for j in range(3)
    ]
    assert provenance._rotation(rows) == {0, 1, 2}
    with pytest.raises(ValueError, match="number of founders"):
        provenance._rotation(rows[:-1])
    with pytest.raises(ValueError, match="missing a founder"):
        provenance._rotation([{**rows[0], "prompt": 1}, *rows[1:]])
    rows[0]["prompt"], rows[1]["prompt"] = rows[1]["prompt"], rows[0]["prompt"]
    with pytest.raises(ValueError, match="Unequal rotation"):
        provenance._rotation(rows)


def test_initial_prompts_have_equal_counts_and_unequal_follow_up(tmp_path):
    root = tmp_path / "pilot"
    evidence.unpack(autonomous.DATA / "peg-symmetry.tar.xz", root)
    groups = provenance._lineages(root)
    assert set(groups) == {"center", "white_end", "independent"}
    assert all(g["founders"] == 12 and g["all_search_wins"] == 0 for g in groups.values())
    assert sum(g["entered"] for g in groups.values()) == 11
    assert sum(g["executed"] for g in groups.values()) == 280
    assert {k: g["later_requests"] for k, g in groups.items()} == {
        "center": 24,
        "white_end": 29,
        "independent": 31,
    }


@pytest.mark.parametrize("missing", ["peg-paired", "peg-mechanism", "object-discovery"])
def test_discovery_audit_requires_the_published_studies(tmp_path, monkeypatch, missing):
    for name in ("assembly-probe", *autonomous.PILOTS, autonomous.COHORT, autonomous.BRANCHES):
        if name != missing:
            (tmp_path / f"{name}.tar.xz").touch()
    monkeypatch.setattr(autonomous, "DATA", tmp_path)
    with pytest.raises(ValueError, match=f"Missing discovery journals .*{missing}"):
        autonomous.verify()


def test_branch_publication_requires_prior_prediction_and_original_journal(tmp_path, monkeypatch):
    revision = "a" * 40
    publication = "b" * 40
    monkeypatch.setattr(provenance, "PROJECT", tmp_path)
    design = tmp_path / "design.json"
    receipt = tmp_path / "prediction.json"
    journal = tmp_path / "archive.tar.xz"
    receipt.write_text(json.dumps({"collection_revision": revision}))
    design.write_text("first design")
    journal.write_bytes(b"first archive")
    versions = {
        f"{revision}:design.json": design.read_bytes(),
        f"{publication}^:prediction.json": receipt.read_bytes(),
        f"{publication}:archive.tar.xz": journal.read_bytes(),
    }

    def git(cmd, *args):
        if cmd == "log":
            return publication.encode()
        if cmd == "merge-base":
            assert args == ("--is-ancestor", revision, publication + "^")
            return b""
        assert cmd == "show"
        return versions[args[0]]

    monkeypatch.setattr(provenance, "_git", git)
    assert provenance.check_order(design, receipt, journal) == publication
    journal.write_bytes(b"second archive")
    with pytest.raises(ValueError, match="first publication"):
        provenance.check_order(design, receipt, journal)
    receipt.write_text(json.dumps({"collection_revision": revision, "changed": True}))
    with pytest.raises(ValueError, match="Predictions differ"):
        provenance.check_order(design, receipt, journal)
    design.write_text("second design")
    with pytest.raises(ValueError, match="design differs"):
        provenance.check_order(design, receipt, journal)
