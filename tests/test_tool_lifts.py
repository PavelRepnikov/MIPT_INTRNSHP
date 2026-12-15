"""Audit lift duration, observation timing and the offset rim independently."""

from types import SimpleNamespace as Record

import numpy as np
import pytest

from report import tool_lifts as lifts


def test_rim_uses_all_four_walls_and_rotated_offset():
    angle = 0.6
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    origin = np.array([-0.10, 0.044, 0.88])
    table = np.array([0, 0, 0.8])
    # Four wall centers surround the offset tube. The body center is 45 mm away in y.
    walls = np.array(
        [[0, 0.039, 0.005], [0, 0.051, 0.005], [-0.006, 0.045, 0.005], [0.006, 0.045, 0.005]]
    )
    data = Record(
        geom_xmat=np.tile(rotation.reshape(1, 9), (4, 1)),
        geom_xpos=origin + walls @ rotation.T,
        body_xpos=[origin],
        body_xmat=[rotation.ravel()],
    )
    native = Record(
        sim=Record(data=data, model=Record(geom_size=np.tile([0.0005, 0.006, 0.075], (4, 1)))),
        obj_geom_id={f"stand_wall_{i}": i for i in range(4)},
        obj_body_id={"stand": 0},
        stand=Record(mount_location=[0, 0.045], size=[0.14, 0.12, 0.16]),
        table_offset=table,
    )
    expected = origin + rotation @ [0, 0.045, 0.080] - table
    np.testing.assert_allclose(lifts.rim_center(native), expected)
    data.geom_xpos[1, 2] += 0.00001
    with pytest.raises(ValueError, match="opening"):
        lifts.rim_center(native)


def trial():
    original = {
        "episode": {"actions": [0] * 100, "seed": 1001, "milestones": {"frame_lifted": 1}},
        "diagnosis": {"reason": "no_retained_lift"},
    }
    ticks = []
    for t in range(101):
        held = 1 <= t <= 6 or 8 <= t <= 22
        ticks.append(
            [
                held,
                True,
                min(t, 6),
                t >= 6,
                False,
                False,
                69.99 if held else None,
                10.0 if t in (12, 17, 28) else None,
                {20: 5.0, 30: 1.0}.get(t),
            ]
        )
    return original, {"diagnosis": original["diagnosis"], "elapsed_s": 1.5, "samples": ticks}


def test_persistence_requires_consecutive_ticks_and_first_fit_uses_no_oracle():
    item, captures = trial()
    described = lifts.describe(item, captures)
    assert described["longest_lift"] == 15 and described["lift_ticks"] == 21
    assert described["lift_checks"] == 2
    assert (described["first_probe"], described["first_error_mm"]) == (20, 5.0)
    summary = lifts.tally([described])
    assert summary["within_70mm"] == summary["duration_six"] == 1
    assert summary["duration_twenty"] == 0 and summary["accurate_first"] == 1
    assert summary["ten_fit"] == 0 and summary["first_fit"] == 1
    captures["samples"][20][-1] = 5.01
    assert lifts.tally([lifts.describe(item, captures)])["accurate_first"] == 0


def test_refuse_shifted_measurements_and_bad_trace_values():
    item, captures = trial()
    item["episode"]["milestones"]["frame_lifted"] = 2
    with pytest.raises(ValueError, match="first native lift"):
        lifts.describe(item, captures)
    captures["samples"][42][-1] = 6.0
    with pytest.raises(ValueError, match="timing"):
        lifts.describe(item, captures)
    captures["samples"][42][-1] = float("nan")
    with pytest.raises(ValueError, match="distance"):
        lifts.describe(item, captures)


@pytest.mark.sim
def test_rim_matches_top_of_visual_opening_before_and_after_settling():
    from contextlib import closing

    from evaluator import simulator as sim

    with closing(sim.make_env(sim.TOOLHANG, True)) as env:
        env.reset(seed=17, options={"reconfigure": True})
        native = env.native
        hole = native.sim.model.geom_name2id("stand_hole_vis_vis")
        for tick in range(11):
            if tick:
                env.step(np.zeros(7))
            data = native.sim.data
            top = (
                data.geom_xpos[hole]
                + data.geom_xmat[hole].reshape(3, 3)[:, 2] * native.sim.model.geom_size[hole, 2]
            )
            np.testing.assert_allclose(
                lifts.rim_center(native), top - native.table_offset, atol=1e-8
            )
            base = data.site_xpos[native.obj_site_id["stand_mount_site"]]
            assert np.linalg.norm(top - base) == pytest.approx(0.045, abs=1e-8)


def test_publication_weights_repeated_inputs_and_checks_all_exports(tmp_path, monkeypatch):
    from search import logs
    from study import register

    monkeypatch.setattr(register, "ROOT", tmp_path)
    original, value = trial()
    paths = [tmp_path / f"copy-{i}.json" for i in (0, 1)]
    for i, path in enumerate(paths):
        logs.write(path, {**original, "policy": f"source-{i}"})
    traces = {"a": {**value, "stream": "a"}}
    folder = tmp_path / "report"
    lifts.export({"a": paths}, traces, folder, verify=False)
    lifts.export({"a": paths}, traces, folder, verify=True)
    import json

    summary = json.loads((folder / "summary.json").read_text())
    assert summary["records"]["sources"] == summary["records"]["count"] == 2
    assert summary["streams"]["count"] == 1
    assert summary["seconds"] == value["elapsed_s"]
    file = folder / "assignments.csv"
    file.write_text(file.read_text().replace("source-0", "source-extra"))
    with pytest.raises(ValueError, match="assignments"):
        lifts.export({"a": paths}, traces, folder, verify=True)
