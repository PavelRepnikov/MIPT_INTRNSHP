"""Format published counts for the autonomous section of the paper."""

import csv
import json
from collections import Counter, defaultdict

LABELS = {
    "assembly-probe": "D2 probe",
    "peg-entry": "Full program",
    "peg-patch": "Single edit",
    "peg-frames": "Pose timing",
    "peg-arrivals": "Arrival ranking",
    "peg-symmetry": "Jaw symmetry",
    "object-discovery": "Other tasks",
    "peg-mechanism": "New cohort",
    "peg-mechanism-branches": "Paired edits",
}
TASKS = {
    "ThreePieceAssembly_D2": "Assembly D2",
    "ToolHang": "ToolHang",
    "ProceduralKits-v1": "Kits",
}


def _total(rows, field):
    return sum(int(r[field]) for r in rows)


def searches(data):
    groups = defaultdict(list)
    with (data / "searches.csv").open() as stream:
        for r in csv.DictReader(stream):
            groups[r["study"], r["task"]].append(r)
    for (name, task), rows in groups.items():
        label = TASKS[task] if name == "object-discovery" else LABELS[name]
        yield [
            label,
            str(len(rows)),
            f"{_total(rows, 'executed')}/{_total(rows, 'assigned')}",
            str(_total(rows, "lifted")),
            str(_total(rows, "observer_place")),
            f"{_total(rows, 'eligible')}/{_total(rows, 'fresh')}",
            str(_total(rows, "flags")) if rows[0]["flags"] else "---",
            str(_total(rows, "search_successes")),
            f"{_total(rows, 'validation_wins')}/{_total(rows, 'validation_trials')}",
            f"{_total(rows, 'research_wins')}/{_total(rows, 'research_trials')}",
        ]


def founders(data):
    """Use the declared counterbalanced rotation and follow every parent link."""
    labels = ("Near the center", "Toward the white end", "Choose from dimensions")
    ancestors, counts = {}, [Counter() for _ in labels]
    with (data / "curves.csv").open() as stream:
        for r in csv.DictReader(stream):
            if r["study"] != "peg-mechanism":
                continue
            seed, slot = int(r["seed"]), int(r["slot"])
            if r["operation"] == "initialize":
                group = (seed + slot - 1) % len(labels)
                counts[group]["founders"] += 1
            else:
                group = ancestors[seed, int(r["parent"])]
                counts[group]["later_requests"] += 1
            ancestors[seed, slot] = group
            counts[group]["all_search_wins"] += int(r["success"])
    with (data / "episodes.csv").open() as stream:
        for r in csv.DictReader(stream):
            if r["study"] != "peg-mechanism" or r["panel"] != "search" or int(r["slot"]) > 3:
                continue
            group = ancestors[int(r["seed"]), int(r["slot"])]
            counts[group].update(
                assigned=1,
                executed=int(r["executed"]),
                lifted=int(bool(r["lifted_step"])),
                entered=int(bool(r["entered_step"])),
                founder_wins=int(r["success"]),
            )
    for label, totals in zip(labels, counts, strict=True):
        if totals["founders"] != 24 or totals["assigned"] != 192:
            raise ValueError(f"Incomplete starting panels for {label}")
        yield [
            label,
            *[
                str(totals[k])
                for k in (
                    "executed",
                    "lifted",
                    "entered",
                    "founder_wins",
                    "later_requests",
                    "all_search_wins",
                )
            ],
        ]


def costs(data):
    with (data / "costs.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    if len({r["study"] for r in rows}) != len(rows):
        raise ValueError("Duplicate autonomous cost entry")
    lookup = {r["study"]: i for i, r in enumerate(rows)}
    if set(lookup) - LABELS.keys():
        raise ValueError("Unlabeled study")
    for name in (*LABELS, "Total"):
        if name != "Total" and name not in lookup:
            continue
        items = rows if name == "Total" else [rows[lookup[name]]]
        elapsed = sum(float(r["active_s"]) for r in items)
        prefix = "$\\geq$" if any(int(r["partial_time"]) for r in items) else ""
        yield [
            LABELS.get(name, name),
            *(
                f"{_total(items, field):,}"
                for field in (
                    "requests",
                    "input_tokens",
                    "output_tokens",
                    "assigned",
                    "executed",
                    "actions",
                    "ik_calls",
                )
            ),
            prefix + f"{elapsed:,.1f}",
        ]


def paired(data):
    """Keep the success denominator separate from the complete diagnostic pairs."""
    summary = json.loads((data / "summary.json").read_text())
    metrics = json.loads((data / "approach.json").read_text())
    if summary["design_sha256"] != metrics["design_sha256"]:
        raise ValueError("Different protocols for paired outcomes and measurements")
    for group in ("flagged", "unflagged"):
        for phase in ("parent", "grasp", "place"):
            result = summary["by_prediction"][group][phase]
            replay = metrics["groups"][group][phase]
            if (
                any(result[k] != replay[k] for k in ("assigned", "executed"))
                or phase != "parent"
                and result["comparable"] != replay["complete_pairs"]
            ):
                raise ValueError("Inconsistent counts for paired replay")
            gap = replay["median_mm"]
            yield [
                group.capitalize() if phase == "parent" else "",
                {"parent": "Original", "grasp": "Grasp", "place": "Place"}[phase],
                f"{result['executed']}/{result['assigned']}",
                str(result["successes"]),
                str(result["milestones"].get("lifted", 0)),
                str(result["milestones"].get("entered", 0)),
                str(replay["complete_pairs"]),
                str(result.get("identical_actions", "---")),
                f"{gap:.2f}" if gap is not None else "---",
                str(replay["camera_contact"]),
                str(replay["finger_contact"]),
            ]


def distances(data):
    """Compare every edited program to its parent on the same recorded scene."""
    with (data / "parents.csv").open() as stream:
        parents = [r for r in csv.DictReader(stream) if r["parent"]]
    with (data / "trials.csv").open() as stream:
        trials = list(csv.DictReader(stream))
    replay = json.loads((data / "approach.json").read_text())
    mm = {
        (r["job"], str(r["index"]), str(r["scene"])): r["nearest_mm"]
        for r in replay["observations"]
    }
    counts = defaultdict(Counter)
    for t in trials:
        if t["phase"] == "parent":
            continue
        job, choice, scene = t["job"], t["index"], t["scene"]
        result = "unavailable"
        if t["identical_actions"] != "":
            delta = mm[job, choice, scene] - mm[job, "0", scene]
            result = "closer" if delta < 0 else "farther" if delta > 0 else "unchanged"
        counts[job, t["phase"]][result] += 1
    labels = {"True": "flagged", "False": "unflagged"}
    rows = []
    for p in sorted(parents, key=lambda p: (p["flagged"] != "True", p["job"])):
        row = {
            "seed": p["job"].split("/")[1],
            "group": labels[p["flagged"]],
            "votes": f"{p['votes']}/{p['failures']}",
        }
        for phase in ("grasp", "place"):
            c = counts[p["job"], phase]
            if sum(c.values()) != int(p[f"{phase}_assigned"]):
                raise ValueError("Missing assignment for parent")
            row[phase] = c
        rows.append(row)
    for group in labels.values():
        for phase in ("grasp", "place"):
            total = sum((r[phase] for r in rows if r["group"] == group), Counter())
            expected = replay["groups"][group][phase]
            if sum(total.values()) != expected["assigned"] or any(
                total[k] != expected[k] for k in ("closer", "unchanged", "farther")
            ):
                raise ValueError("Per-parent distances differ from the measured totals")
    return rows


def native(data):
    """Report assigned native success counts and the mean within-parent contrast."""
    summary = json.loads((data / "summary.json").read_text())
    for group in ("flagged", "unflagged"):
        rates = summary["by_prediction"][group]
        estimate = summary["estimates"][group]
        values = []
        for phase in ("parent", "grasp", "place"):
            row = rates[phase]
            if abs(row["successes"] / row["assigned"] - estimate[phase]) > 1e-12:
                raise ValueError(f"Different weighting across parents in {group}")
            values.append(f"{row['successes']}/{row['assigned']}")
        difference = estimate["difference"]["mean"] * 100
        yield [
            group.capitalize(),
            str(estimate["n"]),
            *values,
            f"${difference:+.2f}$" if difference else "$0.00$",
        ]
