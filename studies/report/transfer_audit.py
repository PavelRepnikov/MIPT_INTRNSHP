"""Audit the fixed development panel against its original, committed search leaders."""

import argparse
import csv
import hashlib
import json
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from benchmarks import fixed_panel
from evaluator import protocol
from experiments import audit, records
from search import logs
from search.resets import MAX_ROUNDED_CHANNELS

from . import evidence, provenance, transfer, transfer_stats
from .replay import fingerprint

PUBLISHED = transfer.EXPERIMENTS / "results" / "transfer"
JOURNAL = "trials.tar.xz"


def _allowed(design):
    """Allow only the frozen programs and scenes, plus panel bookkeeping."""
    files = {Path(n) for n in ("design.json", "results.json", "timing.json")}
    for s in design["development_scenes"]:
        files.add(Path("starts") / f"{s}.bin")
    for p in design["policies"]:
        files.update(Path(p) / name for name in ("attempt.json", "missing.json"))
        files.update(Path(p) / f"{s}.json" for s in design["development_scenes"])
    return files.__contains__


def _check_design(design):
    if design != json.loads(transfer.DESIGN.read_text()):
        raise ValueError("Committed leader choices do not match the discovery archive")


def _frame(path):
    frame = path.read_bytes()
    if (
        len(frame) != 96 + protocol.frame_size(False)
        or hashlib.sha256(frame[32:]).digest() != frame[:32]
    ):
        raise ValueError(f"Corrupt public reset frame for {path.name}")
    return frame[32:96].decode("ascii"), hashlib.sha256(frame[96:]).hexdigest()


def _episode(record, frame):
    ep = record["episode"]
    raw_hash, sensor = frame
    reset = logs.digest([record["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
    capture = record["capture"]
    altered = capture["rounded_channels"]
    if (
        reset != raw_hash
        or sensor != ep["reset_sensor_hash"]
        or type(altered) is not int
        or not 0 <= altered <= MAX_ROUNDED_CHANNELS
        or (altered == 0) != (sensor == capture["raw_sensor_sha256"])
    ):
        raise ValueError("Unmatched physical or public reset")
    n = len(ep["actions"])
    if ep["limit"] != 100 or n > 100 or any(not 1 <= v <= n for v in ep["milestones"].values()):
        raise ValueError("Wrong horizon or milestone time")
    return {
        "outcome": ep["outcome"],
        "success": int(record["success"]),
        "lifted": int("lifted" in ep["milestones"]),
        "entered": int("entered" in ep["milestones"]),
        "steps": n,
        "rounded_channels": altered,
        "trace_sha256": fingerprint(record),
    }


def _rows(root, design, key, frames, resets, counts):
    path = root / key
    scenes = design["development_scenes"]
    policy = design["policies"][key]
    missing = logs.read(path / "missing.json")["scenes"] if (path / "missing.json").exists() else []
    if len(set(missing)) != len(missing) or not set(missing) <= set(scenes):
        raise ValueError("Unexpected missing assignments")
    available = [s for s in scenes if s not in missing]
    actual = {p.name for p in path.glob("*.json") if p.stem.isdigit()}
    if actual != {f"{s}.json" for s in available}:
        raise ValueError(f"Missing, extra or replaced execution for {key}")
    if logs.read(path / "attempt.json") != {"seed": scenes[-1]}:
        raise ValueError(f"Unexpected last attempt in {key}")
    checked = audit._trials(path, design["task"], policy, available, resets, counts)
    rows = []
    for scene in scenes:
        base = {"program": key, "seed": int(key.split("-")[0]), "scene": scene}
        if scene in missing:
            measurements = {
                "outcome": "missing",
                "success": None,
                "lifted": None,
                "entered": None,
                "steps": None,
                "rounded_channels": None,
                "trace_sha256": None,
            }
        else:
            record = logs.read(path / f"{scene}.json")
            measurements = _episode(record, frames[scene])
        rows.append({**base, **measurements})
    cell = {
        "policy": policy,
        "episodes": len(scenes),
        **({"missing": missing} if missing else {}),
        "solved": [t["scene"] for t in rows if t["success"]],
        "actions": sum(t["steps"] or 0 for t in rows),
        "behavior": checked["behavior"],
    }
    return rows, cell


def check(root, design):
    """Rebuild the assignment ledger and all published comparisons without physics."""
    _check_design(design)
    metadata = logs.read(root / "design.json")
    if metadata != {
        "design": design,
        "programs": design["policies"],
        "code": records.code(),
        "audit": records.file_hash(Path(transfer.__file__)),
        "panel": records.file_hash(Path(fixed_panel.__file__)),
    }:
        raise ValueError("Fixed panel implementation or identities differ")
    recorded = logs.read(root / "results.json")
    timing = logs.read(root / "timing.json")
    if (
        recorded["evidence"] != fixed_panel._evidence(root)
        or timing["running"]
        or recorded["session_s"] != timing["active_s"]
        or recorded["partial_time"] != timing["partial"]
    ):
        raise ValueError("Panel evidence or timing changed")

    counts, resets, cells, rows = Counter(), {}, {}, []
    frames = {s: _frame(root / "starts" / f"{s}.bin") for s in design["development_scenes"]}
    for key in design["policies"]:
        batch, cells[key] = _rows(root, design, key, frames, resets, counts)
        rows.extend(batch)
    rebuilt = fixed_panel._summarize(
        design, cells, lambda c: transfer.contrasts(design["roles"], c)
    )
    if rebuilt != recorded["results"] or len(rows) != design["episode_cap"]:
        raise ValueError("Trial ledger disagrees with reported panel")
    summary, leaders = transfer_stats.summarize(design, rows)
    if counts["successes"] != summary["executions"]["successes"]:
        raise ValueError("Execution total disagrees with audited evidence")
    if rebuilt["contrasts"] is not None:
        for role in transfer.ROLES:
            if rebuilt["contrasts"]["successes"][role] != summary["roles"][role]["successes"]:
                raise ValueError("Role score differs from fixed panel")
    summary.update(
        counts=dict(counts),
        timing=timing,
        evidence=recorded["evidence"],
        roundoff_cases=sum(bool(t["rounded_channels"]) for t in rows),
        archive_design=logs.digest(design),
        policy_count=len(cells),
        model_calls=0,
        examples=list(transfer_stats.examples(summary)),
    )
    return summary, leaders, rows


def _tables(folder, summary, leaders, rows):
    for name, records_ in [("leaders", leaders), ("episodes", rows)]:
        with (folder / f"{name}.csv").open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records_[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(records_)
    with (folder / "summary.json").open("x") as stream:
        json.dump(summary, stream, indent=2, allow_nan=False)
        stream.write("\n")


def _history(archive):
    """Ensure the transfer protocol and program list preceded release of the outcomes."""
    base = provenance.PROJECT
    name = archive.resolve().relative_to(base)
    commit = (
        provenance._git("log", "-1", "--diff-filter=A", "--format=%H", "--", name).decode().strip()
    )
    if not commit:
        raise ValueError(f"No publication commit in local history for {name}")
    if provenance._file(commit, name) != archive.read_bytes():
        raise ValueError("Transfer journal changed after publication")
    for path in (
        transfer.DESIGN,
        transfer.EXPERIMENTS / "TRANSFER_PLAN.md",
        Path(transfer.__file__),
    ):
        if provenance._file(commit + "^", path.relative_to(base)) != path.read_bytes():
            raise ValueError(f"{path.name} differs from its pre-publication revision")
    return commit


@contextmanager
def verified_journal(design, source=PUBLISHED, *, history=False):
    """Provide one checked copy of the raw trials and their reconstructed tables."""
    _check_design(design)
    archive = source / JOURNAL
    with tempfile.TemporaryDirectory() as work:
        temp = Path(work)
        root = temp / "journal"
        evidence.extract_archive(archive, root, _allowed(design))
        result = check(root, design)
        _tables(temp, *result)
        for name in ("episodes.csv", "leaders.csv", "summary.json"):
            if (temp / name).read_bytes() != (source / name).read_bytes():
                raise ValueError(f"Transfer summary differs at {name}")
        if history:
            _history(archive)
        yield root, *result


def verify(design, source=PUBLISHED, *, history=False):
    with verified_journal(design, source, history=history) as (_, summary, _, _):
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="action", required=True)
    pack = action.add_parser("publish", help="verify a complete panel and write to a new directory")
    pack.add_argument("panel", type=Path)
    pack.add_argument("output", type=Path)
    verify_parser = action.add_parser("verify", help="rebuild summaries from published records")
    verify_parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    design, _ = transfer.frozen()
    if args.action == "publish":
        data = check(args.panel, design)
        source = args.output
        source.mkdir(parents=True)
        _tables(source, *data)
        evidence.write_archive(args.panel, source / JOURNAL, _allowed(design))
        summary = verify(design, source)
    else:
        summary = verify(design, history=args.history)
    print(json.dumps({k: summary[k] for k in ("counts", "timing", "roles")}, indent=2))


if __name__ == "__main__":
    main()
