"""Audit the published live searches and paired edits offline from their source journals."""

import argparse
import csv
import json
import tempfile
from collections import Counter
from pathlib import Path

from experiments import branches, dashboard
from search import logs

from . import (
    approach,
    assembly,
    assembly_view,
    discovery,
    evidence,
    grips,
    insertions,
    mechanism,
    paired_view,
    provenance,
    recheck,
    replay_searches,
    transfer,
    transfer_audit,
    transfer_motion,
    transfer_replay,
    transfer_view,
)

EXPERIMENTS = provenance.PROJECT / "experiments"
DATA = EXPERIMENTS / "results" / "discovery"
PEG_PILOTS = ("peg-entry", "peg-patch", "peg-frames", "peg-arrivals", "peg-symmetry")
PILOTS = (*PEG_PILOTS, "object-discovery")
COHORT = "peg-mechanism"
BRANCHES = "peg-paired"


def _csv(path, rows):
    """Match every published field including blank entries and all zero-yield rows."""
    expected = [{k: "" if v is None else str(v) for k, v in r.items()} for r in rows]
    with path.open(newline="") as stream:
        actual = csv.DictReader(stream)
        if actual.fieldnames != list(rows[0]) or list(actual) != expected:
            raise ValueError(f"{path.name} differs from original journals")


def _same(generated, published):
    if generated.read_bytes() != published.read_bytes():
        raise ValueError(f"{published.name} differs from original journals")


def _cohort_check(folders, pilot, cohort):
    """The search procedure must match the pilot even though the seeds and replies change."""
    original, sample = (logs.read(folders[s] / "manifest.json") for s in ("peg-symmetry", COHORT))
    for key in ("search", "dependencies", "splits"):
        if original["code"][key] != sample["code"][key]:
            raise ValueError(f"Cohort {key} differs from pilot")
    spec = sample["spec"]
    for k in ("slots", "founders", "elite_size", "checkpoints", "tasks", "max_prompt_bytes"):
        if spec[k] != original["spec"][k]:
            raise ValueError(f"Cohort changed {k}")
    if sample["model"] != original["model"] or spec["methods"] != ["phase"]:
        raise ValueError("Cohort model or condition changed")
    if set(spec["seeds"]) & set(original["spec"]["seeds"]):
        raise ValueError("The collection reused a pilot seed")
    if min(pilot["first"][k] for k in ("unique_flagged", "unique_unflagged")) < 1:
        raise ValueError("Feasibility criterion was not met")
    projection = discovery.project(pilot["rows"], len(cohort["rows"]))
    if (
        projection["two_each"] < 0.9
        or discovery.project(pilot["rows"], len(cohort["rows"]) - 3)["two_each"] >= 0.9
    ):
        raise ValueError("Cohort size differs from the predeclared forecast")
    return projection


def _paired(folders, output, history):
    spec = EXPERIMENTS / "designs/paired-mechanism.json"
    receipt = DATA / "peg-paired-predictions.json"
    publication = DATA / "paired"
    summary, parents, trials = mechanism.verify(
        folders[COHORT], folders[BRANCHES], branches.read(spec), receipt
    )
    if history:
        provenance.check_order(spec, receipt, DATA / "peg-paired.tar.xz")
    mechanism._export(output, summary, parents, trials, root=folders[BRANCHES])
    metrics = approach.verify(publication / "approach.json", summary, trials)
    positions = DATA / "grips"
    points = logs.read(positions / "positions.json")["points"]
    counts = grips.verify(positions, folders[BRANCHES], trials, metrics, points)
    paired_view.render(
        output / "index.html",
        summary,
        parents,
        trials,
        metrics,
        mechanism.review(folders[BRANCHES]),
        lifts=points,
    )
    for path in output.iterdir():
        _same(path, publication / path.name)
    return {
        "design_sha256": summary["design_sha256"],
        "combined": summary["combined"],
        "estimates": summary["estimates"],
        "diagnostics": metrics["groups"],
        "lift_tables": counts,
    }


def verify(*, history=False):
    """Read each archive into a new directory. No stored program is imported or run."""
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        roots = work / "journals"
        archives = {p.name.removesuffix(".tar.xz"): p for p in sorted(DATA.glob("*.tar.xz"))}
        expected = {"assembly-probe", *PILOTS, COHORT, BRANCHES}
        if missing := expected - archives.keys():
            raise ValueError(f"Missing discovery journals {sorted(missing)}")
        if extra := archives.keys() - expected:
            raise ValueError(f"Unexpected discovery journals {sorted(extra)}")
        output = {"studies": {}}
        receipt = DATA / "search-replays.json"
        replays = logs.read(receipt)["studies"]
        if set(replays) != archives.keys() - {BRANCHES}:
            raise ValueError("Search replay receipts and journals cover different studies")
        costs, curves, rows, episodes = [], [], [], []
        origins = Counter()
        folders = {}
        for name, archive in archives.items():
            root = folders[name] = roots / name
            checked = evidence.unpack(archive, root)
            cost = evidence._cost(root, checked)
            costs.append(cost)
            if name == BRANCHES:
                continue
            manifest = logs.read(root / "manifest.json")
            declared = EXPERIMENTS / "configs" / f"{name}.json"
            if cost["study"] != name or manifest["spec"] != json.loads(declared.read_text()):
                raise ValueError(f"Different planned settings for {name}")
            counts = provenance.proposals(root, manifest)
            if counts["requests"] != cost["requests"]:
                raise ValueError(f"Model usage differs for {name}")
            if history:
                provenance.verify_version(manifest)
            verified = replay_searches.verify(root, replays[name])
            if any(checked["verified"][k] != v for k, v in verified.items()):
                raise ValueError(f"Replay coverage differs for {name}")
            origins.update(counts)
            output["studies"][name] = {
                "revision": manifest["git"]["commit"],
                "replayable": checked["replayable"],
                "origins": counts,
                "verified": checked["verified"],
            }
        _csv(DATA / "costs.csv", costs)
        page = work / "searches.html"
        dashboard.render(roots, page)
        _same(page, DATA / page.name)
        by_name = {}
        for name in (*PILOTS, COHORT):
            result = by_name[name] = discovery.study(
                folders[name], curves=curves, episodes=episodes
            )
            rows.extend(result["rows"])
            output["studies"][name]["opportunities"] = {
                task: {k: group[k] for k in ("decisions", "first", "search_progress")}
                for task, group in result.get("tasks", {result.get("task"): result}).items()
            }
        _csv(DATA / "searches.csv", rows)
        _csv(DATA / "curves.csv", curves)
        _csv(DATA / "episodes.csv", episodes)
        _csv(DATA / "repairs.csv", discovery.repair_chains(curves, episodes))
        output["assembly"] = assembly.verify(folders["object-discovery"], DATA / "assembly-fit.csv")
        if assembly_view.page(DATA) != (DATA / "assembly.html").read_text():
            raise ValueError("D2 viewer differs from the measurements or recordings")
        output["recheck"] = recheck.check_prefix(
            folders["peg-symmetry"], DATA / "peg-symmetry-recheck.json"
        )
        output["costs"] = {
            k: round(sum(row[k] for row in costs), 3) for k in costs[0] if k != "study"
        }
        output["search_origins"] = dict(origins)
        output["replays"] = replay_searches._totals([r["totals"] for r in replays.values()])
        output["forecast"] = _cohort_check(folders, by_name["peg-symmetry"], by_name[COHORT])
        output["cohort_founders"] = provenance.cohort_origins(
            [folders[n] for n in PILOTS], folders["peg-symmetry"], folders[COHORT]
        )
        output["insertions"] = insertions.verify(folders[COHORT], DATA / "insertions")
        output["paired"] = _paired(folders, work / "paired", history)
        design, programs = transfer.prepare(folders[COHORT])
        extra = transfer_audit.PUBLISHED
        with transfer_audit.verified_journal(design, extra, history=history) as (
            root,
            summary,
            _,
            transfer_rows,
        ):
            _csv(extra / "motion.csv", list(transfer_motion.pairs(root, design, programs)))
            replay_counts = transfer_replay.verify(
                summary, transfer_rows, logs.read(extra / "checks.json")
            )
        if transfer_view.page(extra, design, programs) != (extra / "index.html").read_text():
            raise ValueError("Transfer viewer differs from the original leaders or records")
        output["supplement"] = {
            "roles": summary["roles"],
            "executions": summary["executions"],
            "replay": replay_counts,
        }
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="also check local Git history")
    args = parser.parse_args()
    print(json.dumps(verify(history=args.history), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
