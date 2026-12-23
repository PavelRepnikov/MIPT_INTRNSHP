import pytest

from retention import retry


def test_a_second_angle_does_not_yet_mean_two_descents():
    path = [(0, 20, 0), (20, 21, 0), (21, 21, 1), (21, 21, 1), (21, 25, 0), (25, 20, 0)]
    trace = {
        "status": "matched",
        "seconds": 1.0,
        "events": [[i, 254, a, b, int(a == 25), 4, high, 0] for i, (a, b, high) in enumerate(path)],
    }
    measured = retry.compress(trace)
    assert len(measured["runs"]) == 5
    hand = [[0, 0, z, 0] for z in [80, 90, 260, 145, 105, 212, 232]]
    item = retry.report(measured, hand)
    assert item["checked"] == 3 and item["above"] == 2 and item["min_mm"] == 105
    assert item["descents"] == item["triggers"] == item["retries"] == 1
    assert item["release"] == 0 and item["final"] == 20
    trace["events"][4][-2] = 1
    with pytest.raises(ValueError, match="threshold"):
        retry.report(retry.compress(trace), hand)


def test_divergence_never_counts_as_no_retry():
    r = retry.report({"status": "diverged", "runs": []}, [[0] * 4])
    assert r["descents"] is None
    with pytest.raises(ValueError, match="per action"):
        retry.report({"status": "matched", "runs": []}, [[0] * 4] * 2)
