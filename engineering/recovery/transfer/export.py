"""Export exact splice boundaries, compact trajectories and both transfer comparisons."""

import argparse
import csv
import lzma
import tempfile
from pathlib import Path

from experiments import records
from report.diagnostics import _csv, _json
from search import logs, program

from ..protocol import require
from . import check, inputs, run
from . import design as d
from .observations import Study

OUTPUT = d.HERE / "results"


def sources():
    _, recipients = inputs.load()
    return {
        "recipients": [
            {
                "definitions": program.definitions(r.controller.source).decode(),
                "phases": r.controller.phases,
            }
            for r in recipients
        ],
        "donors": {identity: code.phases for _, identity, code in run.donors().values() if code},
    }


def episodes(study, stage):
    for slot, name in study.order(stage):
        series = study.series(stage, slot, name)
        for i, (_, scene, value, item) in enumerate(series.trials(), 1):
            ep = (item or {}).get("episode", {})
            fault = (item or {}).get("fault") or {}
            yield {
                "slot": slot,
                "name": name,
                "policy": series.policy,
                "index": i,
                "scene": scene,
                "outcome": value,
                "steps": len(ep["actions"]) if item else None,
                "exception": fault.get("exception"),
                "line": fault.get("line"),
                "layout": ep.get("layout_hash"),
                "reset": ep.get("reset_sensor_hash"),
                "record": logs.digest(item) if item else None,
            }


def table(path, rows):
    with lzma.open(path, "xt", newline="", preset=3) as stream:
        writer = None
        for item in rows:
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=list(item), lineterminator="\n")
                writer.writeheader()
            writer.writerow(item)


def derive(study, out):
    _json(out / "sources.json", sources())
    for stage in d.STAGES:
        table(out / (stage + ".csv.xz"), episodes(study, stage))
    opportunities, choices, paired, summary = check.derive(out)
    _csv(out / "opportunities.csv", opportunities)
    _csv(out / "choices.csv", choices)
    _csv(out / "paired.csv", paired)
    _json(out / "summary.json", summary)
    return summary


def build(study, output=OUTPUT, *, verify=False):
    if not verify and (output.exists() or output.is_symlink()):
        raise FileExistsError("Use a new transfer table directory")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        result = derive(study, folder)
        if verify:

            def files(path):
                return {f.name: records.file_hash(f) for f in path.iterdir()}

            require(files(folder) == files(output), "transfer tables")
        else:
            folder.rename(output)
    require(check.verify(output) == result, "table verification")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = build(Study(), verify=args.verify)
    for row in result["fresh"]:
        print(row["study"], row["arm"], row["wins"], "insertions,", row["faults"], "faults")


if __name__ == "__main__":
    main()
