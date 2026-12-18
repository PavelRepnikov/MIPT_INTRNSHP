"""Verify every gain and loss of the fixed perception change using the raw records.

Post-result extract. This script uses the standard library only and never runs a policy.
"""

import argparse
import csv
import hashlib
import json
import lzma
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROLES = ("parent", "subset", "full", "other")
PACK = "trajectories.json.xz"


def require(condition, label):
    if not condition:
        raise ValueError(f"Case trajectory check failed for {label}")


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def changes(root):
    path = root / "results" / "episodes.csv.xz"
    summary = json.loads((path.parent / "summary.json").read_bytes())
    require(hashlib.sha256(path.read_bytes()).hexdigest() == summary["episodes_sha256"], "table")
    groups = {}
    with lzma.open(path, "rt", newline="") as stream:
        for row in csv.DictReader(stream):
            group = groups.setdefault(row["index"], {})
            require(row["role"] not in group, "unique role")
            group[row["role"]] = row
    selected = {}
    for i, group in groups.items():
        require(set(group) == set(ROLES), "complete roles")
        a, b = group["parent"]["outcome"], group["subset"]["outcome"]
        if "interrupted" not in (a, b) and (a == "success") != (b == "success"):
            selected[i] = group
    return selected


def extract(selected, journal):
    folder = journal / "test" / "PegInsertionSide-v1" / "0170"
    packets = {}
    for i, group in selected.items():
        packets[i] = {}
        for role, row in group.items():
            path = folder / role / f"{int(row['scene'])}.json"
            packet = json.loads(path.read_bytes())
            require(packet.pop("checksum") == digest(packet), "journal checksum")
            packets[i][role] = packet
    return packets


def common(a, b):
    """Count matching elements up to the first difference or the shorter length."""
    return next(
        (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b))
    )


def compare(group, packets):
    require(set(packets) == set(ROLES), "extract roles")
    base = packets["parent"]["episode"]
    k = len(base["actions"])
    result = {}
    for role in ROLES:
        packet, row = packets[role], group[role]
        ep, fault = packet["episode"], packet["fault"]
        actions, states = ep["actions"], ep["state_hashes"]
        require(digest(packet) == row["record"], "original record")
        require(
            ep["seed"] == int(row["scene"]) == base["seed"]
            and ep["layout_hash"] == row["layout"] == base["layout_hash"]
            and ep["reset_sensor_hash"] == row["reset"] == base["reset_sensor_hash"]
            and states[0] == base["state_hashes"][0],
            "common start",
        )
        require(
            packet["policy"] == row["policy"]
            and ep["outcome"] == row["outcome"]
            and packet["success"] is (ep["outcome"] == "success")
            and fault.get("exception", "") == row["exception"]
            and str(fault.get("line", "")) == row["line"]
            and len(states) - 1 == len(actions) == int(row["steps"])
            and digest([actions, states]) == row["motion"]
            and digest([actions[:k], states[: k + 1]]) == row["prefix"],
            "outcome and motion",
        )
        result[role] = {
            "outcome": ep["outcome"],
            "steps": len(actions),
            "commands_in_common": common(base["actions"], actions),
            "states_in_common": common(base["state_hashes"], states),
            "events": ep["milestones"],
        }
    return result


def verify(root=HERE, *, journal=None, write=False):
    selected = changes(root)
    file = root / PACK
    if write:
        require(journal is not None, "source directory")
        packets = extract(selected, journal)
    else:
        packets = json.loads(lzma.decompress(file.read_bytes()))
        if journal is not None:
            require(digest(packets) == digest(extract(selected, journal)), "raw extract")
    require(set(packets) == set(selected), "all changed starts")
    result = {i: compare(group, packets[i]) for i, group in selected.items()}
    if write:
        with lzma.open(file, "xt") as stream:
            json.dump(packets, stream, sort_keys=True, allow_nan=False)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, help="Also compare to the restored case journal")
    parser.add_argument(
        "--write", action="store_true", help="Extract a new archive from the journal"
    )
    args = parser.parse_args()
    print(json.dumps(verify(journal=args.journal, write=args.write), indent=2))
