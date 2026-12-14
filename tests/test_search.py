"""Small search contracts. No live DeepSeek requests or simulator assets."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from benchmarks import deepseek, splits
from evaluator import protocol, sandbox
from evaluator import simulator as sim
from search import engine, evaluation, logs, model, monitor, population, program, resets
from search.__main__ import dispatch, parser
from tests.fakes import Environment
from tests.test_boundary import example_obs

PHASES = ("perceive", "grasp", "transport", "place")
HOLD = "return robot.gripper(robot.OPEN), True"


def source(first=HOLD):
    return "\n".join(
        f"def {name}(obs, mem, tick, cycle):\n    {first if i == 0 else HOLD}"
        for i, name in enumerate(PHASES)
    )


def test_fresh_peg_profiles_are_balanced_and_versioned(tmp_path):
    seen = []
    for seed in range(701, 704):
        opts = {"condition": "phase", "camera_clearance": True, "placement_entry": True}
        default = population.Config(sim.PEG, 10, seed=seed, **opts)
        assert "prompt_profile" not in default.settings()
        cfg = population.Config(
            sim.PEG, 10, seed=seed, **opts, prompt_profile=population.PEG_PROFILE
        )
        for i in range(2):
            # Founders are independent even if the previous source was invalid.
            history = [{"status": "invalid", "slot": 1}] * i
            body = engine._request(tmp_path, cfg, history)["body"]
            revised = population.Config(
                sim.PEG, 10, seed=seed, **opts, prompt_profile=population.PATCH_PROFILE
            )
            assert body == engine._request(tmp_path, revised, history)["body"]
            checked = population.Config(
                sim.PEG, 10, seed=seed, **opts, prompt_profile=population.FRAME_PROFILE
            )
            frame_body = engine._request(tmp_path, checked, history)["body"]
            assert "same instant" in frame_body["messages"][1]["content"]
            assert frame_body["messages"][0] == body["messages"][0]
            symmetry = population.Config(
                sim.PEG, 10, seed=seed, **opts, prompt_profile=population.JAW_PROFILE
            )
            revised_body = engine._request(tmp_path, symmetry, history)["body"]
            checked_user = frame_body["messages"][1]["content"]
            jaw_user = revised_body["messages"][1]["content"]
            assert "same instant" in jaw_user and "Parallel jaws" in jaw_user
            assert "Parallel jaws" not in checked_user
            assert revised_body["messages"][0] == frame_body["messages"][0]
            assert population.JAW_PROFILE in population.PATCH_PROFILES
            user = body["messages"][-1]["content"]
            legacy = engine._request(tmp_path, default, history)["body"]
            assert "peg_opening(" in user and "square=True" in user
            assert "same instant" not in user
            assert "peg_opening(" not in legacy["messages"][-1]["content"]
            assert "Previous proposal" not in user
            seen.append(next(p for p in population.PEG_IDEAS if user.endswith(p)))
    assert all(seen.count(p) == 2 for p in population.PEG_IDEAS)
    with pytest.raises(ValueError, match="discovery prompt"):
        population.Config(sim.PEG, 2, prompt_profile=population.PEG_PROFILE)
    with pytest.raises(ValueError, match="discovery prompt"):
        population.Config(sim.PEG, 2, prompt_profile="arbitrary", **opts)


@pytest.mark.parametrize("task", [sim.PROCEDURAL, sim.TOOLHANG, sim.ASSEMBLY])
def test_object_discovery_profiles_keep_task_boundaries(tmp_path, task):
    profile = population.OBJECT_PROFILE
    with pytest.raises(ValueError, match="Object discovery"):
        population.Config(sim.PEG, 6, condition="phase", prompt_profile=profile)
    with pytest.raises(ValueError, match="Object discovery"):
        population.Config(task, 6, prompt_profile=profile)
    prompts = []
    for seed in range(801, 804):
        cfg = population.Config(task, 6, seed=seed, condition="phase", prompt_profile=profile)
        for i in range(2):
            history = [{"status": "invalid", "slot": 1}] * i
            body = engine._request(tmp_path, cfg, history)["body"]
            user = body["messages"][-1]["content"]
            assert "peg_opening(" not in user and "same instant" in user
            assert "robot.landmarks(obs," in user and "Previous proposal" not in user
            prompts.append(next(p for p in population.OBJECT_IDEAS if user.endswith(p)))
    assert profile in population.PATCH_PROFILES
    assert all(prompts.count(p) == 2 for p in population.OBJECT_IDEAS)


def test_single_phase_splice_obeys_the_same_validation_and_lock():
    parent = program.validate(source()).source
    fragment = "def grasp(obs, mem, tick, cycle):\n    return robot.gripper(robot.CLOSE), True"
    expected = source().replace("def grasp(obs, mem, tick, cycle):\n    " + HOLD, fragment)
    child = program.validate(fragment, anchor=parent, allowed="grasp", single=True)
    assert child == program.validate(expected, anchor=parent, allowed="grasp")
    assert child.changed == ["grasp"]
    with pytest.raises(ValueError, match="missing phase"):
        program.validate(fragment, anchor=parent, allowed="grasp")
    with pytest.raises(ValueError, match="parent"):
        program.validate(fragment, allowed="grasp", single=True)
    for bad in (
        source(),
        fragment.replace("grasp", "place"),
        fragment.replace("CLOSE", "OPEN"),
        fragment.replace("return", "import os\n    return"),
        fragment.replace("robot.CLOSE", "obs.extra"),
        fragment + "\nx = 42",
    ):
        with pytest.raises(ValueError):
            program.validate(bad, anchor=parent, allowed="grasp", single=True)


@pytest.mark.parametrize(
    ("bad", "why"),
    [
        ("", "missing phase"),
        ("def act(obs): pass", "top-level"),
        (source().replace("mem, tick", "mem, t", 1), "expected plain"),
        (source().replace("tick, cycle", "tick, cycle=0", 1), "expected plain"),
        (source() + "\n" + source(), "duplicate"),
        ("@exec\n" + source(), "expected plain"),
        (source("import os\n    " + HOLD), "remove imports"),
        (source("import numpy as np, os\n    " + HOLD), "remove imports"),
        (source("global _phase\n    " + HOLD), "Global"),
        (source("break"), "syntax"),
        (source("return robot.box_pose('base_camera', None, [1]*3), True"), "camera object"),
        (source("return robot.point_cloud(camera='wrist'), True"), "camera object"),
        (source("return robot.move(obs.qpos, [0]*3, None, 1), True"), "keyword"),
        (source("return robot.xyz(), True"), "unknown robot"),
        (source("return obs.extra, True"), "unknown obs"),
        (source("return misspelled, True"), "misspelled"),
        (source("def f(): return unknown\n    " + HOLD), "unknown"),
        (source("robot.move = 0\n    " + HOLD), "attribute"),
        (source("return globals(), True"), "unavailable"),
        (source("return _memory, True"), "_memory"),
        (source("return place(obs, mem, tick, cycle)"), "place"),
        (source("return ["), "syntax"),
        ("#" * 20_000, "exceed"),
    ],
)
def test_rejects_malformed_programs(bad, why):
    with pytest.raises(ValueError, match=why):
        program.prepare(bad)


def test_checker_never_runs_model_text_and_ignores_formatting(tmp_path):
    output = tmp_path / "canary"
    with pytest.raises(ValueError):
        program.prepare(f"open({str(output)!r},'w')\n" + source())
    assert not output.exists()
    raw, identity = program.prepare(source())
    assert raw.decode().endswith(program.DRIVER)
    assert identity == program.prepare("```python\n" + source() + " # comment\n```")[1]
    assert (
        identity
        == program.prepare(
            "\n".join(f"def {phase}(obs,mem,tick,cycle): {HOLD}" for phase in reversed(PHASES))
        )[1]
    )
    assert identity != program.prepare(source("return np.zeros(7),False"))[1]


def test_driver_cycles_memory_and_preloaded_numpy_in_real_worker():
    raw, _ = program.prepare(
        source(
            "import numpy as np\n    def move(): return np.zeros(7)\n"
            "    mem['n'] = mem.get('n', 0) + 1\n    a = move()\n"
            "    a[:3] = [tick, cycle, mem['n']/8]\n    return a, tick == 1"
        )
    )
    for seed in (2, 5):
        ep = sandbox.run_candidate(Environment(), raw, seed=seed, physics_only=True, max_steps=7)
        assert ep.outcome == "step_limit"
        assert ep.actions[0][:3] == [0, 0, 0.125]
        assert ep.actions[1][:3] == [1, 0, 0.25]
        assert ep.actions[2:5] == [[0] * 6 + [1]] * 3
        assert ep.actions[5][:3] == [0, 1, 0.375]


def test_worker_faults_are_bounded_and_never_contain_exception_text():
    raw, _ = program.prepare(source("return mem['hidden text'], True"))
    fault = {}
    ep = sandbox.run_candidate(Environment(), raw, seed=0, physics_only=True, diagnostics=fault)
    assert ep.outcome == "policy_error" and not ep.actions
    assert fault == {"exception": "KeyError", "line": 2}


def test_only_development_or_frozen_search_scenes():
    frozen = json.loads(splits.MANIFEST.read_text())["scenes"][sim.PEG]
    assert population.Config(sim.PEG, 5, split="search").scenes == tuple(frozen["search"])
    for scenes in [(0, 0), (-1,), (128,), tuple(range(9)), (frozen["test"][0],)]:
        with pytest.raises(ValueError):
            population.Config(sim.PEG, 1, scenes=scenes)
    with pytest.raises(ValueError):
        population.Config(sim.WARMUPS[0], 5, split="search")
    with pytest.raises(ValueError):
        population.Config(sim.PEG, 1, split="search", scenes=(0,))
    with pytest.raises(ValueError):
        population.Config(sim.TOOLHANG, 0)


def test_native_success_then_progress_and_distinct_ranked_elites():
    def row(slot, behavior, success, progress):
        return {
            "slot": slot,
            "behavior": behavior,
            "successes": success,
            "progress": progress,
            "status": "evaluated",
        }

    history = [
        row(1, "same", 0, 7200),
        row(2, "best", 1, 0),
        row(3, "same", 0, 7200),
        row(4, "low", 0, 10),
    ]
    assert population.archive(history, 4) == [2, 1, 4]
    assert population.archive(history, 2) == [2, 1]
    picks = []
    for seed in range(500):
        cfg = population.Config(sim.PEG, 7, seed=seed)
        operation, parent, _ = population.select(cfg, history)
        assert operation == "mutate"
        assert population.select(cfg, history)[1] == parent
        picks.append(parent["slot"])
    assert picks.count(2) > picks.count(1) > picks.count(4) > 0
    assert 3 not in picks


def test_arrival_ranking_is_opt_in_and_independent_of_flags():
    legacy = population.Config(sim.PEG, 5)
    assert "rank_arrivals" not in legacy.settings()
    with pytest.raises(ValueError, match="Arrival ranking"):
        population.Config(sim.PEG, 5, rank_arrivals=True)
    cfg = population.Config(
        sim.PEG,
        5,
        founders=2,
        elite_size=1,
        condition="phase",
        camera_clearance=True,
        placement_entry=True,
        rank_arrivals=True,
    )
    assert cfg.settings()["rank_arrivals"] is True

    def row(slot, progress, arrived, wins=0, flag=False):
        diag = {
            "reached": ["transport", "place"] if arrived else ["transport"],
            "clearance": {"result": "redirect" if flag else "unknown"},
            "driver_steps": {"place": 10},
        }
        return {
            "status": "evaluated",
            "slot": slot,
            "successes": wins,
            "progress": progress,
            "trials": [{"feedback": {"diagnosis": diag}}],
            "behavior": str(slot),
        }

    rows = [row(1, 900, False), row(2, 800, True), row(3, 800, True, flag=True)]
    assert population.archive(rows, 3) == [1, 2, 3]
    assert population.select(cfg, rows)[1]["slot"] == 2
    rows += [row(4, 0, False, wins=1)]
    assert population.archive(rows, 4, rank_arrivals=True) == [4, 2, 3, 1]


def test_progress_rejects_empty_closures_slip_and_occlusion(monkeypatch):
    monkeypatch.setattr(monitor, "pickup_points", lambda *_: np.array([[0, 0, 0.02]]))
    visible = False
    monkeypatch.setattr(monitor, "_held", lambda *_: visible)
    m = monitor.Monitor(sim.PEG)
    pose = np.eye(4)
    m.profile = SimpleNamespace(fk=lambda q: pose.copy())

    def observe(width, z=0.02, x=0):
        pose[:3, 3] = x, 0, z
        m(SimpleNamespace(qpos=np.array([0] * 7 + [width / 2] * 2)))

    observe(0.08)
    for _ in range(5):
        observe(0)
    assert monitor.progress(m.report()) == 200
    for _ in range(4):
        observe(0.04)
    observe(0.04, 0.10)
    assert monitor.progress(m.report()) == 400
    visible = True
    observe(0.01, 0.12)
    assert "lift" not in m.events
    for _ in range(4):
        observe(0.04)
    observe(0.04, 0.10)
    assert monitor.progress(m.report()) == 700
    observe(0.04, 0.10, 0.1)
    assert monitor.progress(m.report()) == 900
    assert monitor.progress({"events": {}, "closest_mm": None}) == 0


def public_observation():
    from evaluator.policy import Camera, Observation
    from evaluator.protocol import CAMERAS

    obs = example_obs()
    cameras = {}
    for name in CAMERAS:
        view = obs.cameras[name]
        cameras[name] = Camera(view.rgb, view.depth_m, view.intrinsic_cv, view.extrinsic_cv)
    return Observation(np.array([0.0] * 7 + [0.04, 0.04]), np.zeros(9), cameras)


class Scene(Environment):
    """Two steps of deterministic robot commands with a private success check."""

    def __init__(self):
        super().__init__(stop=2)

    def reset(self, **kwargs):
        _, info = super().reset(**kwargs)
        return public_observation(), info

    def step(self, action):
        self.success = bool(action[-1] < 0)
        _, *other = super().step(action)
        return public_observation(), *other

    def close(self):
        pass


@pytest.fixture
def local(monkeypatch):
    return mock_search(monkeypatch)


def mock_search(monkeypatch):
    calls, responses = [], []

    def complete(body):
        calls.append(body)
        return {
            "model": model.MODEL,
            "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            "choices": [
                {
                    "message": {"content": responses.pop(0), "reasoning_content": "private-trace"},
                    "finish_reason": "stop",
                }
            ],
        }

    monkeypatch.setattr(deepseek, "token", lambda: "private-token")
    monkeypatch.setattr(deepseek, "complete", complete)
    monkeypatch.setattr(sim, "make_env", lambda *_: Scene())
    monkeypatch.setattr(
        sim,
        "metadata",
        lambda *_: {"settings": {"render_backend": "gpu"}, "asset": "private-simulator-field"},
    )
    return calls, responses


def test_search_resume_repairs_accounting_replay_and_offline(tmp_path, local, monkeypatch):
    calls, responses = local
    responses.extend(
        [
            source("return not_defined, False"),
            source(),
            source("return mem['missing'], False"),
            source("return robot.gripper(robot.CLOSE), False"),
            source() + "  # new comment",
            source("return np.zeros(7), True"),
        ]
    )
    root = tmp_path / "run"
    logs.create(root, population.Config(sim.WARMUPS[0], 6, scenes=(7, 8), elite_size=2))
    partial = engine.advance(root, stop_after=2)
    assert len(calls) == 2 and partial["summary"]["elites"] == [2]
    assert partial["summary"]["charged_scenes"] == 4 and partial["summary"]["simulator_calls"] == 2
    assert "not_defined" in calls[1]["messages"][1]["content"]
    assert not (logs.folder(root, 1) / "program.py").exists()
    final = engine.advance(root)
    assert engine.advance(root) == final and len(calls) == 6
    rows = final["history"]
    assert [r["status"] for r in rows] == [
        "invalid",
        "evaluated",
        "failed",
        "evaluated",
        "duplicate",
        "evaluated",
    ]
    assert [r["operation"] for r in rows] == [
        "initialize",
        "repair",
        "mutate",
        "repair",
        "mutate",
        "repair",
    ]
    assert rows[3]["parent"] == 3 and rows[3]["successes"] == 2
    assert rows[2]["trials"][0]["feedback"]["fault"] == {"exception": "KeyError", "line": 2}
    assert "KeyError" in calls[3]["messages"][1]["content"]
    assert "Equivalent to slot 2" in calls[5]["messages"][1]["content"]
    totals = final["summary"]
    assert totals["elites"][0] == 4 and len(totals["elites"]) == 2
    assert (totals["charged_scenes"], totals["simulator_calls"], totals["steps"]) == (12, 8, 12)
    assert (totals["input_tokens"], totals["output_tokens"]) == (60, 120)
    assert (root / totals["best_program"]).is_file()
    prompts = json.dumps(calls)
    for data in ("reset_sensor_hash", "layout_hash", "state_hashes", "milestones", "private-"):
        assert data not in prompts
    assert "private-token" not in repr(final)
    assert "private-trace" not in (logs.folder(root, 1) / "response.json").read_text()
    evaluation.verify_elite(root)
    with pytest.raises(ValueError, match="recorded scene"):
        evaluation.verify_elite(root, scene=9)
    file = tmp_path / "reproduce.json"
    engine.export(root, file)
    monkeypatch.setattr(deepseek, "token", lambda: pytest.fail("offline tried to read token"))
    repeated = tmp_path / "other"
    dispatch(
        parser().parse_args(
            ["reproduce", str(file), "--output", str(repeated), "--stop-after", "3"]
        )
    )
    offline = engine.advance(repeated)
    assert offline["summary"] == totals
    assert [engine.decision(r) for r in offline["history"]] == [engine.decision(r) for r in rows]
    assert len(calls) == 6


def test_failed_after_model_response_reuses_request_and_completed_trials(
    tmp_path, local, monkeypatch
):
    calls, responses = local
    responses.append(source())
    cfg = population.Config(sim.WARMUPS[0], 1, scenes=(0, 1))
    logs.create(tmp_path / "r", cfg)
    original = sandbox.run_candidate
    started = []

    def interrupt(*args, **kwargs):
        started.append(kwargs["seed"])
        if started == [0, 1]:
            raise sandbox.SandboxUnavailable("before evaluation")
        return original(*args, **kwargs)

    monkeypatch.setattr(sandbox, "run_candidate", interrupt)
    with pytest.raises(sandbox.SandboxUnavailable):
        engine.advance(tmp_path / "r")
    resumed = engine.advance(tmp_path / "r")
    assert len(calls) == 1 and resumed["summary"]["simulator_calls"] == 2
    assert started == [0, 1, 1]


def test_interrupted_requests_are_never_sent_twice(tmp_path, local, monkeypatch):
    calls, responses = local
    root = tmp_path / "r"
    logs.create(root, population.Config(sim.WARMUPS[0], 2, scenes=(1,)))
    with monkeypatch.context() as context:
        context.setattr(model, "propose", lambda _: (_ for _ in ()).throw(TimeoutError("secret")))
        with pytest.raises(RuntimeError, match="without resending") as exc:
            engine.advance(root)
        assert "secret" not in str(exc.value)
    responses.append(source())
    state = engine.advance(root)
    assert len(calls) == 1
    assert state["summary"]["unknown_usage"] == 1 and state["summary"]["charged_scenes"] == 2
    assert state["history"][0]["status"] == "interrupted"


def test_corrupt_logs_and_conflicting_writer_stop_search(tmp_path, local):
    calls, responses = local
    root = tmp_path / "run"
    responses.extend([source(), source()])
    logs.create(root, population.Config(sim.WARMUPS[0], 2, scenes=(0,)))
    with logs.locked(root), pytest.raises(RuntimeError, match="already in use"):
        engine.advance(root)
    engine.advance(root, stop_after=1)
    (logs.folder(root, 1) / "program.py").write_text("changed")
    with pytest.raises(ValueError, match="artifacts"):
        engine.advance(root)
    assert len(calls) == 1


def test_bad_offline_data_cannot_initiate_model_calls(tmp_path, local):
    calls, _ = local
    root = tmp_path / "r"
    cfg = population.Config(sim.WARMUPS[0], 1)
    with pytest.raises(ValueError, match="one recorded response"):
        logs.create(root, cfg, [None])
    logs.create(root, cfg, [{"request": "mismatch", "generation": {}, "decision": {}}])
    with pytest.raises(ValueError, match="request mismatch"):
        engine.advance(root)
    assert not calls


def test_frame_matcher_only_accepts_small_rgb_rounding():
    obs = public_observation()
    reference = protocol.encode(obs, False)
    assert resets.compare_frames(reference, reference) == 0
    camera = obs.cameras["hand_camera"]
    channel = camera.rgb.reshape(-1)
    channel[:8] += 1
    assert resets.compare_frames(reference, protocol.encode(obs, False)) == 8
    channel[8] += 1
    with pytest.raises(ValueError, match="RGB"):
        resets.compare_frames(reference, protocol.encode(obs, False))
    channel[:9] -= 1
    channel[0] += 2
    with pytest.raises(ValueError, match="RGB"):
        resets.compare_frames(reference, protocol.encode(obs, False))
    channel[0] -= 2
    for field in (camera.depth_m, camera.intrinsic_cv, camera.extrinsic_cv, obs.qpos, obs.qvel):
        old = field.flat[0]
        field.flat[0] += 0.0001
        with pytest.raises(ValueError, match="calibration"):
            resets.compare_frames(reference, protocol.encode(obs, False))
        field.flat[0] = old


def test_identical_frame_before_launch_and_reject_physical_drift(tmp_path, local, monkeypatch):
    scene = Scene()
    env = resets.MatchedStarts(scene, tmp_path)

    def capture():
        return protocol.encode(env.reset(seed=4, options={"reconfigure": True})[0], False)

    expected = capture()
    original = scene.reset

    def rounded(**kwargs):
        obs, info = original(**kwargs)
        obs.cameras["hand_camera"].rgb[88, 158, 0] += 1
        return obs, info

    monkeypatch.setattr(scene, "reset", rounded)
    assert capture() == expected and env.capture["rounded_channels"] == 1

    def changed(**kwargs):
        obs, info = rounded(**kwargs)
        scene.state[0] += 1
        return obs, info

    monkeypatch.setattr(scene, "reset", changed)
    with pytest.raises(ValueError, match="physical reset"):
        capture()


def test_interrupted_simulation_consumes_slot_without_ranking_partial_batch(
    tmp_path, local, monkeypatch
):
    calls, responses = local
    responses.append(source())
    cfg = population.Config(sim.WARMUPS[0], 1, scenes=(0, 1))
    root = tmp_path / "run"
    logs.create(root, cfg)
    original = evaluation.evaluate

    def interrupt(env, raw, seed, **kwargs):
        if seed == 1:
            raise KeyboardInterrupt
        return original(env, raw, seed, **kwargs)

    monkeypatch.setattr(evaluation, "evaluate", interrupt)
    with pytest.raises(KeyboardInterrupt):
        engine.advance(root)
    result = engine.advance(root)
    assert len(calls) == 1 and result["summary"]["charged_scenes"] == 2
    assert result["summary"]["simulator_calls"] == 2
    assert result["history"][0]["status"] == "interrupted"
    assert len(result["history"][0]["trials"]) == 1
    assert result["summary"]["elites"] == []
    with pytest.raises(ValueError, match="No replayable"):
        evaluation.verify_elite(root)


def test_tampering_with_checkpoint_or_metadata_is_detected(tmp_path, local):
    root = tmp_path / "search"
    logs.create(root, population.Config(sim.WARMUPS[0], 1))
    state = json.loads((root / "checkpoint.json").read_text())
    state["summary"]["elites"] = [999]
    (root / "checkpoint.json").write_text(json.dumps(state))
    with pytest.raises(ValueError, match="Corrupt"):
        logs.load(root)


@pytest.mark.parametrize(
    ("name", "winner", "counts", "steps", "usage"),
    [
        ("stack", 5, [0, 0, 0, 0, 6, 6, 0, 0], 2332, (18886, 10364)),
        ("peg", 1, [0] * 6, 4800, (18448, 15480)),
    ],
)
def test_saved_search_reconstructs_requests_programs_and_ranks(name, winner, counts, steps, usage):
    transcript = logs.read(Path(__file__).parents[1] / f"benchmarks/search/{name}.json")
    config = population.Config(**transcript["config"])
    turns = transcript["turns"]
    assert len(turns) == config.slots and config.split == "development"
    rows = []
    for slot, turn in enumerate(turns, 1):
        row, generation = turn["decision"], turn["generation"]
        operation, parent, idea = population.select(config, rows)
        parent_id = parent and parent["slot"]
        assert (row["slot"], row["operation"], row["parent"]) == (slot, operation, parent_id)
        previous = turns[parent_id - 1]["generation"]["source"] if parent_id else None
        body = model.request(
            config.task, config.max_tokens, parent=parent, content=previous, instruction=idea
        )
        request = {"slot": slot, "operation": operation, "parent": parent_id, "body": body}
        assert logs.digest(request) == turn["request"]
        assert generation["model"] == body["model"] and generation["finish_reason"] == "stop"
        policy, _ = program.prepare(generation["source"])
        assert sandbox.identifier(policy) == row["policy"]
        assert row["status"] == "evaluated" and len(row["trials"]) == len(config.scenes)
        assert row["successes"] == sum(t["outcome"] == "success" for t in row["trials"])
        assert row["progress"] == sum(
            monitor.progress(t) for t in row["trials"] if t["outcome"] != "success"
        )
        trials = [{"feedback": t} for t in row["trials"]]
        rows.append({**row, "trials": trials, "diagnostic": ""})

    assert [r["successes"] for r in rows] == counts
    assert sum(t["feedback"]["steps"] for r in rows for t in r["trials"]) == steps
    assert (
        tuple(sum(t["generation"][key] for t in turns) for key in ("input_tokens", "output_tokens"))
        == usage
    )
    elites = population.archive(rows, config.elite_size)
    assert elites[0] == winner
    if name == "stack":
        assert rows[5]["policy"] != rows[4]["policy"]
        assert rows[5]["behavior"] == rows[4]["behavior"]
        assert 6 not in elites


@pytest.mark.sim
@pytest.mark.parametrize("task", population.TASKS)
def test_real_search_driver_and_monitor_in_every_simulator(task, tmp_path, monkeypatch):
    # A controlled reply keeps this integration test independent of the API.
    # StackCube uses the saved model winner. Other tasks exercise all four
    # functions through a full horizon with an open, stationary gripper.
    path = Path(__file__).parents[1] / "benchmarks/search/stack.json"
    winner = logs.read(path)["turns"][4]["generation"]
    reply = winner if task == sim.WARMUPS[0] else {**winner, "source": source()}
    monkeypatch.setattr(deepseek, "token", lambda: "unused")
    monkeypatch.setattr(model, "propose", lambda _: reply)
    root = tmp_path / "run"
    condition = "phase" if task == sim.ASSEMBLY else "clearance"
    logs.create(root, population.Config(task, 1, scenes=(3,), condition=condition))
    state = engine.advance(root)
    assert state["summary"]["elites"] == [1]
    row = state["history"][0]
    feedback = row["trials"][0]["feedback"]
    if task == sim.WARMUPS[0]:
        assert feedback["outcome"] == "success" and "carry" in feedback["events"]
        assert feedback["diagnosis"]["first"] is None
        evaluation.verify_elite(root)
    else:
        assert feedback["outcome"] == "truncated"
        assert "lift" not in feedback["events"]
        assert feedback["diagnosis"]["first"] != "place"
        if task == sim.ASSEMBLY:
            assert feedback["steps"] == 1000 and feedback["diagnosis"]["object"] == "insert"
            assert "clearance" not in feedback["diagnosis"]
        assert state["summary"]["ik_calls"] == 0


@pytest.mark.sim
def test_sensor_lift_matches_control_without_native_success():
    from contextlib import closing

    raw = (Path(__file__).parents[1] / "examples/lift_peg.py").read_bytes()
    proxy = monitor.Monitor(sim.PEG)
    with closing(sim.make_env(sim.PEG, False)) as env:
        ep = sandbox.run_candidate(env, raw, seed=17, max_steps=46, on_frame=proxy)
    assert not ep.success
    assert abs(proxy.events["lift"] - ep.milestones["lifted"]) <= 2
    assert monitor.progress(proxy.report()) == 700


@pytest.mark.sim
def test_brief_peg_grasps_in_saved_search():
    """Audit the two short contacts independently of search and prompt generation."""
    from contextlib import closing

    path = Path(__file__).parents[1] / "benchmarks/search/peg.json"
    tape = logs.read(path)
    scene = tape["config"]["scenes"].index(0)
    with closing(sim.make_env(sim.PEG, False)) as env:
        base = env.unwrapped

        def audit(obs):
            proxy(obs)
            heights.append(float(base.peg.pose.p[0, 2]))
            if proxy.tick and base.agent.is_grasping(base.peg).item():
                contacts.append(proxy.tick)

        for slot, interval, rise_mm in [(2, range(16, 22), 0.38), (4, range(21, 25), 0.05)]:
            turn = tape["turns"][slot - 1]
            raw, _ = program.prepare(turn["generation"]["source"])
            proxy = monitor.Monitor(sim.PEG)
            heights, contacts = [], []
            ep = sandbox.run_candidate(env, raw, seed=0, on_frame=audit)
            assert ep.outcome == "truncated" and "lifted" not in ep.milestones
            assert contacts == list(interval)
            rise = max(heights[t] - heights[0] for t in contacts)
            assert 1000 * rise == pytest.approx(rise_mm, abs=0.01)
            observed = {"outcome": ep.outcome, "steps": len(ep.actions), **proxy.report()}
            assert observed == turn["decision"]["trials"][scene]
