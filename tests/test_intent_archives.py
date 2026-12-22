"""Reproduce the supplemental comparison without touching any pilot's live directories."""

import csv
from collections import Counter

import pytest

from intent import archive_choices, archive_review
from lessons import publish
from search import logs


@pytest.fixture(scope="module")
def observed():
    results = archive_review.outputs()
    publish.verify(results, archive_review.OUT)

    def rows(name):
        return list(csv.DictReader(results[name + ".csv"].decode().splitlines()))

    return rows("accuracy"), rows("choices"), rows("readings")


def test_every_legacy_option_and_decision_is_accounted_for(observed):
    accuracy, choices, samples = observed
    assert len(accuracy) == 36 and len(choices) == 20 * 3
    assert len({r["record"] for r in samples}) == 5940
    assert Counter(r["study"] for r in choices) == {"discovery": 24, "lessons": 36}
    assert {r["panel"] for r in accuracy} == {"train", "validation"}
    assert all(r["n"] == "16" for r in choices)
    changed = [r for r in choices if r["changed"] == "True"]
    assert [
        (r["rule"], r["ordinary"], r["candidate"], int(r["lifted_delta"])) for r in changed
    ] == [
        ("hold", "peg-local-10.0", "peg-local-07.0", 12),
        ("hold", "peg-report-05.1", "peg-prefix-01.0", -3),
    ]
    assert all(int(r["success_gains"]) == int(r["success_losses"]) == 0 for r in choices)
    expected = {"native": (173, 5, 13), "rise": (173, 5, 13), "hold": (182, 5, 8)}
    for key, counts in expected.items():
        subset = [r for r in choices if r["rule"] == key]
        assert (
            tuple(sum(int(r[k]) for r in subset) for k in ("lifts", "wins", "proposal_faults"))
            == counts
        )


def test_recount_mistakes_by_target_and_track_lifts_of_a_different_part(observed):
    accuracy, _, samples = observed
    marker = {r["record"]: r for r in samples}
    observed = Counter()
    empty = Counter()
    cap = 0
    for study in archive_review.CSV:
        for t in archive_review.panels(study):
            if t["stage"] != "validation":
                continue
            if not int(t["steps"]):
                assert marker[t["record"]]["status"] == "empty"
                empty[study, t["task"], t["worker_error"]] += 1
                continue
            names = {pair.split("=")[0] for pair in t["milestones"].split()}
            target = {"assembly": "piece_1_lifted", "hang": "frame_lifted"}.get(t["task"], "lifted")
            expected = target in names
            actual = bool(marker[t["record"]]["hold"])
            observed[t["task"], actual, expected] += 1
            if t["task"] == "assembly" and actual and not expected and "piece_2_lifted" in names:
                cap += 1
    assert cap == 59
    assert empty == {("lessons", "peg", "CandidateException"): 48}
    for task, expected in {
        "peg": (1261, 0, 0, 467),
        "kits": (405, 0, 6, 309),
        "assembly": (701, 82, 0, 513),
        "hang": (0, 0, 0, 528),
    }.items():
        rows = [
            r
            for r in accuracy
            if r["task"] == task and r["marker"] == "hold" and r["panel"] == "validation"
        ]
        assert tuple(sum(int(r[k]) for r in rows) for k in ("tp", "fp", "fn", "tn")) == expected
        assert tuple(observed[task, x, y] for x in (True, False) for y in (True, False)) == expected


def test_reject_incomplete_earlier_pool_and_out_of_sequence_measurement(observed):
    saved = logs.read(archive_choices.SAMPLE)
    evidence = saved["readings"]
    groups = archive_review.progress.group(archive_review.panels("discovery"))
    entry = saved["choices"][0]
    with pytest.raises(ValueError, match="complete training-only choice"):
        archive_review.verify_options(
            "discovery", {**entry, "options": entry["options"][:-1]}, groups, evidence
        )
    row = next(t for t in archive_review.panels("discovery") if t["stage"] == "validation")
    forged = {row["record"]: {"close": 1, "hold": 3, "rise": 4, "status": "seen"}}
    with pytest.raises(ValueError, match="sensor timeline"):
        list(archive_review.observed("discovery", [row], evidence, forged))


def test_offline_review_joins_the_two_earlier_studies(monkeypatch):
    from intent import check

    report = check.earlier()
    assert report["recordings"] == 5940
    assert report["selection_cap_lift_in_false_positives"] == 59
    assert report["training_ties"]["hold"]["changed"] == 2

    # A plausible-looking extra prediction cannot be hidden behind matching totals.
    original = check.table

    def misreport(path):
        rows = original(path)
        if path.name == "accuracy.csv":
            first = rows[0]
            first["fp"] = str(int(first["fp"]) + 1)
            first["tn"] = str(int(first["tn"]) - 1)
        return rows

    monkeypatch.setattr(check, "table", misreport)
    with pytest.raises(ValueError, match="confusion counts"):
        check.earlier()


def test_offline_review_rejects_relabelled_tie_and_fault(monkeypatch):
    from intent import check

    original = check.table

    def change_choice(path):
        rows = original(path)
        if path.name == "choices.csv":
            first = next(r for r in rows if r["changed"] == "True")
            first["candidate"] = first["ordinary"]
        return rows

    monkeypatch.setattr(check, "table", change_choice)
    with pytest.raises(ValueError, match="training-only ranking"):
        check.earlier()

    def change_fault(path):
        rows = original(path)
        if path.name == "trials.csv":
            first = next(r for r in rows if r["stage"] == "prefix" and r["outcome"] == "truncated")
            first["outcome"] = "policy_error"
        return rows

    monkeypatch.setattr(check, "table", change_fault)
    with pytest.raises(ValueError, match="training-only population"):
        check.earlier()
