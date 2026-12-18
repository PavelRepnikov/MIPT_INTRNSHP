"""Check the extract against the portable records, without a simulator or journals."""

import json
import lzma
import shutil

import pytest

from recovery.confirmation import trajectories as traces


def test_all_observed_gains_and_losses_have_exact_commands_and_states():
    changes = traces.verify()
    assert set(changes) == {"754", "1002", "1737"}
    for index, n, steps in [("754", 31, 51), ("1737", 35, 57)]:
        row = changes[index]
        assert row["parent"]["outcome"] == "policy_error"
        assert row["parent"]["steps"] == n
        assert row["subset"]["commands_in_common"] == n
        assert row["subset"]["states_in_common"] == n + 1
        assert row["subset"]["outcome"] == "success"
        assert row["subset"]["steps"] == steps
    loss = changes["1002"]
    assert loss["parent"]["outcome"] == "success"
    assert loss["subset"]["outcome"] == "truncated"
    assert loss["subset"]["commands_in_common"] == 31
    assert loss["subset"]["states_in_common"] == 32
    assert loss["subset"]["events"]["entered"] == loss["parent"]["events"]["entered"] == 44


@pytest.mark.parametrize("damage", ["drop", "extra", "missing program", "action", "state"])
def test_extract_cannot_hide_regressions_or_change_a_record(tmp_path, damage):
    shutil.copytree(traces.HERE / "results", tmp_path / "results")
    packets = json.loads(lzma.decompress((traces.HERE / traces.PACK).read_bytes()))
    if damage == "drop":
        packets.pop("1002")
    elif damage == "extra":
        packets["1003"] = packets["1002"]
    elif damage == "missing program":
        packets["1737"].pop("other")
    elif damage == "action":
        packets["754"]["subset"]["episode"]["actions"][-1][0] += 0.1
    else:
        packets["754"]["parent"]["episode"]["state_hashes"][0] = "x" * 64
    (tmp_path / traces.PACK).write_bytes(lzma.compress(json.dumps(packets).encode()))
    with pytest.raises(ValueError, match="changed starts|extract roles|original record"):
        traces.verify(tmp_path)


def test_mismatched_motion_prefix_is_rejected_separately():
    group = traces.changes(traces.HERE)["754"]
    packets = json.loads(lzma.decompress((traces.HERE / traces.PACK).read_bytes()))["754"]
    group["subset"]["prefix"] = group["subset"]["motion"]
    with pytest.raises(ValueError, match="outcome and motion"):
        traces.compare(group, packets)
