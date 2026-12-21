"""Reconcile released decisions, assigned trials and the published discovery reader."""

import json
from collections import Counter
from pathlib import Path

import pytest

from discovery import check, estimates, paper, reference, release, remeasure, telemetry, view
from discovery import design as d
from evaluator import sandbox
from search import logs


@pytest.fixture(scope="module")
def published():
    return paper.inputs()


def test_independent_recount_agrees_with_tables_and_paired_differences(published):
    stand_alone = check.verify()
    rows = published["trials"]
    panel = [r for r in rows if r["stage"] == "test"]
    assert len(panel) == 3072
    successes = {}
    seen = {}
    for t in panel:
        group = (t["task"], t["assignment"])
        chosen = seen.setdefault(group, t["version"])
        assert t["version"] == chosen
        successes.setdefault(group, {})[t["seed"]] = int(t["outcome"] == "success")
    assert len(successes) == 24
    for (task, arm), values in successes.items():
        assert len(values) == stand_alone[task][arm]["n"] == 128
        assert sum(values.values()) == stand_alone[task][arm]["success"]
    for row in published["effects"]:
        changes = Counter()
        for task in d.TASKS if row["task"] == "mean" else [row["task"]]:
            a, b = (successes[task, row[k]] for k in ("a", "b"))
            assert a.keys() == b.keys()
            changes.update(a[s] - b[s] for s in a)
        assert changes.total() == row["n"]
        assert (changes[1], changes[-1]) == (row["gains"], row["losses"])
        assert round(100 * (changes[1] - changes[-1]) / changes.total(), 6) == row["difference_pp"]


def test_costs_count_physical_runs_once_and_separate_the_reference(published):
    totals = paper.numbers(published)
    assert totals["Requests"] == 60
    assert totals["Requests"] == totals["Replies"] + totals["Missing"]
    for row in published["cost"]:
        assignments = [
            t
            for t in published["trials"]
            if t["task"] == row["task"] and t["stage"] == row["stage"]
        ]
        unique = {t["record"]: t for t in assignments if t["record"]}
        missing = [t for t in assignments if not t["version"]]
        assert len(missing) == row["unavailable"]
        assert all((t["unavailable"] == "True") == (not t["version"]) for t in assignments)
        assert all(not t["record"] and t["outcome"] == "interrupted" for t in missing)
        assert len(assignments) == row["assigned"] + row["unavailable"]
        assert len(unique) == row["distinct"]
        assert sum(int(t["steps"]) for t in unique.values()) == row["commands"]
        assert sum(t["outcome"] == "interrupted" for t in unique.values()) == row["interrupted"]
        assert sum(bool(t["probe"]) for t in unique.values()) == row["probes"]
        assert all(t["policy"] != reference.PIN for t in assignments)
    assert sum(r["unavailable"] for r in published["cost"]) == 256
    absent = [r for r in published["scores"] if r["unavailable"]]
    assert {(r["task"], r["arm"]) for r in absent} == {("assembly", "initial"), ("hang", "initial")}
    assert all(r["low"] is None and r["high"] is None and not r["success"] for r in absent)
    matched = published["reference"]
    assert matched["policy"] == reference.PIN == sandbox.identifier(reference.source())
    assert len(matched["status"]) == matched["n"] == 128
    assert matched["status"].count("S") == matched["wins"]
    assert matched["seeds"] == logs.read(d.LOCK)["plan"]["layouts"]["peg"]["test"]
    for row in published["scores"]:
        if row["task"] == "peg":
            pair = matched["pairings"][row["arm"]]
            assert pair["both"] + pair["agent_only"] == row["success"]
            assert pair["both"] + pair["reference_only"] == matched["wins"]


def test_reader_binds_original_prompts_and_tags_to_the_archived_programs(published):
    reader = view.collect()
    assert view.render(reader) == view.OUTPUT.read_bytes()
    assert reader["delivery_stats"]["peer_details"] == 12
    assert reader["winning_stats"]["peer_details_appearances"] == 6
    for row in published["feedback"]:
        targets = reader["destinations"][row["version"]][row["index"]]
        assert set(targets) == set(row["own"].split()) | set(row["peer"].split())
        assert {k for k, sent in targets.items() if sent} == set(row["own_details"].split()) | set(
            row["peer_details"].split()
        )
    record = logs.read(d.HERE / "results" / "journal.json")
    assert len(record["calls"]) == 60
    for name, pair in record["calls"].items():
        body = pair["request"]["body"]
        assert body["model"] == "deepseek-flash" and body["max_tokens"] == 6144
        assert "Execution evidence from one matched" not in str(body)
        assert ("Independent reports from other tasks" in str(body)) == ("-transfer-" in name)
    rows = published["peg_history"]
    p = rows["peg-prefix-05"]
    assert (65, 1) in telemetry.sites(p["text"]) and (66, 2) in telemetry.sites(p["text"])
    tags = {r["tag"]: r for r in published["signals"] if r["id"] == p["name"]}
    assert tags[1]["matched"] == tags[2]["matched"] == 18
    assert tags[1]["kept_steps"] == 0 and tags[2]["kept_steps"] == 735
    assert tags[2]["sampled_steps"] == 30
    observed = next(
        t
        for t in published["trials"]
        if t["version"] == "peg-prefix-05.0" and t["stage"] == "prefix" and t["index"] == "0"
    )
    assert "grasped=35" in observed["milestones"] and "lifted=47" in observed["milestones"]
    assert "1" not in json.loads(observed["trace_counts"])
    assert "2" in json.loads(observed["trace_counts"])


def test_exploratory_writes_and_earlier_camera_audit_have_the_same_trials(published):
    repeated = published["audit"]
    stats = repeated["summary"]
    assert stats["sample"] == len(published["camera"]) == 144
    assert stats["empty"] + stats["unverified"] + stats["usable"] == stats["sample"]
    assert stats["actions"] == sum(c["steps"] for c in published["camera"]) == 64257
    assert (repeated["total"], repeated["superseded"]) == (85014, 55124)
    assert (repeated["complete"], repeated["complete_lost"]) == (79, 78)
    assert stats["usable"] == stats["multiple"] == 116
    assert stats["lost_tag"] == 115 and stats["unverified"] == 28
    assert stats["clipped"] == 37 and stats["camera_compared"] == 115
    assert (stats["missing_pairs"], stats["tag_pairs"]) == (245, 716)
    assert (stats["replaced"], stats["writes"]) == (43036, 72926)
    assert 0 < stats["missing_pairs"] <= stats["tag_pairs"] <= stats["writes"]
    observed = {case["id"]: case for group in repeated["cases"].values() for case in group}
    for row in published["camera"]:
        case = observed[row["id"]]
        assert case["record"] == row["record"]
        assert case["usable"] == ("counts" in case and "report" in case)
        if case["usable"]:
            assert case["original"] and case["status"] == "matched" and case["steps"]
            if not case["report"]["omitted_groups"]:
                groups = case["report"]["writes"]
                assert sum(r[2] for r in groups) == case["counts"]["written"]
                assert sum(r[2] - r[3] for r in groups) == case["counts"]["replaced"]
    peg = observed["peg-prefix-05.0"]
    assert peg["index"] == 0 and peg["camera_compared"]
    assert 1 in peg["counts"]["missing"] and 2 not in peg["counts"]["missing"]
    sites = {(line, tag): (n, kept) for line, tag, n, kept, *_ in peg["report"]["writes"]}
    assert sites[65, 1] == (100, 0)
    assert sites[66, 2] == (100, 49)
    assert peg["report"]["vision"]["track_peg"][:2] == [6, 0]


def test_distinguish_executed_recovery_and_an_incorrect_model_diagnosis(published):
    retries = {(r["index"], r["arm"]): r for r in published["retries"]}
    assert len(retries) == 4
    for index, reopened, gap in ((53, 29, 70), (109, 27, 61)):
        current = retries[index, "local"]
        base = retries[index, "local_v0"]
        assert current["seed"] == base["seed"]
        assert current["version"] == "kits-local-10.1" and base["version"] == "kits-local-10.0"
        assert current["return_lines"].index(147) == reopened
        assert current["hand"][reopened][-1] == gap
        first, second = current["close_at"]
        assert first < reopened < second < current["milestones"]["lifted"]
        assert current["outcome"] == "truncated"
    examples = [
        row
        for row in published["trials"]
        if row["stage"] == "fork" and row["version"].startswith("assembly-transfer-08.")
    ]
    assert len(examples) == 18
    for row in examples:
        assert row["outcome"] != "success"
        for key in ("piece_1_lifted", "first_piece_assembled", "piece_2_lifted"):
            assert key + "=" in row["milestones"]


def test_report_distinguishes_crossing_the_time_limit_from_kinematic_failure(published):
    sampled = [r for r in published["timings"] if r.get("ticks")]
    assert len(sampled) == 6
    for row in sampled:
        seconds = row["ticks"][-1] / row["ticks_per_s"]
        if row["id"].endswith(".1"):
            assert seconds < 1.4 and row["matched"] == 1000 and row["status"] == "finished"
        else:
            assert 9.95 <= seconds <= 10
            assert row["status"] == "exit" and row["returncode"] == 137
            assert 2 <= row["steps"] - row["matched"] <= 21


def test_missing_targets_then_approach_is_distinct_from_placement(published):
    observed = logs.read(estimates.OUT)
    starts = check.read_table(estimates.TABLE)
    assert len(starts) == 600 == len({r["physical"] for r in starts})
    for task, expected in zip(d.TASKS, (113, 109, 127, 127), strict=True):
        test = [r for r in starts if r["task"] == task and r["phase"] == "test"]
        counts = observed["groups"][task + "/test"]
        assert counts["complete"] == sum(r["complete"] == "True" for r in test) == expected
        assert counts["incomplete"]["n"] == 128 - expected
    missing = {
        r["seed"]
        for r in starts
        if (r["task"], r["phase"], r["target"]) == ("kits", "test", "False")
    }
    assert len(missing) == 19
    chosen = {
        r["record"]
        for r in published["trials"]
        if r["task"] == "kits"
        and r["seed"] in missing
        and r["stage"] == "test"
        and r["assignment"] in d.ARMS
    }
    repeat = logs.read(remeasure.OUT / "kits.json")
    assert len(chosen) == 38 and set(repeat["signals"]) == chosen
    rows = check.read_table(remeasure.OUT / "cases.csv")
    assert sum(int(r["commands"]) for r in rows) == 7439
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert (a["arm"], b["arm"]) == d.ARMS
        for field in ("seed", "status", "first_target", "transition"):
            assert a[field] == b[field]
        if a["index"] == "96":
            assert a["status"] == "unavailable"
        elif not a["first_target"]:
            for record, line in ((a, 89), (b, 77)):
                assert repeat["signals"][record["record"]]["lines"] == [line] * 200
        else:
            assert 2 <= int(a["first_target"]) <= 7 and a["transition"] == "True"
    (success,) = [c for c in repeat["clips"] if c["outcome"] == "success"]
    assert success["index"] == 117 and success["commands"] == 128
    assert success["estimates"][:3] == [[0, True, False], [1, True, False], [2, True, True]]
    assert success["return_lines"][:3] == [77, 77, 104]
    assert success["milestones"]["lifted"] == 24
    for arm, lifts, wins in [("local", 11, 0), ("transfer", 13, 1)]:
        counts = repeat["summary"][arm]
        assert counts["verified"] == counts["initial_missing"] == 18
        assert counts["new_target"] == counts["approach"] == 13
        assert counts["then_lifted"] == lifts and counts["then_succeeded"] == wins


def test_paper_keeps_exploratory_camera_and_structural_controls_explicit(published):
    a = published["additional"]
    assert (a["StructPairs"], a["StructReplies"], a["LeaderLines"]) == (120, 40, "48")
    assert a["ResetFrames"] == 600 and a["CompleteFields"] == [113, 109, 127, 127]
    assert (a["MissingSlots"], a["VerifiedPairs"], a["FoundPairs"]) == (19, 18, 13)
    assert (a["Rechecked"], a["RecheckedSteps"], a["AdditionalClips"]) == (38, "7,439", 4)
    assert a["FirstTargetRange"] == "2--7"


def test_replay_panels_separate_physics_from_original_program_execution(published):
    physical, report, rows = check.check_replays()
    counts = check.by_task(physical, rows)
    public = view.replay_checks(physical["test"])
    assert public["tasks"] == counts
    assert public["recorded"] == {
        "records": 5472,
        "actions": 2604157,
        "states": 2609629,
        "fault_prefixes": 886,
    }
    assert report["wins"]["commands"] == 34666
    assert report["wins"]["matched"] == 62
    assert report["primary"]["records"] == 1024
    assert report["all"]["records"] == len(rows) == 1062
    assert sum(c["standalone"]["records"] for c in counts.values()) == len(rows)
    assert sum(c["recorded"]["success"] for c in counts.values()) == 62 + 124
    assert all(
        c["recorded"]["states"] == c["recorded"]["records"] + c["recorded"]["actions"]
        for c in counts.values()
    )
    assert report["all"]["commands"] == 605777
    assert published["replay_totals"]["RepeatedExact"] == f"{report['all']['matched']:,}"
    assert published["replay_totals"]["RepeatedFlag"] == f"{report['all']['same_success']:,}"
    assert public["changes"] == [r for r in rows if r["match"] == "False"]
    exits = [r for r in public["changes"] if r["task"] == "kits" and r["index"] == "96"]
    assert {r["primary"]: (int(r["steps"]), int(r["repeat_steps"])) for r in exits} == {
        "local": (155, 139),
        "transfer": (156, 138),
    }
    for r in exits:
        assert r["outcome"] == r["repeat_outcome"] == "policy_error"
        for states, field in ((False, "first_action_difference"), (True, "first_state_difference")):
            assert int(r[field]) == int(r["repeat_steps"]) + int(states)
            for bad in ("", "-1", str(int(r[field]) + 1)):
                with pytest.raises(ValueError):
                    check.check_difference({**r, field: bad}, states=states)


def test_portable_package_excludes_secrets_and_includes_every_clip(published):
    review = set(release.members())
    assert {Path("START_HERE.md"), Path("test_task_evolve (3).pdf")} <= review
    assert {
        Path("discovery") / n
        for n in (
            "index.html",
            "README.md",
            "check.py",
            "discovery.pdf",
            "results/journal.json",
            "visibility.json",
            "worker_time.json",
            "estimates.json",
            "results/estimates.csv",
            "movies/remeasure/cases.csv",
            "movies/remeasure/kits.json",
            "TRANSFER_CHECK.md",
            "LIBRARY.md",
            "transfer_check.json",
            "results/structure.csv",
            "physics.json",
            "closed_loop.json",
            "results/closed_loop.csv",
        )
    } <= review
    assert all(not any(c in {".env", "runs", "evidence", ".git"} for c in p.parts) for p in review)
    for c in logs.read(remeasure.OUT / "kits.json")["clips"]:
        assert remeasure.OUT.relative_to(d.PROJECT) / c["file"] in review
    for folder, samples in [
        ("movies", "clips"),
        ("movies/revisions", "revisions"),
        ("movies/retries", "retries"),
    ]:
        for row in published[samples]:
            assert Path("discovery") / folder / row["file"] in review
