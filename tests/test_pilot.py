"""Contract checks for the pilot and frozen splits. No GPU or live API calls."""

import json
import sys
from pathlib import Path

import pytest

from benchmarks import audit, deepseek, generate, pilot, splits
from evaluator import __main__ as cli
from evaluator import recording, sandbox
from evaluator import simulator as sim
from evaluator.policy import hold
from evaluator.rollout import run_episode
from tests.fakes import Environment

BENCHMARKS = Path(__file__).parents[1] / "benchmarks"


def test_new_tasks_do_not_change_cli_defaults(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(cli, "evaluate", lambda args: seen.extend(args.tasks))
    monkeypatch.setattr(sys, "argv", ["evaluator", "run", "--output", str(tmp_path)])
    cli.main()
    assert seen == list(sim.WARMUPS)


@pytest.mark.parametrize("task", audit.TASKS)
def test_initial_source_and_prompt_provenance(task, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "dummy-credential")
    saved = json.loads((BENCHMARKS / "initial" / f"{task}.json").read_text())
    assert generate.request_body(task) == saved["request"]
    assert "dummy-credential" not in json.dumps(saved)
    meta = saved["generation"]
    assert meta["tokens"]["total_tokens"] == sum(
        meta["tokens"][key] for key in ("prompt_tokens", "completion_tokens")
    )
    assert sandbox.identifier(saved["source"].encode()) == meta["policy"]


def test_generation_emits_data_only_and_refuses_duplicate_request(tmp_path, monkeypatch):
    marker = tmp_path / "executed"
    source = f"open({str(marker)!r},'w').close()"
    calls = []

    def complete(body):
        calls.append(body)
        return {
            "model": "test",
            "choices": [
                {
                    "message": {
                        "content": f"```python\n{source}\n```",
                        "reasoning_content": "private-canary",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        }

    monkeypatch.setattr(generate, "_complete", complete)
    generate.generate(sim.PEG, tmp_path)
    path = tmp_path / f"{sim.PEG}.json"
    assert not marker.exists() and "private-canary" not in path.read_text()
    assert json.loads(path.read_text())["source"] == source + "\n"
    with pytest.raises(FileExistsError):
        generate.generate(sim.PEG, tmp_path)
    with pytest.raises(ValueError, match="Unknown public task"):
        generate.generate("private-canary", tmp_path)
    assert calls == [generate.request_body(sim.PEG)]


def test_client_reads_literal_key_without_echo_or_export(tmp_path, monkeypatch, capsys):
    env_file = tmp_path / ".env"
    env_file.write_text('LLM_PROVIDER=deepseek\nDEEPSEEK_API_KEY="dummy-key"\n')
    assert deepseek.token(env_file) == "dummy-key"
    env_file.write_text("DEEPSEEK_API_KEY=\n")
    with pytest.raises(ValueError, match="Set DEEPSEEK_API_KEY"):
        deepseek.token(env_file)
    assert "dummy-key" not in str(capsys.readouterr())


def test_initial_sensors_and_diagnostics_are_replay_checked(monkeypatch, tmp_path):
    env = Environment()
    meta = {"settings": sim.settings(True)}
    monkeypatch.setattr(sim, "metadata", lambda *_: meta)
    ep = run_episode(env, hold, seed=3, physics_only=True, max_steps=2)
    assert len(ep.reset_sensor_hash) == 64
    path = tmp_path / "ep.json"
    recording.save(path, ep, meta, "hold", 5)
    ep.milestones["grasped"] = 1
    with pytest.raises(ValueError, match="milestones"):
        recording.replay(env, ep, meta)
    ep.milestones.clear()
    ep.reset_sensor_hash = "inconsistent"
    with pytest.raises(ValueError, match="public sensor"):
        recording.replay(env, ep, meta)
    data = json.loads(path.read_text())
    del data["episode"]["reset_sensor_hash"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="sensor digest"):
        recording.read(path)
    # Logs produced by Step 2 and Step 3 lack these fields.
    data["schema"] = 1
    del data["episode"]["milestones"]
    path.write_text(json.dumps(data))
    recording.replay(env, *recording.read(path))


def test_assembly_loss_counts_first_transition_even_after_recovery(monkeypatch):
    states = iter([False, True, True, False, True, False])
    monkeypatch.setattr(sim, "milestones", lambda *_: {"assembled": next(states)})
    ep = run_episode(Environment(), hold, seed=3, physics_only=True, max_steps=6)
    assert ep.milestones == {"assembled": 2, "lost_assembly": 4}
    assert not ep.success


@pytest.mark.parametrize("changed", ["layout_hash", "state_hashes", "reset_sensor_hash"])
def test_pilot_rejects_unpaired_scenes(changed, tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "SEEDS", (3,))
    policies = {"random": pilot.RANDOM, "initial": pilot.RANDOM}
    task = sim.WARMUPS[0]
    meta = {"settings": sim.settings(True)}
    label = sandbox.identifier(pilot.RANDOM.read_bytes())
    for name in policies:
        run = tmp_path / name
        (run / task).mkdir(parents=True)
        ep = run_episode(Environment(), hold, seed=3, physics_only=True)
        recording.save(run / task / "3.json", ep, meta, label, 5)
        recording.write_json(
            run / "summary.json",
            {
                "policy": label,
                "worker_limits": sandbox.LIMITS,
                "seeds": [3],
                "tasks": {task: cli.summarize([ep])},
                "elapsed_s": 1,
            },
        )
    assert len(pilot.compare(tmp_path, task, policies)["resets"]) == 1
    path = tmp_path / "initial" / task / "3.json"
    data = json.loads(path.read_text())
    data["episode"][changed] = ["changed"] if changed == "state_hashes" else "changed"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unmatched"):
        pilot.compare(tmp_path, task, policies)


def test_manifests_reserve_development_and_are_pairwise_disjoint():
    manifest = json.loads(splits.MANIFEST.read_text())
    seen = set(range(splits.DEVELOPMENT_END))
    assert seen.issuperset(audit.DEVELOPMENT) and seen.issuperset(pilot.SEEDS)
    assert set(manifest["scenes"]) == set(audit.TASKS)
    assert len(set(manifest["search_rng_seeds"])) == 3
    for phases in manifest["scenes"].values():
        assert set(phases) == set(splits.SIZES)
        for phase, seeds in phases.items():
            assert len(seeds) == len(set(seeds)) == splits.SIZES[phase]
            assert not seen.intersection(seeds)
            seen.update(seeds)


def test_reference_comparison_ignores_only_timings():
    path = BENCHMARKS / "pilot.json"
    reference = json.loads(path.read_text())
    report = json.loads(path.read_text())
    policy = report[sim.PEG]["policies"]["initial"]
    policy["run_s"] += 1
    episode = policy["episodes"][0]
    episode["elapsed_s"] += 1
    episode["policy_s"] += 1
    pilot.verify_reference(report, reference)
    assert "policy_s" in episode and "run_s" in policy
    episode["actions_sha256"] = "0" * 64
    with pytest.raises(ValueError, match=sim.PEG):
        pilot.verify_reference(report, reference)
    del report[sim.PEG]
    with pytest.raises(ValueError, match="tasks"):
        pilot.verify_reference(report, reference)


def test_published_pilot_counts_digests_and_provenance():
    from collections import Counter

    report = json.loads((BENCHMARKS / "pilot.json").read_text())
    assert set(report) == set(audit.TASKS)
    for task, result in report.items():
        proposal = json.loads((BENCHMARKS / "initial" / f"{task}.json").read_text())
        policies = result["policies"]
        assert policies["random"]["policy"] == sandbox.identifier(pilot.RANDOM.read_bytes())
        assert policies["initial"]["policy"] == proposal["generation"]["policy"]
        assert result["worker_limits"] == sandbox.LIMITS
        assert [scene["seed"] for scene in result["resets"]] == list(pilot.SEEDS)
        for key in ("layout", "state", "sensors"):
            assert len({scene[key] for scene in result["resets"]}) == len(pilot.SEEDS)
        for record in policies.values():
            episodes, stats = record["episodes"], record["summary"]
            assert [ep["seed"] for ep in episodes] == list(pilot.SEEDS)
            assert stats["episodes"] == stats["distinct_layouts"] == len(episodes)
            assert stats["steps"] == sum(ep["steps"] for ep in episodes)
            assert stats["outcomes"] == Counter(ep["outcome"] for ep in episodes)
            assert stats["successes"] == stats["outcomes"].get("success", 0)
            assert stats["milestones"] == Counter(k for ep in episodes for k in ep["milestones"])
            assert all(1 <= i <= ep["steps"] for ep in episodes for i in ep["milestones"].values())
            assert all(len(ep["actions_sha256"]) == 64 for ep in episodes)
