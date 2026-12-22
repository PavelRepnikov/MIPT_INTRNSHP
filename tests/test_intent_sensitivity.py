"""The fixed-program sensitivity check must not reassign the test panel."""

from collections import Counter

import pytest

from intent import check, sensitivity


def reported(path):
    return check.table(check.HERE / path)


@pytest.fixture(scope="module")
def reruns():
    return reported("replay/policy.csv")


def test_only_the_assembly_endpoint_differs_and_all_common_actions_match(reruns):
    assert check.replays()["policy"] == {
        "records": 4682,
        "matched": 4246,
        "same_outcome": 4582,
        "same_success": 4682,
        "commands": 2381564,
        "repeat_commands": 2374006,
        "rounded_resets": 0,
    }
    assert sensitivity.matched_prefixes(reruns) == {
        "common_actions": 2356937,
        "earlier": 243,
        "later": 193,
        "changed_lengths": {"assembly": 436},
        "changed_outcomes": 100,
        "changed_milestones": 2,
    }
    differences = [r for r in reruns if r["match"] == "False"]
    assert {r["stage"] for r in differences if "milestones" in r["differences"]} == {"validation"}
    assert Counter((r["outcome"], r["repeat_outcome"]) for r in differences) == {
        ("policy_error", "policy_error"): 336,
        ("policy_error", "truncated"): 40,
        ("truncated", "policy_error"): 60,
    }
    tests = [r for r in differences if r["stage"] == "test"]
    assert len(tests) == 91
    assert {(r["repeat"], r["version"]) for r in tests} == {("3", "assembly-audit-05.2")}
    for field in ("first_action_difference", "first_state_difference"):
        with pytest.raises(ValueError, match="shorter recording"):
            sensitivity.matched_prefixes([{**differences[0], field: "1"}])


def test_repeated_forecast_checks_include_gains_and_losses_of_measurements():
    first = reported("results/forecasts.csv")
    again = reported("replay/forecasts.csv")
    assert len(first) == len(again) == 120
    changed = []
    for a, b in zip(first, again, strict=True):
        if a["verdict"] != b["verdict"]:
            assert a["task"] == "assembly" and a["repeat"] == "3"
            changed.append((a["panel"], a["id"], a["verdict"], b["verdict"]))
    assert set(changed) == {
        ("train", "assembly-audit-05", "unknown", "flat"),
        ("validation", "assembly-prefix-02", "short", "unknown"),
        ("validation", "assembly-audit-04", "short", "unknown"),
        ("validation", "assembly-audit-05", "flat", "unknown"),
    }
    confirmed = {
        (a["repeat"], a["id"]) for a in first if a["panel"] == "train" and a["verdict"] == "met"
    }
    assert len(confirmed) == 6
    for a, b in zip(first, again, strict=True):
        if (a["repeat"], a["id"]) in confirmed:
            assert a["verdict"] == b["verdict"] == "met" and a["delta"] == b["delta"]


def test_only_one_choice_changes_when_outcomes_are_replaced_without_generating_code(reruns):
    decisions = check.read(check.HERE / "receipts/choices.json")["choices"]
    rows = list(sensitivity.choices(reruns, decisions))
    dev = [r for r in reruns if r["stage"] != "test"]
    assert list(sensitivity.choices(dev, decisions)) == rows
    assert len(rows) == 12 and len(dev) == 858 + 2288
    assert sum(map(len, sensitivity.ranks(dev, "outcome").values())) == 143
    (switch,) = (r for r in rows if r["changed"])
    assert (switch["task"], switch["arm"], switch["repeat"]) == ("assembly", "audit", 3)
    assert switch["original"] == "assembly-audit-05.2"
    assert switch["repeat_choice"] == "assembly-audit-06.1"
    for version, before, after in (("chosen", 7, 11), ("alternative", 13, 10)):
        assert switch[f"{version}_first_validation_faults"] == before
        assert switch[f"{version}_again_validation_faults"] == after
    with pytest.raises(ValueError, match="complete outcomes"):
        list(sensitivity.choices(dev[1:], decisions))


def test_cpu_comparisons_end_at_last_common_reply_ignoring_the_extra_one():
    row = {
        "repeat": 1,
        "version": "assembly-prefix-01.0",
        "index": 1,
        "group": "lost",
        "record": "original",
        "steps": 3,
        "matched": 3,
        "status": "one_more_reply",
        "ticks": [1, 200, 300, 400, 490],
        "ticks_per_s": 100,
    }
    later = {**row, "ticks": [1, 20, 35, 44, 99], "ticks_per_s": 10}
    earlier = {**row, "status": "exit", "matched": 2, "ticks": [1, 500, 999]}
    rows = list(sensitivity.paired([row, row], [later, earlier], 1))
    first, second = rows
    assert first["full_prefix"] and not second["full_prefix"]
    assert first["b_cpu_s"] == 4.4 and first["b_last_s"] == 9.9
    assert second["common_actions"] == 2 and second["a_cpu_s"] == 3.0
    stats = sensitivity.contrast(rows)
    assert stats["statuses"] == {"one_more_reply / one_more_reply": 1, "one_more_reply / exit": 1}
    assert stats["full"]["median_delta_s"] == 0.4
    assert stats["partial"]["median_delta_s"] == 6.99
    with pytest.raises(ValueError, match="identical CPU input"):
        list(sensitivity.paired([row], [{**row, "record": "other"}], 1))
    with pytest.raises(ValueError):
        list(sensitivity.paired([row], [], 2))


def test_exact_change_in_closing_time_can_coincide_with_a_loss_of_target_lifts():
    rows = [
        r
        for r in reported("results/trials.csv")
        if r["repeat"] == "1"
        and r["stage"] == "validation"
        and r["version"] in {"peg-audit-05.0", "peg-audit-05.1"}
    ]
    reference = {r["seed"]: r for r in rows if r["version"].endswith(".0")}
    revised = {r["seed"]: r for r in rows if r["version"].endswith(".1")}
    assert reference.keys() == revised.keys() and len(reference) == 16
    assert {r["close_step"] for r in reference.values()} == {"20"}
    assert {r["close_step"] for r in revised.values()} == {"26"}
    assert sum("lifted=" in r["milestones"] for r in reference.values()) == 4
    assert not any("lifted=" in r["milestones"] for r in revised.values())


def test_allocation_restores_affinity_and_reuses_completed_passes(tmp_path, monkeypatch):
    from intent import affinity
    from search import logs

    allowed = {14, 15, 16}
    seen = []
    work, out = tmp_path / "work", tmp_path / "reports"
    cpus = set(allowed)

    def pin(pid, requested):
        assert pid == 0
        cpus.clear()
        cpus.update(requested)

    def launch(args, *, check):
        target = args[args.index("--output") + 1]
        assert check and len(cpus) == 1
        seen.append((target.stem, next(iter(cpus)), args[-1] == "--verify"))
        if args[-1] == "--verify":
            assert target.is_file()
        elif len(seen) == 2:
            raise OSError("interrupt during second pass")
        else:
            assert not target.exists()
            logs.write(target, {"pass": target.stem})

    monkeypatch.setattr(affinity.register, "publication", lambda path: "precommitted")
    monkeypatch.setattr(affinity, "topology", lambda cpu: {"logical_cpu": cpu})
    monkeypatch.setattr(affinity.os, "sched_getaffinity", lambda pid: cpus.copy())
    monkeypatch.setattr(affinity.os, "sched_setaffinity", pin)
    monkeypatch.setattr(affinity.subprocess, "run", launch)
    with pytest.raises(OSError, match="interrupt"):
        affinity.run(tmp_path, work, out)
    assert cpus == allowed and not (out / "allocation.json").exists()
    affinity.run(tmp_path, work, out)
    assert seen == [
        ("a1", 14, False),
        ("b1", 16, False),
        ("a1", 14, True),
        ("b1", 16, False),
        ("b2", 16, False),
        ("a2", 14, False),
    ]
    assert cpus == allowed
    assert list(logs.read(out / "allocation.json")["passes"]) == ["a1", "b1", "b2", "a2"]
    monkeypatch.setattr(affinity, "topology", lambda cpu: {"logical_cpu": 99})
    with pytest.raises(ValueError, match="same CPU allocation"):
        affinity.run(tmp_path, work, out)


def test_sequential_sample_is_the_same_under_four_worker_execution(reruns):
    jobs = check.read(check.HERE / "receipts/runtime.json")["jobs"]
    timed = check.read(check.HERE / "runtime.json")["cases"]
    replay = {t["record"]: t for t in reruns}
    outcomes = Counter()
    for job, case in zip(jobs, timed, strict=True):
        row = replay[job["record"]]
        assert case["record"] == row["record"] and row["task"] == "assembly"
        assert row["stage"] in check.TRAIN and case["matched"] == int(row["steps"])
        outcomes[job["group"], case["status"], row["repeat_outcome"]] += 1
    assert outcomes == {
        ("completed", "finished", "truncated"): 59,
        ("completed", "finished", "policy_error"): 1,
        ("lost", "one_more_reply", "policy_error"): 17,
    }


def test_both_cpu_16_passes_lose_the_same_two_workers_at_different_steps():
    for name, old_loss, old_finish in (
        ("b1", (672, 999), (961, 1001)),
        ("b2", (670, 996), (959, 1000)),
    ):
        report = check.read(check.HERE / f"affinity/{name}.json")
        cases = report["cases"]
        assert Counter(x["status"] for x in cases) == {
            "finished": 59,
            "one_more_reply": 16,
            "exit": 2,
        }
        assert all(r["ticks_per_s"] == 100 for r in cases)
        assert {
            (r["repeat"], r["version"], r["index"], r["steps"], r["group"]): (
                r["matched"],
                r["ticks"][-1],
            )
            for r in cases
            if r["status"] == "exit"
        } == {
            (3, "assembly-audit-04.2", 0, 672, "lost"): old_loss,
            (3, "assembly-audit-05.1", 2, 1000, "completed"): old_finish,
        }


def test_published_comparisons_cover_all_77_training_starts_in_each_order():
    result = sensitivity.verify()
    assert result["changed"] == 1 and result["choices"] == 12
    assert [row["cpu"] for row in result["passes"].values()] == [14, 16, 16, 14]
    for name in ("a1", "a2"):
        report = result["passes"][name]
        assert report["completed"]["status"] == {"finished": 60}
        assert report["lost"]["status"] == {"one_more_reply": 17}
    for i, n, extra in ((1, 17, 0.42), (2, 16, 0.43)):
        lost, ordinary = (result["pairs"][f"{i}/{k}"] for k in ("lost", "completed"))
        assert lost["full"]["n"] == n and lost["full"]["median_delta_s"] == 4.13
        assert ordinary["full"]["n"] == 59 and ordinary["full"]["median_delta_s"] == extra
        assert sum(g[k]["b_slower"] for g in (lost, ordinary) for k in ("full", "partial")) == 77
        assert sum(g[k]["a_slower"] for g in (lost, ordinary) for k in ("full", "partial")) == 0


def test_recount_rejects_relabelled_pass_or_reordered_allocation():
    from copy import deepcopy

    folder = check.HERE / "affinity"
    allocation = check.read(folder / "allocation.json")
    changed = deepcopy(allocation)
    changed["order"].reverse()
    with pytest.raises(ValueError, match="CPU order"):
        list(sensitivity.passes(check.HERE, changed))
    changed = deepcopy(allocation)
    changed["passes"]["a1"] = changed["passes"]["a2"]
    with pytest.raises(ValueError, match="complete CPU pass"):
        list(sensitivity.passes(check.HERE, changed))
