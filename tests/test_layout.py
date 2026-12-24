"""The registered tree should see original guides and current code in an isolated checkout."""

from pathlib import Path

import pytest

import lab
from scripts.layout import public


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    root = tmp_path / "folder with spaces"
    root.mkdir()
    monkeypatch.setattr(lab, "ROOT", root)
    monkeypatch.setattr(lab, "LAB", root / ".git-local" / "lab")
    lab.git(root, "init", "-q", "-b", "main")
    lab.git(root, "config", "user.name", "Test")
    lab.git(root, "config", "user.email", "test@example.invalid")
    original = root / "contrast" / "measure.py"
    original.parent.mkdir()
    original.write_text("x = 1\n")
    (root / "README.md").write_text("Source links")
    (root / ".gitignore").write_text(".git-local/\n.env\nruns/\n")
    lab.git(root, "add", ".")
    lab.git(root, "commit", "-qm", "registration")
    monkeypatch.setattr(lab, "SNAPSHOT", lab.git(root, "rev-parse", "HEAD").decode().strip())
    (root / "pilots").mkdir()
    original.parent.rename(root / "pilots/contrast")
    (root / "README.md").write_text("Current links")
    lab.git(root, "add", "-A")
    lab.git(root, "commit", "-qm", "move")
    return root


def test_new_checkout_keeps_parent_head_index_and_readable_history(project, monkeypatch):
    head = lab.git(project, "rev-parse", "HEAD")
    (project / ".env").write_text("example")
    monkeypatch.setenv("GIT_DIR", str(project / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(project / ".git/index"))
    working = lab.prepare()
    assert lab.git(project, "rev-parse", "HEAD") == head
    assert lab.git(project, "symbolic-ref", "HEAD") == b"refs/heads/main\n"
    assert lab.git(working, "rev-parse", "HEAD").decode().strip() == lab.SNAPSHOT
    assert not lab.git(working, "status", "--porcelain")
    assert not lab.git(project, "status", "--porcelain")
    assert (working / "README.md").read_text() == "Source links"
    assert (project / "README.md").read_text() == "Current links"
    assert (working / "contrast/measure.py").samefile(project / "pilots/contrast/measure.py")
    assert (working / ".env").is_symlink()
    assert (working / "runs").samefile(project / "runs")
    assert lab.prepare() == working


def test_atomic_edits_relink_without_discarding_an_independent_edit(project):
    old = lab.prepare() / "contrast/measure.py"
    new = project / "pilots/contrast/measure.py"
    swap = project / "replacement"
    swap.write_text("x = 2\n")
    swap.replace(new)
    lab.prepare()
    assert new.samefile(old)
    assert old.read_text() == "x = 2\n"
    swap.write_text("x = 3\n")
    swap.replace(new)
    with pytest.raises(ValueError, match="Both versions"):
        lab.prepare()
    assert old.read_text() == "x = 2\n"
    assert new.read_text() == "x = 3\n"


def test_reject_unexpected_cache_and_replaced_local_link(project, tmp_path):
    cache = project / ".git-local"
    cache.symlink_to(tmp_path)
    with pytest.raises(ValueError, match="local"):
        lab.prepare()
    cache.unlink()
    secret = lab.prepare() / ".env"
    secret.unlink()
    secret.write_text("local file")
    with pytest.raises(ValueError, match="Unexpected local path"):
        lab.prepare()
    assert secret.read_text() == "local file"


def test_paths_include_both_libraries_and_leave_conventional_folders_alone():
    assert public(Path("docs/intent/README.md")) == Path("docs/pilots/intent/README.md")
    assert public(Path("evaluator/osc.py")) == Path("src/evaluator/osc.py")
    assert public(Path("docs/test_task_evolve (3).pdf")) == Path("docs/references/assignment.pdf")
    assert public(Path("tests/test_evaluator.py")) == Path("tests/test_evaluator.py")
