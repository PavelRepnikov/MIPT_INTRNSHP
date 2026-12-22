"""Recount the factual claims in the report from the archived, unfiltered tables."""

from collections import Counter
from statistics import median

import pytest

from lessons import check, films, plan
from search import logs


@pytest.fixture(scope="module")
def released():
    folder = plan.HERE / "results"
    summary = logs.read(folder / "summary.json")
    assert check.verify()["paired"] == summary["primary"]
    return summary, films.rows()


def test_denominators_describe_searches_assignments_and_unique_records(released):
    summary, rows = released
    assert len(rows) == 4308
    distinct = {r["record"]: r for r in rows}
    assert len(distinct) == 4052
    assert sum(r["steps"] for r in distinct.values()) == 1_842_774
    test = [r for r in rows if r["stage"] == "test"]
    assert len(test) == 1536
    assert len({(r["task"], r["seed"]) for r in test}) == 256
    assert len({r["record"] for r in test}) == 1280
    for pair in check.table(plan.HERE / "results/pairs.csv"):
        assert (int(pair["repeat"]) == 2) == (pair["same_policy"] == "True")
    victories = [r for r in rows if r["outcome"] == "success"]
    assert Counter(r["stage"] for r in victories) == {"fork": 1, "validation": 2, "test": 2}
    assert {(r["repeat"], r["version"]) for r in victories} == {(1, "assembly-report-05.1")}
    assert sorted((r["index"], r["steps"]) for r in victories if r["stage"] == "test") == [
        (16, 359),
        (45, 346),
    ]
    failed = [r for r in test if r["outcome"] in check.ERRORS]
    assert len(failed) == 51 and median(r["steps"] for r in failed) == 894
    assert {(r["repeat"], r["version"], r["worker_error"]) for r in failed} == {
        (3, "assembly-lesson-05.2", "CandidateExited")
    }
    assert summary["primary"]["mean"]["difference_pp"] == [-0.78125, 0, 0]


def test_both_arms_observed_the_same_number_of_source_tokens(released):
    summary, _ = released
    rows = check.table(plan.HERE / "results/calls.csv")
    assert len(rows) == 60 and all(r["input_tokens"] == r["input_estimate"] for r in rows)
    for i, size in enumerate((3488, 3440, 3526), 1):
        for arm in check.ARMS:
            records = [r for r in rows if r["arm"] == arm and int(r["repeat"]) == i]
            assert len(records) == 6 and {int(r["source_tokens"]) for r in records} == {size}
    usage = summary["usage_by_role"]
    assert usage["lesson"]["input_tokens"] - usage["report"]["input_tokens"] == 1529
    for field in ("input_tokens", "output_tokens"):
        assert sum(int(x[field]) for x in rows) == summary["usage"][field]


def test_registered_switch_counts_include_rejections_and_explicit_declines(released):
    summary, trials = released
    data = check.table(plan.HERE / "results/transfer.csv")
    assert len(data) == 36
    assert Counter(x["status"] for x in data) == {"rejected": 7, "declined": 26, "paired": 3}
    pairs = {(int(x["repeat"]), x["id"]): x for x in data if x["status"] == "paired"}
    assert all(t["probe_entered"] == "True" for t in pairs.values())
    assert [t["forecast_verdict"] for t in pairs.values() if t["forecast_metric"]] == ["flat"]
    for stage, name, changed, count in (
        ("fork", "train", 11, 18),
        ("validation", "validation", 24, 48),
    ):
        selected = [
            t
            for t in trials
            if t["stage"] == stage
            and t["version"].endswith(".1")
            and (t["repeat"], t["version"][:-2]) in pairs
        ]
        other = {(t["repeat"], t["version"], t["seed"]): t for t in trials if t["stage"] == stage}
        assert len(selected) == count
        assert sum(t["v1_difference"] == "changed" for t in selected) == changed
        assert summary["uptake"]["all"][name]["changed"] == changed
        for t in selected:
            base = other[t["repeat"], t["version"][:-1] + "0", t["seed"]]
            assert t["outcome"] != "success" and base["outcome"] != "success"


def markers(trial):
    return {s.split("=")[0]: int(s.split("=")[1]) for s in trial["milestones"].split()}


def test_intermediate_events_can_be_lost_and_are_not_native_scores(released):
    _, trials = released
    test = [x for x in trials if x["stage"] == "test"]
    peg = [x for x in test if x["task"] == "peg"]
    assert Counter(t["arm"] for t in peg if "lifted" in markers(t)) == {
        "report": 329,
        "lesson": 330,
    }
    entries = [t for t in peg if "entered" in markers(t)]
    assert len(entries) == 52 and len({t["record"] for t in entries}) == 26
    assert {t["repeat"] for t in entries} == {2}
    a = [r for r in test if r["task"] == "assembly" and r["arm"] == "report"]
    first = [r for r in a if r["repeat"] == 1 and "first_piece_assembled" in markers(r)]
    next_part = []
    for r in first:
        events = markers(r)
        if (
            "lost_insert" not in events
            and events.get("piece_2_lifted", -1) > events["first_piece_assembled"]
        ):
            next_part.append(r)
    assert len(first) == 70 and len(next_part) == 55
    assert sum(t["outcome"] == "success" for t in next_part) == 2
    third = [r for r in a if r["repeat"] == 3 and "first_piece_assembled" in markers(r)]
    assert len(third) == 116 and all("lost_insert" in markers(t) for t in third)


def test_one_second_after_each_native_completion(released):
    _, trials = released
    rows = check.table(plan.HERE / "replay/settling.csv")
    assert {t["record"] for t in trials if t["outcome"] == "success"} == {r["record"] for r in rows}
    assert all(len(r["checks"]) == 20 for r in rows)
    lost = [r for r in rows if "M" in r["checks"]]
    assert len(lost) == 1 and lost[0]["stage"] == "validation"
    assert lost[0]["checks"] == "S" * 19 + "M"
    assert round(float(lost[0]["cap_error_mm_end"]), 3) == 20.043


def test_first_closing_measurements_across_all_cited_versions(released):
    _, trials = released
    source = {r["record"]: r for r in trials}
    rows = check.table(plan.HERE / "closing.csv")
    assert len(rows) == 3 * 2 * (6 + 16)
    assert len({(r["record_0"], r["v"]) for r in rows}) == len(rows)
    for r in rows:
        a, b = [source[r[k]] for k in ("record_0", "record_v")]
        assert a["version"] == r["name"] + ".0" and b["version"] == r["name"] + "." + r["v"]
        for k in ("stage", "seed", "repeat", "index"):
            assert r[k] == str(a[k]) == str(b[k])
        if r["v"] == "1":
            assert b["v1_difference"] == r["difference"]
            assert b["v1_step"] == r["first_changed_action"]
        if r["step_0"] and r["step_v"]:
            assert int(r["delta_z_mm"]) == int(r["z_v_mm"]) - int(r["z_0_mm"])
            if r["same_through_close"] == "True":
                assert r["step_0"] == r["step_v"]
                assert not r["first_changed_action"] or int(r["step_0"]) < int(
                    r["first_changed_action"]
                )
        else:
            assert not r["same_through_close"] and not r["delta_z_mm"]
    for v in ("1", "2"):
        peg = [r for r in rows if r["name"] == "peg-lesson-04" and r["v"] == v]
        both = [r for r in peg if r["same_through_close"] == "True"]
        assert len(both) == 18 and all(r["delta_z_mm"] == "0" for r in both)
        missing = [r for r in peg if not r["step_0"] and not r["step_v"]]
        assert [int(r["index"]) for r in missing] == [0, 5, 6, 13]
        assert all(r["stage"] == "validation" for r in missing)
    assembly = [
        int(r["delta_z_mm"]) for r in rows if r["name"] == "assembly-report-05" and r["v"] == "1"
    ]
    assert len(assembly) == 22 and (min(assembly), median(assembly), max(assembly)) == (-10, -8, -6)


def test_hypothesis_claims_and_legacy_settings_are_preserved_verbatim():
    files = logs.read(plan.HERE / "results/journal.json")["files"]
    peg = files["search/repeat-02/fork/peg/seal.json"]["data"]["rows"]["peg-lesson-04"]
    code = peg["text"].splitlines()
    assert "V=2 closes 8 mm deeper" in code[2] and "V=1 closes 8 mm deeper" in code[5]
    assert all("V" not in line for line in code[137:158])
    assert "V == 2" in code[166]
    assembly = files["search/repeat-03/fork/assembly/seal.json"]["data"]["rows"]
    prev = assembly["assembly-report-04"]["text"].splitlines()
    cur = assembly["assembly-report-05"]["text"].splitlines()
    assert "changes only the landmark refresh period" in cur[5]
    assert prev[74].strip() == cur[88].strip() == "gz = 0.075 if V != 1 else 0.067"
    assert prev[145].strip() == cur[161].strip() == "gz = 0.105 if V != 1 else 0.098"


def test_all_51_different_reruns_keep_their_full_prefix_and_finish_without_a_win(released):
    _, trials = released
    source = {r["record"]: r for r in trials}
    base = plan.HERE / "replay"
    data = check.table(base / "policy.csv")
    report = logs.read(base / "policy.json")
    assert len(data) == 1415 and sum(bool(x["primary"]) for x in data) == 1280
    assert all(x["same_success"] == "True" for x in data)
    assert report["wins"]["matched"] == 5 and report["paired"]["matched"] == 132
    changes = list(check.first_changes(data))
    assert len(changes) == len({row["index"] for row in changes}) == 51
    assert all(
        r["arms"] == ["lesson"]
        and r["repeat"] == 3
        and r["version"] == "assembly-lesson-05.2"
        and r["outcome"] == "policy_error"
        and r["new_outcome"] == "truncated"
        and r["same_prefix"]
        and r["new_steps"] == 1000
        for r in changes
    )
    for row in data:
        if row["match"] == "False":
            assert source[row["record"]]["worker_error"] == "CandidateExited"
    assert sum(x["new_steps"] - x["steps"] for x in changes) == 6120
    assert report["timing"]["partial"] and not report["timing"]["running"]


def test_public_replay_accounting_from_episode_rows():
    counts = check.replays()
    assert counts["physics"] == {"records": 4052, "states": 1_846_826}
    assert counts["policy"]["all"]["same_success"] == 1415
    assert counts["policy"]["primary"]["matched"] == 1229
    assert counts["differences"] == {
        "records": 51,
        "same_prefix": 51,
        "transitions": {"policy_error -> truncated": 51},
    }
