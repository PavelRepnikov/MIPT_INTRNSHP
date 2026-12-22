"""Recount the third pilot's reported findings from all published assignments."""

from collections import Counter
from itertools import pairwise

import pytest

from intent import check, films, plan, runtime
from search import logs
from study import register


def table(path):
    return check.table(plan.HERE / (path + ".csv"))


def events(trial):
    return {k: int(v) for k, v in (s.split("=") for s in trial["milestones"].split())}


@pytest.fixture(scope="module")
def trials():
    return films.rows()


@pytest.fixture(scope="module")
def holdout(trials):
    return [t for t in trials if t["stage"] == "test"]


def test_training_only_decisions_precede_selection_and_geometry_follows_test():
    runtime.order()
    stamps = plan.history("test")
    points = [
        stamps["fork"],
        register.publication(plan.RECEIPTS / "signals.json"),
        register.publication(plan.HERE / "archives/training.json"),
        register.publication(plan.HERE / "archives/results/summary.json"),
        stamps["validation"],
        stamps["test"],
        register.publication(plan.HERE / "CONDITIONS_RU.md"),
        register.publication(plan.HERE / "conditions.py"),
    ]
    for earlier, later in pairwise(points):
        assert (
            earlier != later
            and register.git("merge-base", earlier, later).decode().strip() == earlier
        )


def test_token_budget_and_interrupted_timer_cover_all_replies():
    calls = table("results/calls")
    assert [int(r["slot"]) for r in calls] == list(range(1, 61))
    assert Counter(int(r["record_tokens"]) for r in calls) == {0: 12, 256: 11, 320: 2, 544: 35}
    assert all(r["input_tokens"] == r["input_estimate"] for r in calls)
    assert sum(int(r["input_tokens"]) for r in calls) == 655432
    assert sum(int(r["output_tokens"]) for r in calls) == 159834
    assert all(
        r["reply"] == "True" and r["abridged"] == r["without_replay"] == "False" for r in calls
    )
    assert calls[34]["name"] == "assembly-audit-04" and calls[34]["repeat"] == "2"
    summary = logs.read(plan.HERE / "results/summary.json")
    assert [k for k, v in summary["panels"].items() if v["partial"]] == ["2/assembly/fork"]
    assert 5.90 <= sum(v["active_seconds"] for v in summary["panels"].values()) / 3600 < 5.91
    mentions = table("diagnostics/mentions")
    names = [m for m in mentions if m["source_ids"]]
    assert len(mentions) == 48 and len(names) == 38
    assert {m["source_ids"] for m in names} == {"kits-local-10"}
    assert sum(m["outcome"] == "admitted" for m in names) == 31


def test_denominators_include_all_admitted_versions_and_truncated_attempts(trials, holdout):
    programs = table("results/programs")
    assert Counter(p["outcome"] for p in programs) == {"admitted": 49, "duplicate": 3, "invalid": 8}
    assert sum(int(p["versions"]) for p in programs) == 143
    assert Counter(t["stage"] for t in trials) == {
        "prefix": 120,
        "fork": 738,
        "validation": 2288,
        "test": 1536,
    }
    assert len({t["record"] for t in trials}) == len(trials) == 4682
    assert sum(t["steps"] for t in trials) == 2381564
    assert Counter(t["outcome"] for t in trials) == {"truncated": 4306, "policy_error": 376}
    failed = [t for t in trials if t["outcome"] == "policy_error"]
    assert {t["worker_error"] for t in failed} == {"CandidateExited"}
    assert Counter(t["stage"] for t in failed) == {
        "prefix": 18,
        "fork": 70,
        "validation": 214,
        "test": 74,
    }
    assert {(t["repeat"], t["version"]) for t in failed if t["stage"] == "test"} == {
        (3, "assembly-audit-05.2")
    }
    assert len({(t["task"], t["seed"]) for t in holdout}) == 256
    assert sum(t["steps"] for t in holdout) == 832189
    decisions = logs.read(plan.RECEIPTS / "choices.json")["choices"]
    assert sum(d["remaining"]["training_faults"] > 1 for d in decisions) == 11
    assert len(decisions) == len({d["policy"] for d in decisions}) == 12
    assert all(int(r["n"]) == int(r["neither"]) == 128 for r in table("results/pairs"))


def test_confirmation_and_object_progress_are_different():
    original = check.verify()
    assert original["paired"]["mean"]["difference_pp"] == [0, 0, 0]
    assert original["forecasts"]["train"] == {
        "met": 6,
        "short": 11,
        "opposite": 11,
        "flat": 7,
        "unknown": 11,
        "no_comparison": 12,
        "missing_or_malformed": 2,
    }
    support = original["support_among_met"]["train"]
    assert (support["assigned"], support["eligible"], support["reached"]) == (36, 32, 21)
    assert support["every_start"] == 1
    forecasts = [r for r in table("results/forecasts") if r["panel"] == "train"]
    assert sum(r["metric"] == "close_step" for r in forecasts) == 46
    pairs = [r for r in table("diagnostics/effects") if r["panel"] == "validation"]
    confirmed = [r for r in pairs if r["training_verdict"] == "met"]
    assert len(pairs) == 47 and len(confirmed) == 6
    assert all(r["verdict"] == "met" and int(r["n"]) == 16 for r in confirmed)
    shifts = {r["id"]: int(r["lifted_gains"]) - int(r["lifted_losses"]) for r in confirmed}
    assert {p: n for p, n in shifts.items() if n} == {"peg-record-04": 6, "peg-audit-05": -4}


def test_milestones_can_be_lost_and_can_overlap_with_execution_errors(holdout):
    for arm, expected in (
        ("record", (217, 65, 82, 29, 26, 45)),
        ("audit", (110, 31, 243, 112, 67, 156)),
    ):
        panel = [t for t in holdout if t["arm"] == arm]
        counts = Counter(k for t in panel for k in events(t))
        keys = (
            "lifted",
            "entered",
            "piece_1_lifted",
            "first_piece_assembled",
            "lost_insert",
            "piece_2_lifted",
        )
        assert tuple(counts[k] for k in keys) == expected
        after = []
        for t in panel:
            m = events(t)
            if "first_piece_assembled" not in m or "piece_2_lifted" not in m:
                continue
            if (
                m["first_piece_assembled"]
                < m["piece_2_lifted"]
                < m.get("lost_insert", t["steps"] + 1)
            ):
                after.append(t)
        assert Counter(t["repeat"] for t in after) == ({} if arm == "record" else {2: 20, 3: 31})
        assert sum(bool(t["worker_error"]) for t in after) == (0 if arm == "record" else 16)


def test_tie_breaks_count_a_shared_founder_once_per_arm(trials):
    selection = {
        (r["repeat"], r["version"], r["index"]): r for r in trials if r["stage"] == "validation"
    }
    choices = table("diagnostics/choices")
    for rule, lifts, changed, distinct_lifts in (
        ("native", 74, 0, 74),
        ("rise", 90, 4, 90),
        ("hold", 128, 4, 112),
    ):
        decisions = [r for r in choices if r["rule"] == rule]
        assert sum(r["candidate"] != r["ordinary"] for r in decisions) == changed
        cases = [
            selection[int(r["repeat"]), r["candidate"], index]
            for r in decisions
            for index in range(16)
        ]
        duplicates = [ident for ident, n in Counter(t["record"] for t in cases).items() if n > 1]
        assert len(cases) == 192 and len(duplicates) == (16 if rule == "hold" else 0)
        if duplicates:
            assert {(t["repeat"], t["version"]) for t in cases if t["record"] in duplicates} == {
                (2, "peg-prefix-01.0")
            }
        hits = [t["record"] for t in cases if {"lifted", "piece_1_lifted"}.intersection(events(t))]
        assert (len(hits), len(set(hits))) == (lifts, distinct_lifts)


def test_retry_movies_include_all_changed_action_sequences(trials):
    group = {
        (r["stage"], r["index"], r["version"][-1]): r
        for r in trials
        if r["repeat"] == 2
        and r["version"].startswith("assembly-audit-06.")
        and r["stage"] in ("fork", "validation")
    }
    cases = {(stage, i) for stage, i, v in group if v == "1"}
    assert len(cases) == 22
    changed = {
        (stage, i)
        for stage, i in cases
        if group[stage, i, "2"]["motion_sha256"] != group[stage, i, "1"]["motion_sha256"]
    }
    assert changed == {("fork", 2), ("validation", 6)}
    pairs = [r["clips"] for r in films.schedule() if r["kind"] == "retry"]
    assert len(pairs) == 2
    assert {(a["record"], b["record"]) for a, b in pairs} == {
        (group[stage, i, "2"]["record"], group[stage, i, "1"]["record"]) for stage, i in changed
    }
