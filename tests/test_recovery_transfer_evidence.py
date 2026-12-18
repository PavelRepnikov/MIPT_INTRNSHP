import pytest

from evaluator import simulator as sim
from recovery.subsets import evidence as previous
from recovery.transfer import evidence


@pytest.mark.parametrize(
    "stage,role", [("screen", "policy000"), ("screen", "policy768"), ("test", "policy04")]
)
def test_execution_and_dispatch_paths(stage, role):
    key = f"{stage}/{sim.PEG}/0001/{role}"
    assert evidence.allowed(stage, key + "/program.py")
    assert evidence.allowed(stage, f"dispatch/{key}/batch-504/intent.json")
    assert evidence.allowed(stage, f"{stage}/{sim.PEG}/starts/123.bin")
    if stage == "screen":
        assert not previous.allowed(stage, key + "/program.py")
    assert not evidence.allowed(stage, "../" + key + "/program.py")
    assert not evidence.allowed(stage, key.replace("/0001/", "/0003/") + "/program.py")


@pytest.mark.parametrize(
    "stage,role",
    [
        ("screen", "context14"),
        ("screen", "policy769"),
        ("test", "policy05"),
        ("screen", "policy00"),
        ("test", "policy001"),
    ],
)
def test_other_roles_fail(stage, role):
    assert not evidence.allowed(stage, f"{stage}/{sim.PEG}/0002/{role}/123.json")
