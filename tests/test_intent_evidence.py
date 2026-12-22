
import pytest

from discovery import collect
from intent import evidence, plan, study
from search import logs
from tests.test_intent_study import synthetic


@pytest.mark.parametrize("phase", plan.PHASES)
def test_archive_is_closed_to_unrelated_and_future_files(phase):
    fixed = evidence.fixed(phase)
    for name in (
        ".env",
        "runtime.log",
        "search/../secrets",
        "/tmp/log",
        "search/repeat-01/requests/peg-audit-02/request.json",
        "search/repeat-04/frames/peg/starts/12.bin",
    ):
        assert not evidence.allowed(phase, name, fixed)
    for name in fixed:
        assert evidence.allowed(phase, name, fixed)
    stage = "prefix" if phase == "fork" else phase
    for part in ("prefix", "validation", "test"):
        path = f"search/repeat-01/{part}/assembly/episodes/42/{'a' * 64}.json"
        assert evidence.allowed(phase, path, fixed) == (part == stage)


def experiment(tmp_path, monkeypatch):
    root, called = synthetic(tmp_path, monkeypatch)

    def reset(folder, seed):
        path = folder / "starts" / f"{seed}.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(b"synthetic first frame")
        assert path.read_bytes() == b"synthetic first frame"

    monkeypatch.setattr(collect, "reset", reset)
    lock = tmp_path / "registration.json"
    logs.write(lock, plan.verify())
    monkeypatch.setattr(plan, "LOCK", lock)
    try:
        study.execute(root, workers=1, through="fork", limit=60)
    except RuntimeError as err:
        assert "without resending" in str(err)
    for stage in plan.PHASES:
        study.execute(root, workers=1, through=stage, limit=60 if stage == "fork" else None)
        study.seal(root, stage)
    assert len(called) == 60
    return root


def test_restored_logs_only_and_rejected_corruption(tmp_path, monkeypatch):
    root = experiment(tmp_path, monkeypatch)
    packages = tmp_path / "packages"
    for stage in plan.PHASES:
        evidence.pack(stage, root, packages)
        assert evidence.verify(stage, packages, against=root)
    dest = tmp_path / "clean"
    assert not dest.exists()
    evidence.restore(dest, directory=packages)
    with pytest.raises(FileExistsError):
        evidence.restore(dest, directory=packages)
    assert study.execute(dest, history=False) == logs.read(root / "result.json")
    assert {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()} == set().union(
        *(evidence.inventory(root, s) for s in plan.PHASES)
    )
    shard = packages / "fork-001.tar.xz"
    shard.write_bytes(shard.read_bytes()[:-1])
    with pytest.raises(ValueError, match="archive part"):
        evidence.restore(tmp_path / "broken", directory=packages)
    assert not (tmp_path / "broken").exists()
