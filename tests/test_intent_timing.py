"""The offline CPU check should also reconstruct the preceding pilot's sampling rule."""

from copy import deepcopy

import pytest

from intent import check
from lessons import plan


@pytest.fixture(scope="module")
def observed():
    sample = check.read(plan.HERE / "receipts/runtime.json")
    data = check.read(plan.HERE / "runtime.json")
    return sample, data


def test_recount_the_same_earlier_sample_from_an_unfiltered_csv(observed):
    saved, data = observed
    rows = check.table(plan.HERE / "results/trials.csv")
    sample = check.cpu_sample(rows)
    assert sample == {k: saved[k] for k in ("attempts", "lost", "jobs")}
    assert check.cpu_stats(sample["jobs"], data["cases"], saved["cpu_limit"]) == data["summary"]


def test_cpu_bound_counts_exits_only_including_exact_boundary(observed):
    sample, data = observed
    case = deepcopy(next(x for x in data["cases"] if x["status"] == "one_more_reply"))
    job = next(j for j in sample["jobs"] if j["record"] == case["record"])
    case["status"] = "exit"
    case["ticks_per_s"] = 100
    case["ticks"] = [990] * (1 + case["matched"])
    assert check.cpu_stats([job], [case], 10)["lost"]["exits_near_limit"] == 1
    case["ticks"][-1] = 1011
    assert check.cpu_stats([job], [case], 10)["lost"]["exits_near_limit"] == 0
    case["ticks"][-1] = 989
    with pytest.raises(ValueError, match="CPU readings"):
        check.cpu_stats([job], [case], 10)


def test_recount_rejects_lost_sample_changed_input_and_extra_ticks(observed):
    sample, data = observed
    cases = deepcopy(data["cases"])
    with pytest.raises(ValueError, match="CPU sample size"):
        check.cpu_stats(sample["jobs"], cases[:-1], 10)
    with pytest.raises(ValueError, match="binding"):
        check.cpu_stats(sample["jobs"], cases[::-1], 10)
    cases[0]["ticks"].append(cases[0]["ticks"][-1])
    with pytest.raises(ValueError, match="CPU readings"):
        check.cpu_stats(sample["jobs"], cases, 10)
