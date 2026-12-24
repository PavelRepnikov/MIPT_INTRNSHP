"""Use tiny independent local repositories. These tests never contact GitHub."""

import random

import pytest

from scripts import github as gh


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # A test machine may have a global Git identity, URL rewrite or signing key.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    root = tmp_path / "source"
    root.mkdir()
    gh.git(root, "init", "--quiet", "-b", "main")
    gh.git(root, "config", "user.name", "Test")
    gh.git(root, "config", "user.email", "test@example.invalid")
    return root


def commit(repo, name, data):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    gh.git(repo, "add", "--", name)
    gh.git(repo, "commit", "-qm", "example")
    return gh.git(repo, "rev-parse", "HEAD").decode().strip()


def remote(repo):
    origin = repo.parent / "local-only.git"
    gh.git(repo, "init", "--quiet", "--bare", "-b", "main", str(origin))
    gh.git(repo, "remote", "add", "origin", str(origin))
    return origin


def test_publish_to_empty_branch_then_resume_real_fast_forwards(repo):
    destination = remote(repo)
    commits = [commit(repo, f"{i}.txt", bytes([i]) * 2500) for i in range(5)]
    tip = commits[-1]
    sizes, largest, _ = gh.inventory(repo, tip)
    assert largest == 2500
    branch = "refs/heads/main"
    assert gh.remote_tip(repo, "origin", branch) is None
    batches = gh.plan(repo, tip, sizes, limit=5000)
    assert [b.tip for b in batches] == commits
    gh.git(repo, "tag", "keep-local")
    gh.send(repo, "origin", branch, batches[:2])
    start = gh.remote_tip(repo, "origin", branch)
    assert start == commits[1]
    rest = gh.plan(repo, tip, sizes, start, 5000)
    assert rest == batches[2:]
    gh.send(repo, "origin", branch, rest)
    assert gh.plan(repo, tip, sizes, gh.remote_tip(repo, "origin", branch)) == []
    assert gh.git(destination, "rev-parse", "HEAD").strip() == tip.encode()
    assert gh.git(destination, "rev-list", "HEAD") == gh.git(repo, "rev-list", tip)
    assert not gh.git(destination, "tag")


def test_moved_directories_do_not_resend_existing_large_records(repo):
    destination = remote(repo)
    branch = "refs/heads/main"
    gh.git(repo, "config", "pack.useSparse", "true")
    commit(repo, "experiment/data/part.xz", random.Random(12).randbytes(130_000))
    before = commit(repo, "experiment/data/README.md", b"links")
    sizes, *_ = gh.inventory(repo, before)
    gh.send(repo, "origin", branch, gh.plan(repo, before, sizes))
    # Only the small guide and its ancestors are new. A sparse tree walk may
    # send the renamed archive again, exceeding the receiver's remaining cap.
    (repo / "pilots").mkdir()
    (repo / "experiment").rename(repo / "pilots/experiment")
    (repo / "pilots/experiment/data/README.md").write_text("new links")
    gh.git(repo, "add", "-A")
    gh.git(repo, "commit", "-qm", "group experiment")
    tip = gh.git(repo, "rev-parse", "HEAD").decode().strip()
    sizes, *_ = gh.inventory(repo, tip)
    gh.git(destination, "config", "receive.maxInputSize", "8192")
    batches = gh.plan(repo, tip, sizes, start=before, limit=8192)
    assert len(batches) == 1
    gh.send(repo, "origin", branch, batches)
    assert gh.remote_tip(repo, "origin", branch) == tip
    assert gh.git(repo, "config", "--get", "pack.useSparse").strip() == b"true"


def test_rehearsal_never_publishes_to_the_configured_remote(repo):
    destination = remote(repo)
    tip = commit(repo, "s/file.txt", b"v1")
    sizes, *_ = gh.inventory(repo, tip)
    gh.rehearse(repo, "refs/heads/main", tip, gh.plan(repo, tip, sizes))
    assert not gh.git(destination, "for-each-ref")
    assert not gh.git(repo, "status", "--porcelain")
    assert not list((repo / ".git").glob("github-test-*"))


@pytest.mark.parametrize("name", [".env", "sub/.env.local", "runs/file", ".venv/bin/x"])
def test_deleted_private_file_with_reused_bytes_is_still_found(repo, name):
    commit(repo, ".env.example", b"fixture")
    commit(repo, name, b"fixture")
    (repo / name).unlink()
    gh.git(repo, "commit", "-aqm", "remove fixture")
    with pytest.raises(ValueError, match="Local-only path"):
        gh.inventory(repo, "HEAD")


def test_partial_checkout_is_rejected_before_it_can_download_more_data(repo):
    tip = commit(repo, "root", b"fixture")
    gh.git(repo, "config", "remote.origin.promisor", "true")
    with pytest.raises(ValueError, match="partial clone"):
        gh.inventory(repo, tip)


def test_deleted_large_blob_and_oversize_commit_are_distinct_errors(repo, monkeypatch):
    commit(repo, "history.dat", b"0" * 1000)
    tip = commit(repo, "history.dat", b"now small")
    sizes, *_ = gh.inventory(repo, tip)
    with pytest.raises(ValueError, match="batch budget"):
        gh.plan(repo, tip, sizes, limit=500)
    monkeypatch.setattr(gh, "BLOB", 999)
    with pytest.raises(ValueError, match="oversized blob"):
        gh.inventory(repo, tip)


def test_refuse_divergence_and_ambiguous_destinations(repo):
    remote(repo)
    tip = commit(repo, "root", b"base")
    sizes, *_ = gh.inventory(repo, tip)
    other = commit(repo, "more", b"remote")
    with pytest.raises(ValueError, match="ancestor"):
        gh.plan(repo, tip, sizes, start=other)
    with pytest.raises(ValueError, match="Unknown Git remote"):
        gh.remote_tip(repo, "--bad", "refs/heads/main")
    gh.git(repo, "config", "remote.origin.mirror", "true")
    with pytest.raises(ValueError, match="mirror"):
        gh.remote_tip(repo, "origin", "refs/heads/main")
    gh.git(repo, "config", "remote.origin.mirror", "false")
    gh.git(repo, "remote", "set-url", "--push", "origin", str(repo.parent / "other.git"))
    with pytest.raises(ValueError, match="same URL"):
        gh.remote_tip(repo, "origin", "refs/heads/main")


def test_full_history_counts_reused_objects_once_and_includes_side_branch(repo):
    commit(repo, "root", b"base")
    gh.git(repo, "checkout", "-qb", "side")
    side = commit(repo, "extra", b"a" * 3000)
    gh.git(repo, "checkout", "-q", "main")
    commit(repo, "other", b"b" * 3000)
    gh.git(repo, "merge", "--quiet", "--no-edit", "side")
    tip = commit(repo, "copy", b"a" * 3000)
    sizes, *_ = gh.inventory(repo, tip)
    assert list(sizes.values()).count(3000) == 2
    batches = gh.plan(repo, tip, sizes, side, 6000)
    assert batches[-1].tip == tip
    for b in batches:
        gh.git(repo, "merge-base", "--is-ancestor", side, b.tip)
