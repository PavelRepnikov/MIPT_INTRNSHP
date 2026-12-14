"""Exercise the full allocation in the all-rejected case without an API or simulator."""

from collections import Counter

import pytest

from benchmarks import deepseek
from evaluator import simulator as sim
from search import model
from study import design, register, rehearsal, tables, workflow


def test_full_budget_keeps_every_empty_search_and_never_opens_a_scene(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A synthetic budget test tried to use a model or simulator")

    for module, name in (
        (deepseek, "complete"),
        (deepseek, "token"),
        (sim, "make_env"),
        (model, "propose"),
    ):
        monkeypatch.setattr(module, name, forbidden)
    monkeypatch.setattr(register, "machine", dict)
    plan = design.main_plan()
    plan["id"] = rehearsal.ID
    plan["panels"] = {
        task: {
            "search": list(range(8)),
            "validation": list(range(8, 28)),
            "test": list(range(28, 128)),
        }
        for task in design.TASKS
    }
    for k in ("live_call_cap", "completion_token_cap", "request_byte_cap"):
        plan["budget"][k] = 0
    monkeypatch.setattr(rehearsal, "plan", lambda: plan)

    def rejected(job, request):
        return {
            "source": "",
            "model": model.MODEL,
            "seconds": 0.0,
            "finish_reason": "length",
            "input_tokens": 100,
            "output_tokens": design.MAX_TOKENS,
        }

    monkeypatch.setattr(rehearsal, "fixture", rejected)
    root = tmp_path / "synthetic"
    assert workflow.run("search", rehearsal_root=root, stop=1617) is None
    for stage in workflow.STAGES:
        result = workflow.run(stage, rehearsal_root=root)
        assert not result["stages"][stage]["counts"]
    data = workflow.run("test", rehearsal_root=root, audit=True)
    assert result == data
    summary = tables.export(data, tmp_path / "report")
    usage = summary["usage"]
    assert usage["attributed_output"] == 13_312_000
    assert usage["assigned"] == usage["unattempted"] == 71_500
    assert usage["statuses"] == {"invalid": 3250}
    # A-D share every slot when rejected replies and histories coincide.
    # E shares three founders, then makes seven independent requests.
    assert usage["fixture_slots"] == 65 * 17 and usage["shared_slots"] == 65 * 33
    assert usage["live_requests"] == usage["episodes"] == 0
    assert Counter(p["policy"] for p in data["selection"]["programs"].values()) == {None: 325}
    for task in summary["methods"].values():
        assert all(arm["no_program"] == arm["n"] for arm in task.values())
    for task in summary["contrasts"].values():
        for contrast in task.values():
            assert all(
                p["constant"] and p["paired_95_pp"] == [-100, 100] for p in contrast.values()
            )
