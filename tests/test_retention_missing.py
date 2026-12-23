"""Verify the second-case observer on recorded event packets and a sandboxed fixture."""

from discovery import probes, program
from retention import missing
from tests.test_discovery_program import Sensors


def test_separate_recording_does_not_change_returned_command():
    env = Sensors()
    obs, _ = env.reset(1, {"reconfigure": True})
    source = program.bind(
        """def act(obs):
    robot.fk(obs.qpos)
    robot.landmarks(obs, 'peg')
    mem['phase']='align'
    mem['hole']=None
    return [V]*7
""",
        0,
    )
    with probes.worker(env.spec.id, source + missing.OBSERVE) as proc:
        proc.observe(obs)
        proc.observe(obs)
        log = proc.finish([[0] * 7])
    status = missing.extract({"record": "x", "steps": 1}, {"record": "x", "signal": log})
    assert status["observer"] == "matched"
    assert status["camera_count"] == 1
    assert status["end_no_hole"] == 1 and not status["target_seen"]


def test_distinguish_waiting_and_recovery():
    def parse(values):
        log = {"events": [[i, 254, *v, 0] for i, v in enumerate(values)], "status": "matched"}
        return missing.extract(
            {"record": "x", "steps": len(values)}, {"record": "x", "signal": log}
        )

    data = parse([[4, 0, 1, 0, 0], [0, 1, 1, 1, 3], [1, 5, 1, 1, 0], [5, 5, 1, 1, 0]])
    assert data["redetect"] == data["recovered"] == data["insert"] == 1
    assert data["first_target"] == 1 and not data["waiting"]
    idle = parse([[0, 0, 1, 0, 2]] * 100)
    assert idle["waiting"] == idle["missing_target"] == 1 and idle["camera_count"] == 100
    assert idle["first_target"] is None
