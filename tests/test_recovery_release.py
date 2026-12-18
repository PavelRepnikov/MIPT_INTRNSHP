import zipfile

import pytest

from recovery import release, review
from recovery.subsets.release import REVIEW


def test_compact_review_is_deterministic_and_does_not_copy_secrets(tmp_path, monkeypatch):
    folder = tmp_path / "recovery"
    folder.mkdir()
    for name in (
        "REVIEW.txt",
        "check.py",
        "index.html",
        "repair.pdf",
        "registration.json",
        "panels.json",
        "pairs.json",
        "deployment.json",
        "assessment.json",
        ".env",
    ):
        (folder / name).write_text(name)
    for name in ("videos", "results", "plots", "evidence", "locations"):
        (folder / name).mkdir()
        (folder / name / "example.txt").write_text("example")
    (folder / "results" / "summary.json").write_text("{}")
    (folder / "results" / ".env").write_text("secret")
    monkeypatch.setattr(release, "HERE", folder)
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    assert release.review(a) == release.review(b)
    with zipfile.ZipFile(a) as z:
        assert "recovery/results/summary.json" in z.namelist()
        assert "recovery/results/example.txt" not in z.namelist()
        assert "recovery/results/.env" not in z.namelist()
        assert "recovery/.env" not in z.namelist()
        assert "recovery/evidence/example.txt" not in z.namelist()
    for name in REVIEW:
        dest = folder / "subsets" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(name)
    (folder / "subsets" / ".env").write_text("private")
    (folder / "geometry").mkdir()
    (folder / "replication").mkdir()
    (folder / "replication" / "summary.json").write_text("{}")
    (folder / "distance_check.py").write_text("pass")
    for name in (
        "summary.json",
        "episodes.csv",
        "pairs.csv",
        "manifest.json",
        "timing.json",
        "trajectories.json.xz",
    ):
        (folder / "geometry" / name).write_text(name)
    c = tmp_path / "both.zip"
    release.review(c, subsets=True)
    with zipfile.ZipFile(c) as z:
        assert {k for k in z.namelist() if k.startswith("recovery/subsets/")} == {
            "recovery/subsets/" + name for name in REVIEW
        }
    from recovery.transfer.release import REVIEW as TRANSFER

    for name in TRANSFER:
        dest = folder / "transfer" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(name)
    (folder / "transfer" / ".env").write_text("private")
    final = tmp_path / "combined.zip"
    release.review(final, transfer=True)
    with zipfile.ZipFile(final) as z:
        assert {k for k in z.namelist() if k.startswith("recovery/transfer/")} == {
            "recovery/transfer/" + name for name in TRANSFER
        }
        assert "recovery/subsets/registration.json" in z.namelist()
    from recovery.confirmation import release as case
    from search import logs

    for name in release.READING:
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(name)
    confirm = folder / "confirmation"
    for name in case.REVIEW:
        dest = confirm / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(name)
    (confirm / "videos" / "discovery-0006.mp4").write_bytes(b"clip")
    (confirm / "videos" / ".env").write_text("private")
    record = {"panel": "discovery", "index": 6, "grid": {"file": "discovery-0006.mp4"}}
    logs.write(confirm / "videos" / "index.json", {"clips": [record]})
    complete = tmp_path / "case.zip"
    release.review(complete, confirmation=True)
    with zipfile.ZipFile(complete) as z:
        assert "recovery/confirmation/videos/discovery-0006.mp4" in z.namelist()
        assert "recovery/transfer/assessment.json" in z.namelist()
        assert not any(".env" in name for name in z.namelist())
        assert len(z.namelist()) == len(set(z.namelist()))
        export = tmp_path / "extracted"
        z.extractall(export)
        assert review.check_files(export / "recovery") == len(z.namelist()) - 1
        (export / "recovery/confirmation/approach/episodes.csv").write_bytes(b"edited")
        with pytest.raises(ValueError, match="episodes.csv"):
            review.check_files(export / "recovery")
    assert release.review(tmp_path / "second.zip", confirmation=True) == review.sha(complete)
    record["grid"]["file"] = "../.env"
    logs.write(confirm / "videos" / "index.json", {"clips": [record]})
    with pytest.raises(ValueError, match="case clip"):
        release.review(tmp_path / "invalid.zip", confirmation=True)
    with pytest.raises(FileExistsError):
        release.review(a)


def test_compact_check_compares_the_four_plans_to_the_frozen_inputs(tmp_path):
    import shutil

    for name in review.PLANS:
        document = review.HERE / name
        copied = tmp_path / name
        copied.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(document, copied)
        shutil.copyfile(document.parent / "registration.json", copied.parent / "registration.json")
    assert review.check_files(tmp_path) is None
    review.check_plans(tmp_path)
    (tmp_path / "confirmation/PLAN.md").write_text("Change the pass condition.")
    with pytest.raises(ValueError, match="confirmation/PLAN.md"):
        review.check_plans(tmp_path)
