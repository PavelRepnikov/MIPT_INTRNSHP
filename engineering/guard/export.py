"""Create compact, independently scoreable records directly from published journals."""

import argparse
import json
import lzma
import tempfile
from pathlib import Path

from evaluator import simulator as sim
from experiments import records
from recovery import panels
from recovery.confirmation.export import observation
from recovery.transfer.export import table
from report.diagnostics import _json
from search import logs, program

from . import branch, check
from .analysis import EVENTS
from .case import design as case
from .evidence import STUDIES
from .observations import Study
from .scoring import require


def span(parent):
    phase = program.validate(program.definitions(parent).decode()).phases["perceive"]
    return [phase["start"], phase["end"]]


def sources(study):
    """Provide the original bytes and exact definition inserted at the original span."""
    if study.design is case:
        table = {r: s.program.read_bytes() for r, s in study.deployed(study.groups[0]).items()}
        source = program.validate(program.definitions(table["open"]).decode())
        return {
            "span": span(table["parent"]),
            "definition": branch.definition(source).decode(),
            "sources": {k: v.decode() for k, v in table.items()},
        }
    parents = {
        str(s): study.series("parents", s, "parent").program.read_bytes()
        for s in study.data["parents"]["selected"]
    }
    out = {"spans": {k: span(v) for k, v in parents.items()}, "records": []}
    for call in study.data["repairs"]["calls"]:
        s = call["slot"]
        name = f"{call['arm']}{call['round']}"
        folder = study.series("repairs", s, name).folder
        request, response = [logs.read(folder / (x + ".json")) for x in ("request", "response")]
        part = None
        if call["status"] == "accepted":
            amended = branch.proposal(parents[str(s)], response["generation"]["source"])
            part = branch.definition(amended).decode()
        out["records"].append({"request": request, "response": response, "definition": part})
    return out


def series(study, stage):
    """Read each physical job once. The parent precedes its alternatives for prefix checks."""
    if stage == "test":
        for g in study.groups:
            current = study.deployed(g)
            jobs = {s.arm: s for s in (current["parent"], *current.values())}
            yield from jobs.values()
    else:
        for slot, name in study.order(stage):
            yield study.series(stage, slot, name)


def episodes(study, stage, frames, lengths):
    for batch in series(study, stage):
        slot = batch.slot
        first = (
            next(g for g in study.groups if g["slot"] == slot)["entries"]["parent"] == batch.policy
            if stage == "test"
            else stage == "parents"
        )
        for i, (_, seed, value, packet) in enumerate(batch.trials(), 1):
            ident = slot, seed
            ep = packet["episode"] if packet else {}
            if first:
                lengths[ident] = len(ep["actions"]) if packet else None
            if packet:
                a = frames[seed]
                require(
                    a["sensor"] == ep["reset_sensor_hash"]
                    and a["reset"]
                    == logs.digest([packet["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
                    and packet["simulator"] == study.identity["simulators"][sim.PEG],
                    "public reset and physical state",
                )
            row = observation(batch.arm, batch.policy, i, seed, value, packet, lengths[ident])
            capture = packet["capture"] if packet else {}
            yield {
                "slot": slot,
                **row,
                "state": ep["state_hashes"][0] if packet else None,
                "rounded": capture.get("rounded_channels"),
                "raw_sensor": capture.get("raw_sensor_sha256"),
                "elapsed_s": ep.get("elapsed_s"),
                "policy_s": ep.get("policy_s"),
                **{k: ep.get("milestones", {}).get(k) for k in EVENTS},
            }


def frames(study):
    if study.design is not case:
        for row in study.data["survey"]["measurements"]:
            s = row["seed"]
            record = panels.frame(study.root / "survey" / sim.PEG / "starts" / f"{s}.bin")
            require(all(record[k] == row[k] for k in record), "recovered challenge frame")
            yield {"panel": "survey", "scene": s, **record}
    for s, layout in zip(study.scenes, study.data["test"]["layouts"], strict=True):
        if not layout:
            continue
        record = panels.frame(study.root / "test" / sim.PEG / "starts" / f"{s}.bin")
        yield {"panel": "test", "scene": s, **record}


def derive(study, out, *, intervals=True):
    with lzma.open(out / "sources.json.xz", "xt", preset=3) as file:
        json.dump(sources(study), file, separators=(",", ":"), allow_nan=False)
    initial = {f["scene"]: f for f in frames(study)}
    table(
        out / "frames.csv.xz",
        (
            {k: v for k, v in f.items() if k != "available"}
            | {k: int(v) for k, v in f["available"].items()}
            for f in initial.values()
        ),
    )
    lengths = {}
    for stage in study.design.STAGES:
        if stage != "survey":
            table(out / f"{stage}.csv.xz", episodes(study, stage, initial, lengths))
    result = check.derive(
        study.design.HERE, out, intervals=intervals, demo_root=study.root if study.demo else None
    )
    _json(out / "summary.json", result)
    return result


def build(study, *, verify=False, output=None):
    target = output or (study.design.HERE / "results")
    require(not study.demo or target.resolve().is_relative_to(study.root.resolve()), "demo output")
    if not verify and (target.exists() or target.is_symlink()):
        raise FileExistsError("Use a new directory")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        result = derive(study, folder)
        if verify:

            def files(path):
                return {f.name: records.file_hash(f) for f in path.iterdir()}

            require(files(folder) == files(target), "journal to table verification")
        else:
            folder.rename(target)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=STUDIES)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--rehearsal", type=Path)
    args = parser.parse_args()
    study = Study(STUDIES[args.study], demo_root=args.rehearsal)
    result = build(
        study, verify=args.verify, output=(args.rehearsal / "results" if args.rehearsal else None)
    )
    print(
        "Verified" if args.verify else "Exported",
        result["study"],
        result["work"]["test"]["observed"],
        "assessment runs",
    )


if __name__ == "__main__":
    main()
