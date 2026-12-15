import base64
import hashlib
import json

import pytest

from evaluator import sandbox
from report import refit_cases, refit_view


def trial():
    return {
        "native": "False",
        "fault": "False",
        "entry": "False",
        "lost": "False",
        "lift": "True",
        "scene": "27",
        "steps": "100",
        "actions_sha256": "b" * 64,
        "outcome": "step_limit",
    }


def test_csv_reconstruction_checks_flags_action_hash_and_budget():
    t = trial()
    assert refit_view.load_trial(t)["steps"] == 100
    lost = t | {"lost": "True", "steps": "0", "actions_sha256": "", "outcome": "interrupted"}
    assert refit_view.load_trial(lost)["lost"]
    for k, v in (
        ("native", "True"),
        ("fault", "1"),
        ("steps", "101"),
        ("actions_sha256", "missing"),
        ("outcome", "policy_error"),
    ):
        with pytest.raises(ValueError):
            refit_view.load_trial(t | {k: v})
    with pytest.raises(ValueError):
        refit_view.load_trial(lost | {"steps": "1"})


def test_program_text_stays_inside_hashed_offline_viewer():
    fixture = {"patch": ["</script><script>unexpected()</script>", 'φ & "angle"']}
    html = refit_view.page(fixture)
    assert html.count("<script>") == 1 and html.count("</script>") == 2
    data = html.split('id="data">', 1)[1].split("</script>", 1)[0]
    assert json.loads(data) == fixture
    assert "<" not in data and "&" not in data
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in html
    assert "innerHTML" not in script
    assert "fetch(" not in script


def test_compare_movie_ties_to_assignment_source_and_duration(tmp_path, monkeypatch):
    code = b"def place(obs,mem):\n    return 'x'\n"
    assert refit_view.placement(code) == code.decode().splitlines()
    policy = sandbox.identifier(code)
    name = refit_cases.clip_name(policy, 27)
    video = tmp_path / name
    video.write_bytes(b"data")
    source = name.replace(".mp4", ".py.txt")
    (tmp_path / source).write_bytes(code)
    entry = {
        "file": name,
        "source": source,
        "sha256": hashlib.sha256(b"data").hexdigest(),
        "frames": 101,
        "policy": policy,
        "scene": 27,
        "outcome": "step_limit",
    }
    row = refit_view.load_trial(trial())

    def verify():
        return refit_view._check_file(tmp_path, entry, policy, 27, row)

    monkeypatch.setattr(refit_view.imageio_ffmpeg, "count_frames_and_secs", lambda p: (101, 5.05))
    assert verify() == code
    entry["policy"] = "other"
    with pytest.raises(ValueError, match="Wrong video"):
        verify()
    entry["policy"] = policy
    (tmp_path / source).write_bytes(code + b"\n")
    with pytest.raises(ValueError, match="Different clip"):
        verify()
    (tmp_path / source).write_bytes(code)
    monkeypatch.setattr(refit_view.imageio_ffmpeg, "count_frames_and_secs", lambda p: (101, 10.1))
    with pytest.raises(ValueError, match="Different clip"):
        verify()
