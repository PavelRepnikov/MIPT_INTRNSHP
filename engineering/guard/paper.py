"""Build the ICML-style study and print figures from the reviewed data."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib as mpl

from report import build
from wrist.figures import STYLE

from . import check, details, exposure, figures, review, trajectory
from .scoring import require
from .sourcecheck import HERE, compressed, read

EPOCH = "1797613436"
METHODS = {
    "parent": "Original",
    "open": "Open",
    "post": "Post",
    "wrapped": "Wrapped",
    "focused": "Focused",
    "guard": "Guarded",
}


def table(rows):
    return "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows)


def paired_rows(group):
    items = []
    for role, name in METHODS.items():
        if role not in group:
            continue
        row = group[role]
        items.append(
            (
                name,
                f"{row['wins']:,}",
                rf"{100 * row['wins'] / row['assigned']:.3f}\%",
                f"{row['faults']:,}",
                row["kept"],
                row["exact_wins"],
                row["fault_to_win"],
            )
        )
    return table(items)


def interval(item):
    limits = item["crossed_95_pp"]
    if limits is None:
        return r"\mathrm{constant}"
    lo, hi = limits
    return f"[{signed(lo)}, {signed(hi)}]"


def signed(v):
    return f"{v:+.3f}" if v else "0"


def parents(study):
    out = []
    lookup = {i: v["parent"] for i, v in details.assessed(HERE)}
    tags = details.tags(HERE)
    for result in study["by_parent"]:
        i = result["slot"]
        rows = result["programs"]
        code = result["sources"]
        wins = details.opportunities([lookup[i]], tags)
        out.append(
            (
                i,
                result["family"],
                code["open"].removeprefix("open").replace("parent", "--"),
                code["focused"].removeprefix("focused").replace("parent", "--"),
                rows["parent"]["wins"],
                wins["missing"],
                rows["open"]["wins"],
                rows["focused"]["wins"],
                rows["parent"]["faults"],
                rows["open"]["faults"],
                rows["focused"]["faults"],
            )
        )
    return table(out)


def costs():
    rows = []
    for base, key, label in [
        (HERE / "case", "test", "Fixed assessment"),
        (HERE, "survey", "Survey"),
        (HERE, "parents", "Screen"),
        (HERE, "repairs", "Revisions"),
        (HERE, "test", "Main assessment"),
    ]:
        stage = json.loads((base / "results/summary.json").read_bytes())["work"][key]
        counts = (
            [f"{stage[k]:,}" for k in ("positions", "observed", "actions")]
            if key != "survey"
            else ["--"] * 3
        )
        rows.append((label, *counts, f"{stage['timing']['active_s']:,.1f}"))
    return table(rows)


def by_stratum(study):
    counts = exposure.describe()["layouts"]
    names = {
        "default": "Default only",
        "both": "Both",
        "square": "Square only",
        "neither": "Neither",
    }
    items = []
    for k, name in names.items():
        roles = study["strata"][k]
        original = roles["parent"]
        items.append(
            (
                name,
                counts[k]["layouts"],
                counts[k]["any_win_parent"],
                original["wins"],
                roles["open"]["wins"],
                roles["focused"]["wins"],
                original["faults"],
                roles["focused"]["continued"],
            )
        )
    return table(items)


def motion_rows():
    faults = json.loads((HERE / "approach/summary.json").read_bytes())["by_group"]["fault"]
    rows = []
    for k in ("parent", "open", "focused"):
        r = faults[k]
        rows.append(
            (
                METHODS[k],
                r["common"]["closer"],
                r["full"]["closer"],
                f"{r['nearest_median_mm']:.2f}",
            )
        )
    return table(rows)


def values(fixed, study):
    measures = study["estimates"]
    primary = measures["success"]["focused-open"]
    faults = measures["faults"]["focused-open"]
    left, right = study["programs"]["focused"], study["programs"]["open"]
    data = {
        "MotionTable": motion_rows(),
        "StrataRows": by_stratum(study),
        "OpenWins": right["wins"],
        "FocusedWins": left["wins"],
        "OpenErrors": right["faults"],
        "OldErrors": left["original_faults"],
        "Effect": f"{primary['effect_pp']:+.4f}",
        "PrimaryInterval": interval(primary),
        "Probability": f"{primary['randomization']['p']:.4g}",
        "FaultEffect": signed(faults["effect_pp"]),
        "FaultInterval": interval(faults),
        "Parents": parents(study),
        "FixedRows": paired_rows(fixed["programs"]),
        "CostRows": costs(),
        "Arms": table(
            [
                (
                    METHODS[k],
                    r["wins"],
                    rf"{100 * r['wins'] / r['assigned']:.3f}\%",
                    r["faults"],
                    r["exact_wins"],
                    r["fault_to_win"],
                )
                for k in METHODS
                if (r := study["programs"].get(k))
            ]
        ),
    }
    return "".join(rf"\newcommand{{\{k}}}{{%" + "\n" + str(v) + "%\n}\n" for k, v in data.items())


def traces(fixed, study):
    examples = []
    final = read(HERE / "case" / "registration.json")["slot"]
    for base, key, summary, note, name in (
        (HERE, "blocked", study, "Focused follows Original", "focused"),
        (HERE / "case", "protected", fixed, "Guarded follows Original", "guard"),
        (HERE / "case", "recovery", fixed, "Guarded follows Open", "guard"),
    ):
        ref = summary["examples"][key]
        slot, index = ref if base == HERE else (final, ref)
        title = f"{slot}   ·   Layout {index}"
        rows = {
            r["role"]: r["key"]
            for r in check.table(base / "approach/episodes.csv.xz")
            if (int(r["slot"]), int(r["index"])) == (slot, index)
        }
        require(rows[name] == rows["open" if key == "recovery" else "parent"], "matched example")
        packets = compressed(base / "approach/coordinates.json.xz")
        examples.append(
            (
                title,
                note,
                trajectory.distances(packets[rows["parent"]]),
                trajectory.distances(packets[rows["open"]]),
            )
        )
    return examples


def materials(folder):
    fixed = review.verify(HERE / "case")
    study = review.verify(HERE, intervals=True)
    review.separation()
    progress = details.verify()["main"]
    text = values(fixed, study)
    (folder / "values.tex").write_text(text)
    shutil.copyfile(HERE / "branch.tex", folder / "branch.tex")
    jobs = {
        "pipeline": (figures.pipeline, read(HERE / "pairs.json")["data"]["budget"]),
        "progress": (figures.progress, progress["curve"]),
        "contrasts": (figures.contrasts, study["estimates"]),
        "paths": (figures.paths, traces(fixed, study)),
    }
    plots = folder / "plots"
    plots.mkdir()
    with mpl.rc_context(STYLE):
        for name, (make, items) in jobs.items():
            plot = make(items)
            plot.savefig(folder / f"{name}.pdf", metadata={"CreationDate": None, "ModDate": None})
            plot.savefig(plots / f"{name}.png", dpi=225)


def compile_pdf(folder, style):
    build.install_style(folder, style)
    subprocess.run(
        ["tectonic", "--untrusted", "--keep-logs", "branch.tex"],
        cwd=folder,
        check=True,
        env=dict(os.environ, SOURCE_DATE_EPOCH=EPOCH),
    )
    for line in (folder / "branch.log").read_text(errors="replace").splitlines():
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
    parser.add_argument("--style", type=Path, help="Local copy of the ICML 2025 archive")
    parser.add_argument("--out", type=Path, default=HERE / "branch.pdf")
    parser.add_argument("--plots", type=Path, default=HERE / "plots")
    parser.add_argument("--check", action="store_true", help="Require identical published bytes")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        materials(folder)
        compile_pdf(folder, args.style)
        files = [(folder / "branch.pdf", args.out)] + [
            (s, args.plots / s.name) for s in sorted((folder / "plots").iterdir())
        ]
        if not args.check:
            require(not any(p.exists() or p.is_symlink() for _, p in files), "new report paths")
        for src, dst in files:
            if args.check:
                require(src.read_bytes() == dst.read_bytes(), "regenerated " + dst.name)
            else:
                dst.parent.mkdir(exist_ok=True, parents=True)
                with dst.open("xb") as file:
                    file.write(src.read_bytes())
    print(args.out)


if __name__ == "__main__":
    main()
