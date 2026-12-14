"""Post hoc comparison of the generated phases and movements of frozen leaders."""

import argparse
import csv
import tempfile
from pathlib import Path

from evaluator import protocol, sandbox, vision
from evaluator.vision import peg
from search import logs, program

from . import evidence, mechanism, transfer, transfer_audit


def changes(before, after):
    """Compare syntax in the restricted parser and check byte identity outside a single edit."""
    if before == after:
        return ""
    checked = program.validate(program.definitions(after).decode(), anchor=before)
    if len(checked.changed) == 1:
        checked = program.validate(
            program.definitions(after).decode(), anchor=before, allowed=checked.changed[0]
        )
    if checked.source != after:
        raise ValueError("Unaccounted change outside the edited function")
    return " ".join(checked.changed)


def compare(a, b):
    same, first = mechanism._action_change(a, b)
    ma, mb = (t["milestones"] if t else {} for t in (a, b))
    lifted = ma.get("lifted")
    prefix = None
    if same is not None:
        common = first - 1 if first else len(a["actions"])
        if a["state_hashes"][: common + 1] != b["state_hashes"][: common + 1]:
            raise ValueError("Common commands led to different state sequences")
        if lifted and "lifted" in mb:
            prefix = int(lifted == mb["lifted"] and common >= lifted)
    return {
        "before_lift": lifted,
        "final_lift": mb.get("lifted"),
        "before_entry": ma.get("entered"),
        "final_entry": mb.get("entered"),
        "same_through_lift": prefix,
        "same_actions": same,
        "first_difference": first,
    }


def reset_fit(frame):
    """Characterize only the public camera frame before any action. No control decisions."""
    obs = protocol.decode(frame, False)
    fit = vision.landmarks(obs, "peg")
    if fit is None:
        return "missing_peg"
    if fit.get("target") is not None:
        return "initial"
    if fit.get("face") is not None:
        estimate = peg.opening(obs, fit["face"], fit["half"], square=True)
        if estimate is not None:
            return "square_only"
    return "no_opening"


def pairs(root, design, programs):
    if {k: sandbox.identifier(p) for k, p in programs.items()} != design["policies"]:
        raise ValueError("Unexpected sources for transfer comparison")
    fits = {
        s: reset_fit((root / "starts" / f"{s}.bin").read_bytes()[96:])
        for s in design["development_scenes"]
    }
    for group in design["roles"]:
        keys = {group[r] for r in transfer.ROLES}
        records = {}
        for key in keys:
            for scene in design["development_scenes"]:
                path = root / key / f"{scene}.json"
                if not path.exists():
                    continue
                record = logs.read(path)
                ep = record["episode"]
                if record["policy"] != design["policies"][key] or ep["seed"] != scene:
                    raise ValueError("Unexpected policy or layout in transfer comparison")
                records[key, scene] = ep
        for role in ("founder", "selected"):
            before, after = group[role], group["final"]
            phases = changes(programs[before], programs[after])
            for scene in design["development_scenes"]:
                a, b = (records.get((k, scene)) for k in (before, after))
                yield {
                    "seed": group["seed"],
                    "role": role,
                    "before": before,
                    "final": after,
                    "changed": phases,
                    "scene": scene,
                    "reset_fit": fits[scene],
                    "before_success": int(a["outcome"] == "success") if a else None,
                    "final_success": int(b["outcome"] == "success") if b else None,
                    **compare(a, b),
                }


def table(source, design, programs):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "journal"
        evidence.extract_archive(
            source / transfer_audit.JOURNAL, root, transfer_audit._allowed(design)
        )
        transfer_audit.check(root, design)
        return list(pairs(root, design, programs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new CSV path")
    parser.add_argument("--source", type=Path, default=transfer_audit.PUBLISHED)
    args = parser.parse_args()
    design, programs = transfer.frozen()
    rows = table(args.source, design, programs)
    with args.output.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
