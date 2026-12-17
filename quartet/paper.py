"""Rebuild the four-search replication supplement from the portable evidence."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from report import build
from wrist.figures import save

from . import check, diagnose, figures, protocol, recount

EPOCH = "1797484177"  # registration time
HERE = protocol.HERE
NAMES = (
    ("rule", "Founder rule"),
    ("matched", "Same count"),
    ("fresh", "Always fresh"),
    ("wrist", "Always edit"),
)


def table(name, rows):
    return build._command(name, [[str(v) for v in row] for row in rows])


def number(x):
    return f"{x:,.0f}"


def pct(x):
    return f"{x:.2f}"


def signed(x):
    return f"{x:+.2f}" if abs(x) >= 0.005 else "0.00"


def interval(bounds):
    return r"$[" + ", ".join(signed(x) for x in bounds) + r"]$" if bounds else "---"


def methods(data):
    main, other = [], []
    for key, label in NAMES:
        m = data["methods"][key]
        selected = m["deployed"]
        cost = data["cost_per_quartet"][key]
        main.append(
            [
                label,
                pct(m["rate_percent"]),
                pct(selected["zero_percent"]),
                pct(selected["at_least_five_percent"]),
                selected["median_wins"],
            ]
        )
        other.append(
            [
                label,
                pct(m["single_percent"]),
                pct(m["rate_percent"]),
                pct(m["hindsight_percent"]),
                pct(m["any_candidate"]["at_least_one_percent"]),
                pct(selected["at_least_one_percent"]),
                number(cost["input"]),
                number(cost["output"]),
            ]
        )
    return table("MethodRows", main) + table("DecisionRows", other)


def sensitivity(data):
    tests = data["contrasts"]
    pairs = (
        ("Matched", tests["primary"]),
        ("Fresh", tests["secondary"]),
        ("Matched, E view", tests["other_primary"]),
        ("Fresh, E view", tests["other_secondary"]),
        ("Tie check", data["tiebreak"]["contrast"]),
    )
    rows = []
    for label, t in pairs:
        signs = "/".join(str(t[k]) for k in ("positive", "zero", "negative"))
        rows.append(
            [
                label,
                "$" + signed(t["effect_pp"]) + "$",
                signs,
                interval(t["student_95_pp"]),
                interval(t["bootstrap_95_pp"]),
                interval(t["crossed_95_pp"]),
            ]
        )
    return table("ContrastRows", rows) + table(
        "OmitRows",
        [
            [
                label,
                *[
                    interval(t[k])
                    for k in (
                        "one_group_range_pp",
                        "two_group_range_pp",
                        "one_layout_range_pp",
                        "interruption_bounds_pp",
                        "hoeffding_95_pp",
                    )
                ],
            ]
            for label, t in pairs[:2]
        ],
    )


def resources(data, replay):
    rows = []
    for k, label in (("search", "Search"), ("validation", "Validation"), ("test", "Assessment")):
        s = data["stages"][k]
        r = replay["stages"][k]
        rows.append(
            [
                label,
                number(data["usage"][k]),
                number(s["counts"]["episodes"]),
                number(s["counts"]["actions"]),
                pct(s["timing"]["active_s"] / 3600),
                number(r["executions_completed"]),
                number(r["classifications"].get("exact", 0)),
                r["native_changed"],
            ]
        )
    return table("CostRows", rows)


def values(data, replay, diagnostics):
    a, b = (data["contrasts"][k] for k in ("primary", "secondary"))
    usage = data["usage"]
    variables = {
        "RuleRate": pct(data["methods"]["rule"]["rate_percent"]),
        "MatchedRate": pct(data["methods"]["matched"]["rate_percent"]),
        "FreshRate": pct(data["methods"]["fresh"]["rate_percent"]),
        "PrimaryDelta": "$" + signed(a["effect_pp"]) + "$",
        "SecondaryDelta": "$" + signed(b["effect_pp"]) + "$",
        "PrimaryCI": interval(a["student_95_pp"]),
        "SecondaryCI": interval(b["student_95_pp"]),
        "CallsMade": number(usage["live_requests"]),
        "EditedCount": str(data["edited"]),
        "InputTokens": number(usage["live_input"]),
        "OutputTokens": number(usage["live_output"]),
        "CountEpisodes": number(usage["episodes"]),
        "HoursUsed": pct(usage["active_s"] / 3600),
        "BeforeChoice": "$" + signed(a["before_selection_pp"]) + "$",
        "AfterChoice": "$" + signed(a["selection_change_pp"]) + "$",
        "Combos": number(data["allocation_distribution"]["combinations"]),
        "AsGood": pct(100 * data["allocation_distribution"]["tie_or_beat_fraction"]),
        "ClipCount": number(diagnostics["paid"]["cutoffs"]),
        "ClipTokens": number(diagnostics["paid"]["truncated_output"]),
        "ReplayCount": number(replay["reruns"]["executions_completed"]),
        "ObservationCount": number(replay["calibration"]["all"]["episodes"]),
    }
    text = "".join("\\newcommand{\\" + k + "}{" + v + "}\n" for k, v in variables.items())
    return text + methods(data) + sensitivity(data) + resources(data, replay)


def worked_example(tables):
    # Group 3 made the largest contribution to the primary difference.
    jobs = {(x["rep"], x["arm"]): x for x in tables["runs"]}
    records = []
    for r in tables["choices"]:
        if int(r["group"]) == 3:
            pair = {a: jobs[r["rep"], a] for a in ("wrist", "fresh")}
            chosen = pair[r["choice"]]
            records.append(
                {
                    "rep": r["rep"],
                    "counts": [r[f"wrist_{j}"] for j in (1, 2, 3)],
                    "branch": "W" if r["choice"] == "wrist" else "E",
                    "W": pair["wrist"]["score"],
                    "E": pair["fresh"]["score"],
                    "wins": chosen["wins"],
                    "deployed": bool(
                        next(
                            int(w["deployed"])
                            for w in tables["weights"]
                            if w["method"] == "rule" and w["job"] == chosen["job"]
                        )
                    ),
                }
            )
    choices = [
        a["assignment"]
        for a in tables["assignments"]
        if int(a["group"]) == 3 and a["method"] == "matched"
    ]
    return records, choices


def materials(root, folder):
    check.check(root)
    tables, stats, _ = recount.load(root / "results")
    summary = json.loads((root / "replay/results/summary.json").read_text())
    if summary["reruns"]["comparisons"] != stats["usage"]["episodes"]:
        raise ValueError("Missing replay comparisons")
    reports, diag = diagnose.audit(tables, stats)
    if diag != json.loads((root / "diagnostics/summary.json").read_text()):
        raise ValueError("Different diagnostic tables")
    (folder / "values.tex").write_text(values(stats, summary, diag))
    save(
        folder,
        {
            "example": (figures.example, worked_example(tables)),
            "effects": (figures.effects, (tables["groups"], stats["contrasts"])),
            "efficiency": (figures.discovery, (reports["discovery"], stats["methods"])),
        },
    )


def compile_pdf(folder, style):
    build.install_style(folder, style)
    subprocess.run(
        ["tectonic", "--untrusted", "--keep-logs", "quartets.tex"],
        cwd=folder,
        check=True,
        env=dict(os.environ, SOURCE_DATE_EPOCH=EPOCH),
    )
    lines = (folder / "quartets.log").read_text(errors="replace").splitlines()
    for line in lines:
        if any(
            s in line
            for s in (
                "Overfull",
                "Missing character:",
                "undefined references",
                "Citation " + chr(96),
                "multiply defined",
            )
        ):
            raise ValueError(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "quartets.pdf")
    parser.add_argument("--style", type=Path, help="Local copy of the ICML 2025 archive")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        materials(HERE, folder)
        shutil.copyfile(HERE / "quartets.tex", folder / "quartets.tex")
        compile_pdf(folder, args.style)
        content = (folder / "quartets.pdf").read_bytes()
        if args.check:
            if content != args.out.read_bytes():
                raise ValueError("Rebuilt PDF differs. Check the Tectonic version and fonts.")
        else:
            with args.out.open("xb") as file:
                file.write(content)
    print(args.out)


if __name__ == "__main__":
    main()
