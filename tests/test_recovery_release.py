import zipfile

import pytest

from recovery import release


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
    with pytest.raises(FileExistsError):
        release.review(a)
