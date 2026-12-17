"""Derive portable tables from the two phase experiment journals and their receipts."""

import argparse
import csv
import lzma
import tempfile
from pathlib import Path

from experiments import records
from report.diagnostics import _csv, _json
from search import logs

from .. import changes
from .. import protocol as p
from ..protocol import require
from . import check
from . import design as d
from .observations import Study

OUTPUT = d.HERE / "results"


def screen(study):
    """Keep ordered outcomes and the total frequencies of observed exception classes."""
    rows = []
    for i, (slot, name) in enumerate(study.order("screen"), 1):
        series = study.series("screen", slot, name)
        k = int(name[-2:])
        wins, errors = check.stats(series.outcomes)
        types = []
        for _, _, outcome, trial in series.trials():
            if outcome == "policy_error":
                types.append(trial.get("fault", {}).get("exception") or "unknown")
        rows.append(
            {
                "order": i,
                "slot": slot,
                "arm": name[:-2],
                "mask": k,
                "functions": check.phase(k),
                "policy": series.policy,
                "outcomes": " ".join(series.outcomes),
                "wins": wins,
                "faults": errors,
                "exceptions": " ".join(types),
            }
        )
    return rows


def episodes(study):
    for slot, name in study.order("test"):
        series = study.series("test", slot, name)
        for i, (_, scene, outcome, trial) in enumerate(series.trials(), 1):
            ep = (trial or {}).get("episode", {})
            yield {
                "slot": slot,
                "name": name,
                "index": i,
                "scene": scene,
                "policy": series.policy,
                "outcome": outcome,
                "layout": ep.get("layout_hash"),
                "reset": ep.get("reset_sensor_hash"),
                "steps": len(ep["actions"]) if trial else None,
                "arm_steps": changes.arm_steps(ep["actions"]) if trial else None,
                "motion": logs.digest([ep["actions"], ep["state_hashes"]]) if trial else None,
                "grasped": ep.get("milestones", {}).get("grasped"),
                "lifted": ep.get("milestones", {}).get("lifted"),
            }


def derive(study, out):
    _csv(out / "screen.csv", screen(study))
    with lzma.open(out / "episodes.csv.xz", "xt", newline="", preset=3) as stream:
        writer = None
        for obs in episodes(study):
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=list(obs), lineterminator="\n")
                writer.writeheader()
            writer.writerow(obs)
    choices, pairs, summary, panels, lock = check.derive(out)
    _csv(out / "choices.csv", choices)
    _csv(out / "pairs.csv", pairs)
    _json(out / "summary.json", summary)
    _json(out / "intervals.json", check.bootstrap(panels, lock, by_counts=False))
    return summary


def build(study, output=OUTPUT, *, verify=False):
    if not verify and (output.exists() or output.is_symlink()):
        raise FileExistsError("Use a new phase experiment table directory")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        result = derive(study, folder)
        if verify:

            def files(path):
                return {f.name: records.file_hash(f) for f in path.iterdir()}

            require(files(folder) == files(output), "phase tables")
        else:
            folder.rename(output)
    require(check.verify(output, intervals=True) == result, "table verification")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = build(Study(), verify=args.verify)
    for arm in p.ARMS:
        proposal = result["screen"][arm]
        print(arm, proposal["adoptions"])
        for rule in d.RULES:
            item = result["fresh"][f"{arm}_{rule}"]["parent"]["all"]
            print(
                rule, item["success"], "insertions,", item["fault"], "faults /", item["positions"]
            )


if __name__ == "__main__":
    main()
