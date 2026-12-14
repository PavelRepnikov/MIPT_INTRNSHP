"""Cross-check paper inputs from published CSVs without an API, GPU or model code."""

import csv
import json
from collections import Counter, defaultdict
from statistics import mean

import numpy as np
import pytest

from report import build, live

ROOT = build.DATA / "discovery"
PAIRED = ROOT / "paired"


def _rows(file):
    with file.open(newline="") as stream:
        return list(csv.DictReader(stream))


def _total(rows, field):
    return sum(int(r[field]) for r in rows)


def test_published_search_totals_distinguish_charges_progress_and_credit():
    studies = defaultdict(list)
    for row in _rows(ROOT / "episodes.csv"):
        studies[row["study"]].append(row)
    ledger = {r["study"]: r for r in _rows(ROOT / "costs.csv")}
    assert set(ledger) - set(studies) == {"assembly-probe", "peg-mechanism-branches"}
    for name, rows in studies.items():
        usage = ledger[name]
        assert len(rows) == int(usage["assigned"])
        for k in ("attempted", "executed"):
            assert _total(rows, k) == int(usage[k])
        assert _total(rows, "steps") == int(usage["actions"])
        assert not any(int(r["success"]) and r["status"] != "evaluated" for r in rows)
    d2 = [r for r in studies["object-discovery"] if r["task"] == "ThreePieceAssembly_D2"]
    first = [r for r in d2 if r["first_piece_assembled_step"]]
    assert len(first) == 4 and len({r["seed"] for r in first}) == 1
    assert sum(bool(r["lost_insert_step"]) for r in first) == 1
    assert all(r["success"] == "0" for r in d2)
    pilot = studies["peg-symmetry"]
    assert sum(r["executed"] == "1" and r["status"] == "interrupted" for r in pilot) == 5
    assert len(list(live.searches(ROOT))) == 9
    founders = list(live.founders(ROOT))
    assert [row[1:] for row in founders] == [
        ["176", "114", "33", "0", "57", "0"],
        ["176", "114", "17", "2", "58", "16"],
        ["168", "90", "22", "0", "53", "0"],
    ]
    assert list(live.costs(ROOT))[-1][1] == f"{_total(ledger.values(), 'requests'):,}"


def test_precommitted_parent_and_all_assignments_recover_the_reported_interaction():
    predictions = json.loads((ROOT / "peg-paired-predictions.json").read_text())
    summary = json.loads((PAIRED / "summary.json").read_text())
    parents = _rows(PAIRED / "parents.csv")
    trials = _rows(PAIRED / "trials.csv")
    assert len(parents) == len(predictions["searches"]) == 24
    assert len(trials) == summary["paired"]["charged"]
    assert _total(trials, "executed") == summary["paired"]["episodes"]
    assert summary["design_sha256"] == predictions["design_sha256"]
    results = defaultdict(list)
    for parent, frozen in zip(parents, predictions["searches"], strict=True):
        job = parent["job"]
        assert job == frozen["job"]
        evidence = frozen["first"]
        rows = [t for t in trials if t["job"] == job]
        if not evidence:
            assert not parent["parent"] and not rows
            continue
        assert int(parent["parent"]) == evidence["parent"]
        assert int(parent["decision"]) == evidence["slot"]
        assert int(parent["votes"]) == evidence["votes"]
        flag = evidence["votes"] >= 2 and evidence["votes"] * 2 > int(parent["failures"])
        assert evidence["flagged"] == flag == (parent["flagged"] == "True")
        assert Counter((int(t["index"]), int(t["scene"])) for t in rows) == Counter(
            (index, scene) for index in range(5) for scene in predictions["scenes"]
        )
        assert all(t["phase"] == ["parent", *frozen["order"]][int(t["index"])] for t in rows)
        baselines = {t["scene"]: int(t["success"]) for t in rows if t["index"] == "0"}
        assert mean(baselines.values()) == float(parent["parent_rate"])
        rates = {}
        for phase in ("grasp", "place"):
            branch = [r for r in rows if r["phase"] == phase]
            assert len(branch) == int(parent[f"{phase}_assigned"]) == 16
            change = Counter(int(t["success"]) - baselines[t["scene"]] for t in branch)
            assert change[1] == int(parent[f"{phase}_recovered"])
            assert change[-1] == int(parent[f"{phase}_lost"])
            rates[phase] = _total(branch, "success") / 16
        difference = rates["grasp"] - rates["place"]
        assert difference == float(parent["difference"])
        results["flagged" if flag else "unflagged"].append(difference)
        if parent["inconclusive_only"] == "True":
            assert not flag and evidence["votes"] == 0
            results["inconclusive_only"].append(difference)
    stats = summary["estimates"]
    for group, values in results.items():
        assert stats[group]["difference"]["values"] == values
    left, right = results["flagged"], results["unflagged"]
    assert stats["interaction"] == pytest.approx(mean(left) - mean(right))
    if min(len(left), len(right)) > 1:
        rng = np.random.default_rng(20261213)
        draws = [rng.choice(v, size=(10000, len(v))).mean(axis=1) for v in (left, right)]
        assert stats["ci95"] == pytest.approx(np.quantile(draws[0] - draws[1], [0.025, 0.975]))
    else:
        assert stats["ci95"] is None
    assert len(list(live.paired(PAIRED))) == 6
    assert len(live.distances(PAIRED)) == len(left) + len(right)


def test_all_successful_collection_trials_and_parent_clips_have_native_traces():
    from evaluator import sandbox
    from report import approach
    from search import logs

    directory = ROOT / "insertions"
    index = logs.read(directory / "index.json")
    clips = index["clips"]
    successes = Counter()
    for r in _rows(ROOT / "episodes.csv"):
        if r["study"] == "peg-mechanism" and r["success"] == "1":
            key = "-".join((r["seed"], r["slot"], r["scene"]))
            panel = r["panel"]
            if panel == "validation":
                panel += "-" + r["checkpoint"]
            successes[key, panel] += 1
            assert clips[key]["actions"] == int(r["steps"])
            assert clips[key]["policy"] == r["policy"]
    assert successes == Counter((k, panel) for k, v in clips.items() for panel in v["panels"])
    assert successes["1112-6-43", "search"] == 1
    assert successes["1116-2-11", "research"] == 1
    assert clips["1116-2-11"]["actions"] == 57
    assert clips["1112-6-43"]["parent"] == "1112-4-43"
    assert clips["1112-6-43"]["first_changed_action"] == 80
    assert clips["1122-7-2"]["identical_actions"] == 1
    assert clips["1122-7-2"]["state_sha256"] == clips["1122-2-2"]["state_sha256"]
    assert {(k, v) for (k, v) in successes if k.startswith("1116-10-") and v == "search"} == {
        (f"1116-10-{scene}", "search") for scene in (0, 2, 17, 43)
    }
    by_clip = defaultdict(list)
    for r in _rows(directory / "trajectory.csv"):
        case = r["clip"]
        by_clip[case].append(r)
        head = [float(r[f"{k}_mm"]) / 1000 for k in "xyz"]
        expected = approach.gap_mm(head, float(r["radius_mm"]) / 1000)
        # Rounding positions and distance independently to 0.0001 mm.
        assert float(r["gap_mm"]) == pytest.approx(expected, abs=0.00025)
        assert bool(int(r["native_success"])) == (expected == 0)
    assert set(by_clip) == set(clips)
    assert set(index["video_sha256"]) == set(clips)
    for name, clip in clips.items():
        trajectory = by_clip[name]
        assert [int(r["action"]) for r in trajectory] == list(range(1, clip["actions"] + 1))
        assert _total(trajectory, "native_success") == int(clip["outcome"] == "success")
        source = directory / (name.rpartition("-")[0] + ".py.txt")
        assert sandbox.identifier(source.read_bytes()) == clip["policy"]
        if first := clip.get("first_changed_action"):
            a = by_clip[clip["parent"]]
            assert [{**r, "clip": name} for r in a[: first - 1]] == trajectory[: first - 1]


def test_step8_requests_match_frozen_hashes_and_include_unchanged_replies():
    ledger = _rows(PAIRED / "requests.csv")
    predictions = json.loads((ROOT / "peg-paired-predictions.json").read_text())
    assignments = _rows(PAIRED / "trials.csv")
    scores = json.loads((PAIRED / "summary.json").read_text())
    assert len(ledger) == scores["paired"]["live_calls"] == 72
    for key in ("input_tokens", "output_tokens"):
        assert _total(ledger, key) == scores["paired"][key]
    assert [int(r["request"]) for r in ledger] == list(range(1, 73))
    assert Counter(r["phase"] for r in ledger if r["rejection"] == "unchanged") == {
        "grasp": 7,
        "place": 2,
    }
    assert len({r["reply_sha256"] for r in ledger}) == 71
    first = {}
    observed = Counter((r["job"], r["index"], r["phase"], r["status"]) for r in assignments)
    for r in ledger:
        same = first.setdefault(r["reply_sha256"], r["request"])
        assert r["repeat_of"] == (same if same != r["request"] else "")
        assert observed[r["job"], r["index"], r["phase"], r["status"]] == 8
    for job in predictions["searches"]:
        rows = [r for r in ledger if r["job"] == job["job"]]
        assert [r["phase"] for r in rows] == job["order"]
        for r in rows:
            assert r["prompt_sha256"] == job["prompt_sha256"][r["phase"]]
            assert bool(int(r["flagged"])) == job["first"]["flagged"]


def test_paired_retention_and_sensitivity_follow_numbered_episode_rows():
    """Each edit has its own chance to repeat a parent success on the same layout."""
    rows = _rows(PAIRED / "trials.csv")
    original = {(t["job"], t["scene"]): t["success"] == "1" for t in rows if t["index"] == "0"}
    assert len(original) == 18 * 8
    assert {key for key, won in original.items() if won} == {
        (f"PegInsertionSide-v1/{seed}/phase", "60") for seed in (1116, 1122)
    }
    status = Counter(t["outcome"] or t["status"] for t in rows)
    assert status == {"truncated": 640, "invalid": 72, "policy_error": 2, "success": 6}
    usable, preserved, lost, ties = Counter(), Counter(), Counter(), Counter()
    changes = defaultdict(list)
    gains = []
    for t in rows:
        phase = t["phase"]
        if phase == "parent":
            continue
        baseline = original[t["job"], t["scene"]]
        won = t["success"] == "1"
        if won and not baseline:
            gains.append(t)
        if baseline:
            if won:
                preserved[phase] += 1
            else:
                lost[phase] += 1
        if t["outcome"] == "policy_error" or t["status"] == "invalid":
            assert not t["identical_actions"] and not t["first_change_step"]
            continue
        key = int(t["flagged"]), phase
        usable[key] += 1
        if t["first_change_step"]:
            assert t["identical_actions"] == "0"
            changes[key].append(int(t["first_change_step"]))
        else:
            assert t["identical_actions"] == "1" and baseline == won
            ties[key] += 1
        if won and phase == "grasp":
            assert t["identical_actions"] == "1"
    assert not gains
    assert preserved == {"grasp": 3, "place": 1}
    assert lost == {"grasp": 1, "place": 3}
    for key, expected in {
        (1, "grasp"): (64, 0, 2, 2.5, 9),
        (1, "place"): (56, 8, 72, 78, 88),
        (0, "grasp"): (168, 56, 2, 4, 49),
        (0, "place"): (214, 25, 30, 79, 97),
    }.items():
        actions = changes[key]
        assert (usable[key], ties[key], min(actions), np.median(actions), max(actions)) == expected
    # Delete one parent or one layout after observing the interaction.
    for field, remove in (("job", "PegInsertionSide-v1/1116/phase"), ("scene", "60")):
        wins = Counter(
            (t["flagged"], t["phase"]) for t in rows if t[field] != remove and t["success"] == "1"
        )
        for flag in "01":
            assert wins[flag, "grasp"] == wins[flag, "place"]


def test_contact_changes_use_each_edits_matched_original_on_the_same_scene():
    trials = _rows(PAIRED / "trials.csv")
    data = json.loads((PAIRED / "approach.json").read_text())
    observed = {(r["job"], str(r["index"]), str(r["scene"])): r for r in data["observations"]}
    assert len(observed) == 648
    contacts = defaultdict(Counter)
    additions = Counter()
    for trial in trials:
        if trial["status"] == "invalid" or trial["outcome"] == "policy_error":
            continue
        job, choice, scene = trial["job"], trial["index"], trial["scene"]
        r, parent = observed[job, choice, scene], observed[job, "0", scene]
        flagged = trial["flagged"] == "1"
        if flagged:
            assert r["nearest_mm"] > 5
        if choice == "0":
            continue
        pair = parent["camera_contact"], r["camera_contact"]
        contacts[flagged, trial["phase"]][pair] += 1
        if flagged and trial["phase"] == "grasp" and pair == (0, 1):
            additions[int(job.split("/")[1])] += 1
    assert additions == {1102: 8, 1113: 10, 1119: 10}
    for key, expected in {
        (True, "grasp"): (64, 28, 1, 21),
        (True, "place"): (56, 1, 4, 18),
        (False, "grasp"): (168, 30, 8, 40),
        (False, "place"): (214, 0, 19, 35),
    }.items():
        counts = contacts[key]
        assert (counts.total(), counts[0, 1], counts[1, 0], counts[1, 1]) == expected
