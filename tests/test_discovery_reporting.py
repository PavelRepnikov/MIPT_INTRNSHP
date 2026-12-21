"""Independent recount, archive boundaries, matched outcomes and public release checks."""

from copy import deepcopy

import pytest

from discovery import check, evidence, evolution, movies, probes, program, prompts, results
from discovery import design as d
from evaluator import simulator as sim
from search import logs
from tests.test_discovery_loop import fixture, report
from tests.test_discovery_program import Sensors


def synthesis():
    rows = {}
    val = {}
    for s in d.schedule():
        if s.key != "kits":
            continue
        row = fixture(s)
        other = {name: {"versions": []} for group in s.peers().values() for name in group}
        req = prompts.request(s, {**rows, **other})
        row.update(leader=req["leader"], shown=req["shown"])
        rows[s.name] = row
        for v in row["versions"]:
            val[v["name"]] = report(v["v"], n=16)
    chosen = evolution.elect("kits", rows, val)
    test = {"outcomes": {a: report(1, n=128) for a in d.CHOICES}, "selected": chosen}
    test["test_scores"] = {a: evolution.score(t) for a, t in test["outcomes"].items()}
    return rows, {"selected": chosen, "outcomes": val}, test


def test_recount_stands_alone_and_rejects_modified_code_and_choices():
    rows, val, test = synthesis()
    assert check.recount("kits", rows, val, test) == test["test_scores"]
    assert check.source("a\n", 2) == program.bind("a\n", 2)
    assert check.clean("```python\na\n```\n") == "a\n"
    for altered in ("identity", "parent", "eligibility", "counts"):
        r, v, t = deepcopy((rows, val, test))
        if altered == "identity":
            r["kits-local-10"]["text"] += "# hand edit"
        if altered == "parent":
            r["kits-local-10"]["leader"] = "kits-transfer-09.0"
        if altered == "eligibility":
            v["selected"]["transfer"] = "kits-local-10.2"
        if altered == "counts":
            t["outcomes"]["local"][0]["result"] = "invalid_action"
        with pytest.raises(ValueError):
            check.recount("kits", r, v, t)


def test_paired_statistics_preserve_gains_and_losses(monkeypatch):
    monkeypatch.setitem(d.BOOTSTRAP, "draws", 500)
    tests = {
        k: {
            "selected": dict.fromkeys(d.CHOICES, "placeholder"),
            "outcomes": {arm: report(2, n=128) for arm in d.CHOICES},
        }
        for k in d.TASKS
    }
    tests["peg"]["outcomes"]["transfer"] = report(6, n=128)
    tests["kits"]["outcomes"]["transfer"] = report(0, n=128)
    scores, effects = results.summarize(tests)
    assert (scores, effects) == results.summarize(tests)
    assert len(scores) == 24 and len(effects) == 5 * len(results.MEASURES)
    main = effects[4]
    assert (main["a"], main["b"], main["n"], main["gains"], main["losses"]) == (
        "transfer",
        "local",
        512,
        4,
        2,
    )
    assert main["difference_pp"] == 100 * 2 / 512
    assert main["low"] <= 0 < main["high"]
    assert effects[2]["low"] == effects[2]["high"] == 0
    assert 2.8 < results.wilson(0, 128)[1] < 3.0
    assert results.wilson(128, 128)[1] == 100
    with pytest.raises(ValueError):
        results.wilson(0, 0)
    tests["hang"]["selected"]["initial"] = None
    with pytest.raises(ValueError, match="empty-pool"):
        results.summarize(tests)
    tests["hang"]["outcomes"]["initial"] = [{"result": "interrupted"} for _ in range(128)]
    updated, effects = results.summarize(tests)
    missing = [r for r in updated if r["unavailable"]]
    assert len(missing) == 1 and missing[0]["unavailable"] == 128
    assert missing[0]["low"] is None and missing[0]["high"] is None
    assert effects[4] == main


def test_raw_table_safety_and_private_events():
    assert results.tabular([{"text": "=x", "n": -5}]) == b"text,n\n'=x,-5\n"
    sample = [
        {
            "stage": "test",
            "task": "peg",
            "assignment": "local",
            "milestones": "near=20 grasped=46 lifted=51",
        }
    ]
    result = list(results.failures(sample))
    counts = {r["ever"]: r["count"] for r in result if (r["task"], r["arm"]) == ("peg", "local")}
    assert counts == {"near": 1, "grasped": 1, "lifted": 1, "entered": 0}


def test_trial_diagnostics_keep_missing_values_distinct_from_zero():
    assert set(results.diagnostics(None).values()) == {None}
    packet = {
        "episode": {"elapsed_s": 1.1, "policy_s": 0, "error_type": "CandidateException"},
        "notes": {"seconds": 0.000123456},
        "fault": {"exception": "TypeError", "line": 29, "message": "must not appear"},
    }
    assert results.diagnostics(packet) == {
        "episode_seconds": 1.1,
        "policy_seconds": 0.0,
        "probe_seconds": 0.000123,
        "worker_error": "CandidateException",
        "exception": "TypeError",
        "source_line": 29,
    }
    packet.update(notes=None, fault={})
    packet["episode"]["error_type"] = "CandidateExited"
    values = results.diagnostics(packet)
    assert values["worker_error"] == "CandidateExited"
    assert values["exception"] is values["probe_seconds"] is values["source_line"] is None


def test_archive_uses_exact_grammars_and_never_uses_unrelated_files(tmp_path):
    assert evidence.allowed("prefix", "requests/kits-prefix-01/request.json")
    assert evidence.allowed("fork", "requests/assembly-local-10/response.json")
    assert evidence.allowed("test", "test/peg/episodes/10/" + ("a" * 64) + ".json")
    assert evidence.allowed("validation", "frames/assembly/starts/123.bin")
    for p in (
        ".env",
        "/root/files",
        "../folder",
        "test/api",
        "test/peg/program.py",
        "test/peg/episodes/10/../program.py",
        "requests/kits-prefix-01/request.json",
        "frames/kits/starts/10.bin/other",
    ):
        assert not evidence.allowed("test", p)
    assert not evidence.allowed("fork", "requests/kit-local-06/response.json")
    with pytest.raises(FileExistsError):
        evidence.restore(tmp_path)
    with pytest.raises(ValueError):
        evidence.restore(tmp_path / "out", through="extra")


def test_offline_integrity_detects_modified_json(tmp_path):
    data = {"id": "example", "readings": [2, 1.0]}
    path = tmp_path / "test.json"
    logs.write(path, data)
    assert check.read(path) == data
    path.write_text(path.read_text().replace("example", "tampered"))
    with pytest.raises(ValueError):
        check.read(path)


def test_film_examples_are_chosen_by_the_paired_rule():
    cases = {"local": report(2, n=5), "transfer": report(2, n=5)}
    assert movies.selected_cases(cases) == [(0, "both"), (2, "neither")]
    cases["transfer"].reverse()
    assert movies.selected_cases(cases) == [(0, "loss"), (3, "gain")]
    cases["transfer"] = report(5, n=5)
    assert movies.selected_cases(cases) == [(2, "gain")]


def test_camera_wrapper_measures_a_read_inside_the_worker_only():
    source = program.bind(
        """def act(obs):
    robot.point_cloud(obs.cameras["base_camera"])
    return [0]*7
""",
        0,
    )
    picture, _ = Sensors().reset(1, {"reconfigure": True})
    with probes.worker(sim.PEG, source + movies.OBSERVE) as observer:
        observer.observe(picture)
        observer.observe(picture)
        assert movies.measurements(observer.finish([[0] * 7])) == {
            "status": "matched",
            "calls": [[0, "point_cloud", True]],
        }
        assert not movies.measurements(observer.finish([[1] * 7]))["calls"]
