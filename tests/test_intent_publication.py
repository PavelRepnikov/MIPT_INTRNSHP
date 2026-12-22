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


def test_goal_distances_count_one_best_qualifying_step_per_trial(holdout):
    stats = check.conditions()
    rows = {e["record"]: e for e in table("conditions/episodes")}
    assert set(rows) == {h["record"] for h in holdout}
    for arm, aligned, shortfall in (("record", 160, 89.0), ("audit", 76, 93.8)):
        peg = stats[f"peg/{arm}/all"]
        assert peg["deep"] == 0 and peg["lateral"] == aligned
        assert peg["only"] == {"depth": aligned, "y": 0, "z": 0}
        assert round(peg["median_mm"]["depth"], 1) == shortfall
        assembly = stats[f"assembly/{arm}/all"]
        assert assembly["insert_xy_cap"] == 0
    assert stats["assembly/record/after"]["n"] == 0
    after = stats["assembly/audit/after"]
    assert (after["insert"], after["insert_z_cap"], after["insert_free_cap"]) == (51, 49, 39)
    assert after["insert_z_free"] == after["only"]["cap_xy"] == 33
    assert round(after["median_mm"]["cap_xy"] + 20, 1) == 118.0
    closest = min(
        (
            float(r["after_cap_xy_mm"]),
            int(r["repeat"]),
            int(r["index"]),
            int(r["after_only_cap_xy"]),
        )
        for r in rows.values()
        if r["after_cap_xy_mm"]
    )
    assert round(closest[0], 1) == 76.7 and closest[1:] == (2, 114, 320)
    # A sole miss before a cap lift cannot supply a value for the later interval.
    group = next(g for g in films.schedule() if g["kind"] == "cap")
    movie = rows[group["clips"][1]["record"]]
    assert (movie["all_only_cap_xy"], movie["checkpoint"], movie["after_only_cap_xy"]) == (
        "95",
        "186",
        "",
    )
    peg = next(g for g in films.schedule() if g["kind"] == "opening")
    example = rows[peg["clips"][0]["record"]]
    assert int(example["after_only_depth"]) == 40
    assert round(float(example["after_depth_mm"]), 1) == 54.7


def test_public_movie_steps_and_heights_match_the_actions_in_the_reader():
    data = logs.read(films.OUT / "index.json")
    movies = {m["record"]: m for m in data["movies"]}
    assert len(movies) == len(data["movies"]) == 34
    assert sum(m["steps"] for m in movies.values()) == 17800
    assert len(data["groups"]) == 17 and data["groups"] == films.schedule()
    assert all(len(m["actions"]) == m["steps"] == len(m["hand"]) - 1 for m in movies.values())

    def clips(index):
        return [movies[t["record"]] for t in data["groups"][index]["clips"]]

    def closes(item):
        actions = item["actions"]
        return [
            (i, item["hand"][i][2])
            for i, a in enumerate(actions)
            if a[6] < 0 and (i == 0 or actions[i - 1][6] >= 0)
        ]

    no_close, other = clips(7)
    assert not closes(no_close) and closes(other)[0][0] == 10
    assert (other["milestones"]["grasped"], other["milestones"]["lifted"]) == (11, 20)
    assert [closes(m)[0][0] for m in clips(0)] == [14, 8]
    assert [closes(m)[0][0] for m in clips(1)] == [20, 26]
    for i, change, first, retry in ((15, 45, (32, 69), (46, 71)), (16, 49, (36, 68), (50, 70))):
        original, revised = clips(i)
        assert closes(original)[0] == first
        assert closes(revised)[:2] == [first, retry]
        assert original["actions"][:change] == revised["actions"][:change]
        assert original["actions"][change] != revised["actions"][change]
        assert retry[1] - first[1] == 2


def test_lift_chart_contains_every_admitted_variant_and_no_test_assignment():
    from intent import figures

    rows = table("results/trials")
    programs = table("results/programs")
    cells = figures.lift_grid(rows, programs)
    assert len(cells) == 2 * 143
    assert sum(total for total, _ in cells.values()) == 858 + 2288
    for phase, observed in (("train", 203 + 170), ("selection", 591 + 480)):
        assert sum(count for (*_, panel), (_, count) in cells.items() if panel == phase) == observed
    second_peg = {
        variant: hits
        for (repeat, variant, phase), (_, hits) in cells.items()
        if repeat == "2" and variant.startswith("peg-") and phase == "selection"
    }
    assert {v: n for v, n in second_peg.items() if n} == {
        f"peg-prefix-01.{i}": 16 for i in range(3)
    }
    assert all(
        r["best_training"] == r["best_validation_posthoc"] and r["best_training"] in ("", "0")
        for r in table("results/learning")
    )
    for entry in rows:
        if entry["stage"] == "test":
            entry["milestones"] = ""
    assert figures.lift_grid(rows, programs) == cells
