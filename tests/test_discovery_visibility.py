"""Do not confuse an overwritten occurrence with a completely lost tag."""

from copy import deepcopy

import pytest

from discovery import visibility
from search import logs


def test_overwritten_occurrences_and_unique_pairs():
    stream = [
        [7, 0, 3, [[1, 8], [2, 8], [3, 10]]],
        [7, 0, 5, [[1, 8], [2, 7], [2, 7], [3, 8]]],
        [7, 0, 0, []],
    ]
    assert visibility.losses(stream) == {
        "written": 7,
        "replaced": 5,
        "clipped_steps": 1,
        "tags": 3,
        "missing": [7],
    }


def test_recount_original_stream_required_and_camera_calls_must_match(tmp_path):
    text = "def act(obs):\n    trace(1,2)\n    trace(2,1)\n    return [0]*7\n"
    packet = {
        "result": {
            "episode": {"actions": [[0] * 7]},
            "notes": {"status": "matched", "events": [[0, 2, 1, 0, 0, 0, 0, 0]]},
        }
    }
    path = tmp_path / "episode.json"
    logs.write(path, packet)
    binding = {"trial": logs.digest(packet)}
    camera = {"status": "matched", "calls": [], "index": 0}
    sample = (path, text, {"name": "example.0", "v": 0}, binding, camera)
    row = {
        **binding,
        "status": "matched",
        "stream": [[4, 0, 2, [[2, 1, 2, 0, 0, 0, 0, 0], [3, 2, 1, 0, 0, 0, 0, 0]]]],
        "seconds": 0,
    }
    good = visibility.analyze(sample, row)
    assert good["usable"] and good["camera_compared"]
    assert good["report"]["writes"][0][:4] == [2, 1, 1, 0]
    edited = deepcopy(row)
    edited["stream"][0][1] = 1
    with pytest.raises(ValueError, match="camera"):
        visibility.analyze(sample, edited)
    edited = deepcopy(row)
    edited["stream"][0][-1][-1][2] = 5
    with pytest.raises(ValueError, match="final trace"):
        visibility.analyze(sample, edited)
    packet["result"]["notes"] = {"status": "unavailable", "events": []}
    logs.write(path, packet)
    row["trial"] = binding["trial"] = logs.digest(packet)
    unseen = visibility.analyze(sample, row)
    assert not unseen["usable"] and "counts" not in unseen
    totals = visibility.summary([good, unseen])
    assert totals["matched"] == 2 and totals["usable"] == 1
    assert totals["unverified"] == totals["lost_tag"] == totals["multiple"] == 1
    assert totals["tag_pairs"] == 2 and totals["missing_pairs"] == 1
    with pytest.raises(ValueError, match="sample size"):
        visibility.audit({"peg": [sample]}, [row, row])
