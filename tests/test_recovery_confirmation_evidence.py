from types import SimpleNamespace

import pytest

from evaluator import simulator as sim
from recovery.confirmation import check, evidence, export, replay


@pytest.mark.parametrize(
    "role,offset", [("subset", "000"), ("full", "992"), ("other", "1000"), ("parent", "2040")]
)
def test_large_panel_batch_addresses(role, offset):
    name = f"test/{sim.PEG}/0170/{role}"
    assert evidence.allowed("test", name + "/panel.json")
    assert evidence.allowed("test", f"dispatch/{name}/batch-{offset}/intent.json")
    assert not evidence.allowed("test", f"dispatch/{name}/batch-3000/intent.json")
    assert not evidence.allowed("test", name + "/decision.json")
    assert not evidence.allowed("test", name.replace("0170", "0171") + "/program.py")
    assert not evidence.allowed("test", "../" + name + "/program.py")
    assert evidence.allowed("test", "manifest.json") and not evidence.allowed(
        "screen", "manifest.json"
    )


def test_continuation_requires_all_states_including_the_last_before_failure():
    def row(role, n, modified=False):
        values = list(range(n + 1))
        if modified:
            values[2] = 8
        packet = {"episode": {"actions": list(range(n)), "state_hashes": values}}
        record = export.observation(
            role, "p", 1, 14, "policy_error" if role == "parent" else "success", packet, 2
        )
        return {k: str(v) for k, v in record.items()}

    original = row("parent", 2)
    result = check.compare([original], [row("subset", 3)])
    assert result["continued"] == 1 and result["fault_to_win"] == 1
    assert check.compare([original], [row("other", 3, True)])["continued"] == 0


def test_repeated_case_pairs_exclude_gaps():
    study = SimpleNamespace(order=lambda *_: [(170, "parent"), (170, "subset")])
    data = {
        (170, "parent"): ["success", "policy_error", "interrupted"],
        (170, "subset"): ["truncated", "success", "success"],
    }
    counts = replay.estimates(study, {"test": data})["paired_outcomes"]["subset"]
    assert counts == {"paired": 2, "wins": 1, "faults": 0, "lost": 1, "converted": 1}
