import pytest

from report import release
from search import logs


def test_compressed_release_rejects_counterfeit_missing_extra_or_corrupt_parts(tmp_path):
    part = tmp_path / "test-001.tar.xz"
    part.write_bytes(b"fixture")
    seal = {"head": "abc"}
    index = {
        "stage": "test",
        "study": "example",
        "manifest": "frozen",
        "schema": 1,
        "parts": [
            {
                "name": part.name,
                "compressed": part.stat().st_size,
                "sha256": release.digest(part),
                "files": 4,
            }
        ],
        "seal": seal,
    }
    logs.write(tmp_path / "test.json", index)

    def verify():
        release.compressed(tmp_path, "example", {"test": seal})

    verify()
    with pytest.raises(ValueError, match="Wrong stage"):
        release.compressed(tmp_path, "example", {"test": {"head": "new"}})
    extra = tmp_path / "test-002.tar.xz"
    extra.write_bytes(part.read_bytes())
    with pytest.raises(ValueError, match="Incomplete"):
        verify()
    extra.unlink()
    part.write_bytes(b"change!")
    with pytest.raises(ValueError, match="Archive differs"):
        verify()
    part.unlink()
    with pytest.raises(ValueError, match="regular file"):
        verify()
    part.symlink_to(tmp_path / "test.json")
    with pytest.raises(ValueError, match="regular file"):
        verify()


def test_directory_compare_is_recursive_and_exact(tmp_path):
    old, new = (tmp_path / name for name in ("old", "new"))
    for d in (old, new):
        (d / "folder").mkdir(parents=True)
        (d / "folder/row").write_bytes(b"same\n")
    release.same_directory(old, new)
    row = new / "folder/row"
    row.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Regenerated"):
        release.same_directory(old, new)
    row.unlink()
    with pytest.raises(ValueError, match="Regenerated"):
        release.same_directory(old, new)
    row.write_bytes(b"same\n")
    (new / "row").touch()
    with pytest.raises(ValueError, match="Regenerated"):
        release.same_directory(old, new)


def test_restore_never_overwrites_a_present_journal(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(release, "run", lambda *args: commands.append(args))
    main, other = tmp_path / "main", tmp_path / "other"
    monkeypatch.setattr(release, "ARCHIVES", {release.RESULTS: main, tmp_path / "study": other})
    release.restore()
    assert [cmd[1] for cmd in commands] == ["restore", "restore"]
    assert commands[-1][-1] == "--development"
    assert not main.exists()
    main.mkdir()
    other.mkdir()
    release.restore()
    assert [cmd[1] for cmd in commands[2:]] == ["verify", "verify"]
    assert commands[-2][-2:] == ("--against", main)
    assert commands[-1][-4:] == ("--stage", "development", "--against", other)


def test_child_checks_drop_model_key(monkeypatch):
    def assert_clean(cmd, *, check, env, cwd):
        assert check and cmd[1:] == ["-m", "example", "verify"]
        assert "DEEPSEEK_API_KEY" not in env
        assert cwd == release.design.PROJECT

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test")
    monkeypatch.setattr(release.subprocess, "run", assert_clean)
    release.run("example", "verify")


def test_cost_distinguishes_decisions_and_unused_assignments_from_lost_episodes():
    entry = {
        "seal": {"count": 9, "pending": None},
        "counts": {"episodes": 3, "lost_attempts": 1, "actions": 8, "state_hashes": 11},
        "timing": {"running": False, "active_s": 1.5, "partial": False},
    }
    assert release.cost("search", entry, 6, 2) == {
        "stage": "search",
        "assigned": 6,
        "unused": 2,
        "lost": 1,
        "recorded": 3,
        "commands": 8,
        "active_s": 1.5,
        "partial": False,
        "requests": 2,
    }
    entry["episodes"] = 4
    with pytest.raises(ValueError, match="Inconsistent"):
        release.cost("race", entry, 4, 0, development=True)
    entry["seal"]["count"] = 4
    assert release.cost("race", entry, 4, 0, development=True)["unused"] == 0
    for target, key, wrong in (
        (entry, "episodes", 3),
        (entry["seal"], "pending", "in flight"),
        (entry["counts"], "state_hashes", 12),
        (entry["timing"], "running", True),
    ):
        original = target[key]
        target[key] = wrong
        with pytest.raises(ValueError, match="Inconsistent"):
            release.cost("race", entry, 4, 0, development=True)
        target[key] = original


def test_public_table_counts_supplementary_work_once():
    stages = ("search", *release.DEVELOPMENT)
    rows = [
        {"stage": s, "assigned": 20, "recorded": 19, "lost": 1, "commands": 351, "active_s": 600}
        for s in stages
    ]
    table = release.development_table(rows)
    assert table.count("/results/summary.json)") == 7
    assert "| **Total** | 140 | 133 | 7 | 2,457 | 1.17 |" in table.splitlines()
    with pytest.raises(ValueError):
        release.development_table(rows[2:])
    with pytest.raises(ValueError):
        release.development_table(rows + [rows[-1]])


def test_publication_checks_reject_links_to_external_directories_and_indices(tmp_path):
    ref = tmp_path / "original"
    copy = tmp_path / "copy"
    for folder in (ref, copy):
        folder.mkdir()
        (folder / "test.json").write_text("{}")
    (copy / "other").symlink_to(ref, target_is_directory=True)
    with pytest.raises(ValueError, match="regular file"):
        release.same_directory(ref, copy)
    with pytest.raises(ValueError, match="evidence directory"):
        release.compressed(copy / "other", "example", {"test": {}})
    (copy / "third.json").symlink_to(ref / "test.json")
    with pytest.raises(ValueError, match="regular file"):
        release.compressed(copy, "example", {"third": {}})


def test_offline_navigation_resolves_real_files_and_anchors_across_views(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "PAGES", ("first", "second"))
    one, two = (tmp_path / f / "index.html" for f in release.PAGES)
    for page in (one, two):
        page.parent.mkdir()
    one.write_text('<a id="top" href="../second/index.html?run=7#case">Examine</a>')
    two.write_text('<a id="case" href="../first/index.html#top">Return</a>')
    release.check_pages(tmp_path)
    for item, reason in [
        ("other.csv", "target"),
        ("#absent", "anchor"),
        ("https://example.org", "local reference"),
        ("../second/index.html#other", "anchor"),
    ]:
        one.write_text(f'<a id="top" href="{item}">Examine</a>')
        with pytest.raises(ValueError, match=reason):
            release.check_pages(tmp_path)
    one.write_text('<i id="top"></i><b id="top"></b>')
    with pytest.raises(ValueError, match="Duplicate"):
        release.check_pages(tmp_path)
