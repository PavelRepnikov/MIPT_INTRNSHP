"""Score immutable Step 8 leaders on the complement of the discovery layouts."""

import argparse
import json
import tempfile
from pathlib import Path

from benchmarks import fixed_panel, splits
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs, population

from . import evidence, provenance

EXPERIMENTS = provenance.PROJECT / "experiments"
ARCHIVE = EXPERIMENTS / "results" / "discovery" / "peg-mechanism.tar.xz"
DESIGN = EXPERIMENTS / "designs" / "transfer.json"
ROLES = ("founder", "selected", "final")


def layouts(spec, siblings):
    """Use every remaining development seed. Do not rank, sample or drop any by outcome."""
    panels = spec["tasks"][sim.PEG]
    seen = [s for p in ("search", "validation", "research") for s in panels[p]] + siblings
    development = set(range(splits.DEVELOPMENT_END))
    if len(set(seen)) != len(seen) or not set(seen) <= development:
        raise ValueError("Expected distinct development-only discovery layouts")
    return sorted(development - set(seen))


def _leaders(job, history, spec):
    """Use only the original archive ordering and the committed checkpoint selection."""

    def leader(at):
        eligible = population.archive(
            history[:at], spec["elite_size"], rank_arrivals=spec["tasks"][sim.PEG]["rank_arrivals"]
        )
        if not eligible:
            raise ValueError(f"No leader for {job['key']} after {at} requests")
        return eligible[0]

    for point in job["curve"]:
        if point["validation"]["slot"] != leader(point["checkpoint"]):
            raise ValueError(f"Recorded checkpoint leader changed for {job['key']}")
    chosen = leader(job["selected_at"])
    if job["research"]["slot"] != chosen:
        raise ValueError(f"Recorded selection changed for {job['key']}")
    return {"founder": leader(spec["founders"]), "selected": chosen, "final": leader(spec["slots"])}


def prepare(root):
    """Bind all three roles per search to actual generated programs, in search order."""
    manifest, result = records.results(root)
    spec = manifest["spec"]
    frozen = json.loads((EXPERIMENTS / "configs" / "peg-mechanism.json").read_text())
    if spec != frozen or not result["finished"] or manifest["code"] != records.code():
        raise ValueError("Expected the original Step 8 collection and implementation")
    if [j["seed"] for j in result["jobs"]] != spec["seeds"]:
        raise ValueError("Missing or reordered searches")
    paired = json.loads((EXPERIMENTS / "designs" / "paired-mechanism.json").read_text())
    scenes = layouts(spec, paired["scenes"])
    programs, roles = {}, []
    for job in result["jobs"]:
        folder = root / "searches" / job["key"]
        history = logs.read(folder / "checkpoint.json")["history"]
        if len(history) != spec["slots"] or job["task"] != sim.PEG:
            raise ValueError(f"Incomplete search {job['key']}")
        group = {"seed": job["seed"]}
        for role, slot in _leaders(job, history, spec).items():
            key = f"{job['seed']}-{slot}"
            row = history[slot - 1]
            source = sandbox.load_source(logs.folder(folder, slot) / "program.py")
            if row["origin"] != "live" or sandbox.identifier(source) != row["policy"]:
                raise ValueError(f"Original live source differs for {key}")
            programs[key] = source
            group[role] = key
        roles.append(group)
    policies = {k: sandbox.identifier(p) for k, p in programs.items()}
    if len(set(policies.values())) != len(programs):
        raise ValueError("Duplicate program in independent searches")
    design = {
        "collection": spec["id"],
        "evidence": result["evidence"],
        "archive_sha256": records.file_hash(ARCHIVE),
        "task": sim.PEG,
        "roles": roles,
        "policies": policies,
        "development_scenes": scenes,
        "model_calls": 0,
        "episode_cap": len(programs) * len(scenes),
    }
    return design, programs


def contrasts(roles, cells):
    """Credit each search once per role, including unchanged leaders."""
    wins = {name: sum(len(cells[g[name]]["solved"]) for g in roles) for name in ROLES}
    return {
        "successes": wins,
        "final_minus_founder": wins["final"] - wins["founder"],
        "final_minus_selected": wins["final"] - wins["selected"],
    }


def frozen():
    with tempfile.TemporaryDirectory() as work:
        root = Path(work) / "searches"
        evidence.unpack(ARCHIVE, root)
        provenance.proposals(root, logs.read(root / "manifest.json"))
        return prepare(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    freeze = modes.add_parser("freeze", help="reconstruct the schedule from the original journals")
    freeze.add_argument("output", type=Path)
    run = modes.add_parser("run", help="run the fixed panel with no provider credentials")
    run.add_argument("root", type=Path)
    run.add_argument("--resume", action="store_true")
    run.add_argument("--keep-missing", action="store_true")
    run.add_argument("--stop-after", type=int)
    args = parser.parse_args()
    design, programs = frozen()
    if args.action == "freeze":
        with args.output.open("x") as stream:
            json.dump(design, stream, indent=2, allow_nan=False)
            stream.write("\n")
        print(f"Frozen {len(programs)} programs and {design['episode_cap']} episodes")
        return
    if json.loads(DESIGN.read_text()) != design:
        raise ValueError("Program hashes, layouts or selection differ from the transfer design")
    result = fixed_panel.run(
        args.root,
        design,
        programs,
        lambda cells: contrasts(design["roles"], cells),
        implementation=__file__,
        resume=args.resume,
        keep_missing=args.keep_missing,
        stop_after=args.stop_after,
    )
    print(json.dumps({k: v for k, v in result.items() if k != "cells"}, indent=2))


if __name__ == "__main__":
    main()
