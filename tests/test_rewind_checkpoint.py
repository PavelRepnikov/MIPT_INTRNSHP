"""Interruptions and data changes must not silently affect a later comparison."""

import pytest

from rewind import checkpoint
from search import logs


def test_resume_runs_only_unfinished_measurements(tmp_path):
    jobs = [("screen", i) for i in range(4)]
    executed = []
    binding = {"setting": "unchanged"}

    def partial_work(missing):
        for job in missing[:2]:
            executed.append(job)
            yield {"done": job[1]}
        raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        checkpoint.measure(tmp_path, binding, jobs, partial_work, "demo")
    assert len(list(tmp_path.glob("trial*.json"))) == 2

    def complete(missing):
        for job in missing:
            executed.append(job)
            yield {"done": job[1]}

    for changed, sequence in (({}, jobs), (binding, jobs[::-1])):
        with pytest.raises(ValueError, match="checkpoint schedule"):
            checkpoint.measure(tmp_path, changed, sequence, complete, "demo")

    result = checkpoint.measure(tmp_path, binding, jobs, complete, "demo")
    assert result[0] == [{"done": i} for i in range(4)]
    assert result[1] > 0 and not result[2]
    assert checkpoint.measure(tmp_path, binding, jobs, complete, "demo") == result
    assert executed == jobs
    (tmp_path / "trial00000.json").write_bytes((tmp_path / "trial00001.json").read_bytes())
    with pytest.raises(ValueError, match="checkpoint identity"):
        checkpoint.measure(tmp_path, binding, jobs, complete, "demo")


def test_unclean_timer_is_reported_as_lower_bound(tmp_path):
    logs.write(tmp_path / "timing.json", {"active_s": 1.5, "running": True, "partial": False})
    packets, seconds, partial = checkpoint.measure(tmp_path, {}, [5, 6], iter, "resumed")
    assert packets == [5, 6] and seconds >= 1.5 and partial


def test_no_measurements_beyond_the_requested_schedule(tmp_path):
    with pytest.raises(ValueError):
        checkpoint.measure(tmp_path, {}, [1], lambda missing: [1, 2], "extra")
    with pytest.raises(ValueError):
        checkpoint.measure(tmp_path / "missing", {}, [1, 2], lambda missing: [1], "short")
    with pytest.raises(ValueError):
        checkpoint.measure(tmp_path / "none", {}, [1], lambda missing: [None], "none")
