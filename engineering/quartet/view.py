"""Build the offline study explorer from the checked selection, programs and tables."""

import argparse
from pathlib import Path

from evaluator import simulator as sim
from report import standalone
from search import logs
from wrist import view as pilot

from . import check, movies, protocol, recount

TEMPLATE = protocol.HERE / "viewer.html"


def numbers(row, fields):
    return {f: int(row[f]) if row[f] else None for f in fields.split()}


def build(root=protocol.ROOT, *, rehearsal_tables=None):
    demo = rehearsal_tables is not None
    directory = rehearsal_tables or protocol.HERE / "results"
    check.check(directory if demo else protocol.HERE, demo=demo)
    flat, stats, _ = recount.load(directory)
    plan = check.rehearsal() if demo else logs.read(protocol.LOCK)["plan"]
    panels = plan["panels"][sim.PEG]
    jobs = {}
    sources = {}
    for r in flat["runs"]:
        jobs[r["job"]] = {
            **numbers(
                r,
                "rep seed slot group checkpoint score route wins first input output unknown selected_search_wins",
            ),
            "arm": r["arm"],
            "key": r["job"],
            "slots": [],
            "test": [],
            "checks": [],
            "weights": {},
        }
    for r in flat["slots"]:
        job = jobs[r["job"]]
        attached = pilot.attach_source(
            root, {**r, "added": str(bool(int(r["placement_note"])))}, sources
        )
        job["slots"].append(
            {
                **numbers(
                    r,
                    "slot anchor attempts wins arrivals measurements best_wins leader retained input output",
                ),
                **{
                    k: r[k]
                    for k in ("operation", "status", "origin", "allowed", "finish", "policy")
                },
                "observations": [],
                **attached,
            }
        )
    for job in jobs.values():
        pilot.patch(job, sources)
    for r in flat["checkpoints"]:
        jobs[r["job"]]["checks"].append(
            numbers(r, "checkpoint slot search_wins validation_wins selected")
        )
    for r in flat["episodes"]:
        job = jobs[r["job"]]
        if r["stage"] == "test":
            job["test"].append(
                [
                    r["outcome"],
                    *[
                        int(r[k]) if r[k] else None
                        for k in ("steps", "near", "grasped", "lifted", "entered")
                    ],
                ]
            )
        if r["stage"] == "search":
            job["slots"][int(r["slot"]) - 1]["observations"].append(
                [
                    r["outcome"],
                    int("1" in (r["arrival"], r["previous_arrival"])) if r["arrival"] else None,
                    r["measurement"] or None,
                    *[float(r[k]) if r[k] else None for k in ("delta_y_mm", "delta_z_mm")],
                ]
            )
    for r in flat["weights"]:
        job = jobs[r["job"]]
        job["weights"][r["method"]] = int(r["deployed"])
        if r["method"] == "rule":
            job["weights"]["tiebreak"] = int(r["tiebreak"])
    groups = []
    for i, r in enumerate(flat["groups"], 1):
        these = sorted(
            [j for j in jobs.values() if j["group"] == i], key=lambda j: (j["rep"], j["arm"])
        )
        opts = [
            {
                "label": p["assignment"],
                "winners": [int(x) - 1 for x in p["winning_positions"].split()],
            }
            for p in flat["assignments"]
            if int(p["group"]) == i and p["method"] == "matched"
        ]
        groups.append({"id": i, "jobs": these, "rule": r["assignment"], "options": opts})
    films = None if demo else movies.portable()
    if films and films["selection"] != stats["selection"]:
        raise ValueError("Films use a different assessment")
    return {
        "demo": demo,
        "panels": panels,
        "groups": groups,
        "sources": sources,
        "films": films,
        **{
            k: stats[k]
            for k in (
                "methods",
                "contrasts",
                "tiebreak",
                "cost_per_quartet",
                "usage",
                "edited",
                "different_choices",
                "different_execution_summaries",
            )
        },
    }


def page(data):
    return standalone.page(TEMPLATE.read_text(), data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=protocol.HERE / "index.html")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    html = page(data)
    if args.check:
        if args.out.read_text() != html:
            raise ValueError("Stale quartet viewer")
    else:
        with args.out.open("x") as stream:
            stream.write(html)
    print(len(data["groups"]), "groups and", len(data["sources"]), "distinct policies")


if __name__ == "__main__":
    main()
