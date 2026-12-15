"""Independent checks for the post hoc peg sensor experiment."""

import pytest

from evaluator import sandbox
from report import rank_plan, refit_eval, refit_plan
from search import logs
from study import design

SRC = """def perceive():
    return robot.peg_opening(obs, face, half)

def place(obs, mem):
    # robot.track_peg(obs, x, half)
    msg = 'φ'; x = robot.track_peg(
        obs, pred, half)
    y = robot.peg_opening(obs, mem['face'], half, square=True)
    return x, y, robot.track_peg(obs, pred2, half)

def transport():
    return robot.track_peg(obs, p, half)
""".encode()


def test_mask_preserves_other_calls_and_does_not_change_arguments():
    versions = refit_plan.variants(SRC)
    assert versions["full"] == SRC
    assert len({sandbox.identifier(v) for v in versions.values()}) == 4
    peg, opening, both = (versions[k] for k in refit_eval.HIDDEN)
    assert b"x = (robot.track_peg(\n        obs, pred, half), None)[1]" in peg
    assert b"return x, y, (robot.track_peg(obs, pred2, half), None)[1]" in peg
    assert peg.count(b"None)[1]") == 2
    assert opening.count(b"None)[1]") == 1
    assert both.count(b"None)[1]") == 3
    for v in versions.values():
        assert refit_plan.other_functions(v) == refit_plan.other_functions(SRC)
        assert b"# robot.track_peg(obs, x, half)" in v
    bare = b"def place(obs, mem):\n    return 'track_peg'\n"
    assert set(refit_plan.variants(bare).values()) == {bare}


@pytest.mark.parametrize(
    ("bad", "why"),
    [
        (b"def x(): pass", "one placement"),
        (b"def place(): other.track_peg()", "receiver"),
        (b"def place(): robot.track_peg(robot.peg_opening())", "Nested"),
    ],
)
def test_unexpected_structure_stops_the_plan(bad, why):
    with pytest.raises(ValueError, match=why):
        refit_plan.variants(bad)


def test_development_layouts_do_not_enter_registered_or_ranking_trials():
    panel = set(refit_plan.layouts())
    assert len(panel) == 108
    peg = refit_plan.TASK
    withheld = set(logs.read(rank_plan.PLAN)["panels"][peg])
    assert panel == set(range(128)) - withheld
    for official in design.main_plan()["panels"][peg].values():
        assert panel.isdisjoint(official)


def fixture():
    # One shared parent/selection, one B child and a measurement it depends on.
    programs = []
    for rep in (1, 2):
        for method in ("phase", "fresh"):
            base = "child" if rep == 1 and method == "phase" else "parent"
            refs = [(base, "selected", 5)]
            if base == "child":
                refs.append(("parent", "parent", 2))
            for source, role, slot in refs:
                programs.append(
                    {
                        "job": f"peg/{rep}/{method}",
                        "repetition": rep,
                        "role": role,
                        "slot": slot,
                        "conditions": {
                            k: "masked" if source == "child" and "track_peg" in v else source
                            for k, v in refit_plan.MASKS.items()
                        },
                    }
                )
    cases = []
    for source in ("parent", "child", "masked"):
        for scene in (1, 2):
            cases.append(
                {
                    "policy": source,
                    "scene": scene,
                    "actions_sha256": source,
                    "fault": False,
                    "native": source == "child" or (source == "masked" and scene == 1),
                    "lost": False,
                    "lift": True,
                    "entry": True,
                }
            )
    return {"programs": programs, "panels": {refit_plan.TASK: [1, 2]}}, cases


def test_paired_masks_count_unchanged_sources_and_do_not_mix_methods_or_parents():
    plan, cases = fixture()
    rows = refit_eval.compare(plan, cases)
    stats, parents = refit_eval.summarize(rows)
    assert stats["phase"]["full"]["native"] == 2
    b = stats["phase"]["hide_peg"]
    assert b["assigned"] == 4 and b["changed"] == 1 and b["action_change"] == 2
    assert b["full_only"] == 1 and b["masked_only"] == 0 and b["loss_to_fault"] == 0
    assert b["full_minus_hidden"]["effect_pp"] == 25
    assert stats["phase"]["hide_opening"]["full_minus_hidden"]["constant"]
    assert stats["fresh"]["hide_peg"]["changed"] == 0
    assert stats["difference_of_changes"]["hide_peg"]["blocks_pp"] == [50, 0]
    assert [r["change"] for r in parents] == [2, 1, 2, 1]
    with pytest.raises(ValueError, match="Duplicate"):
        refit_eval.compare(plan, cases + [cases[0]])
    with pytest.raises(ValueError, match="Missing"):
        refit_eval.compare(plan, cases[:-1])
    with pytest.raises(ValueError, match="repeated"):
        refit_eval.summarize(rows[1:])


def test_masked_error_or_missing_record_is_a_loss_with_explicit_reason():
    plan, cases = fixture()
    for missing in (True, False):
        cases[-1].update(lost=missing, fault=not missing)
        stats, _ = refit_eval.summarize(refit_eval.compare(plan, cases))
        k = stats["phase"]["hide_peg"]
        assert k["loss_to_fault"] == int(not missing)
        assert k["loss_to_missing"] == int(missing)
        assert k["comparable"] == 4 - int(missing)
        assert k["full_minus_hidden"]["effect_pp"] == 25
