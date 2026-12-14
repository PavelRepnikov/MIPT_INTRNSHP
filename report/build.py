"""Build the ICML-style development report with Tectonic and the published evidence."""

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from statistics import mean

from . import live

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "experiments" / "results"
STYLE = "https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip"
SHA256 = "9fe6c79d886fb20bacdbdcf53c4370d6604f5546b5f8383ae39e9d2c219e65d2"
METHODS = ("phase", "clearance", "random")
REVISED = ("clearance", "random", "adaptive")
STARTS = ("forward", "short")


def install_style(folder, archive):
    if archive:
        raw = archive.read_bytes()
    else:
        with urllib.request.urlopen(STYLE, timeout=30) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Expected the pinned ICML 2025 style archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in ("algorithm.sty", "algorithmic.sty", "fancyhdr.sty", "icml2025.sty"):
            (folder / name).write_bytes(z.read("icml2025/" + name))


def _command(name, rows):
    body = "\n".join(" & ".join(row) + r" \\" for row in rows)
    return rf"\newcommand{{\{name}}}{{%" + "\n" + body + "\n}\n"


def _counts(data, start, seeds, estimates, costs, methods):
    with (data / f"peg-{start}-runs.csv").open() as source:
        rows = list(csv.DictReader(source))
    values = {(int(r["seed"]), r["method"]): int(r["research_successes"]) for r in rows}
    keys = {(seed, method) for seed in seeds for method in methods}
    if set(values) != keys or len(rows) != len(keys):
        raise ValueError(f"Incomplete or duplicated rows for {start}")
    if any(int(r["research_episodes"]) != 8 or int(r["live_calls"]) for r in rows):
        raise ValueError(f"Unexpected scoring panel or API use in {start}")
    for method in methods:
        rates = [values[seed, method] / 8 for seed in seeds]
        if rates != estimates[method]["research_rate"]["values"]:
            raise ValueError(f"Paired scores disagree with counts for {start}/{method}")
    for column, key in (("steps", "commands"), ("ik_calls", "ik_calls")):
        if sum(int(r[column]) for r in rows) != costs[key]:
            raise ValueError(f"Costs disagree with {column} for {start}")
    return values


def _study(data, costs, prefix, methods, expected_seeds, focal, names):
    paired = json.loads((data / f"peg-{prefix}paired.json").read_text())
    seeds = paired["seeds"]
    if seeds != list(expected_seeds) or paired["method"] != focal:
        raise ValueError(f"Expected all paired {focal} comparisons")
    counts, means = {}, {}
    for start in STARTS:
        name = prefix + start
        estimates = paired["experiments"]["peg-" + name]["methods"]
        counts[start] = _counts(data, name, seeds, estimates, costs[name], methods)
        means[start] = [mean(counts[start][s, m] / 8 for s in seeds) for m in methods]
    means["mean"] = [mean(counts[g][s, m] / 8 for g in STARTS for s in seeds) for m in methods]
    overall = paired["overall"]["methods"]
    if means["mean"] != [overall[m]["research_rate"]["mean"] for m in methods]:
        raise ValueError("Summary means disagree with the paired scores")

    output = _command(
        names[0],
        [[key.title(), *[f"{100 * v:.2f}" for v in group]] for key, group in means.items()],
    )
    seed_rows = []
    for seed in seeds:
        row = [str(seed)]
        for start in STARTS:
            if start == "short":
                row.append("")
            row.extend(str(counts[start][seed, m]) for m in methods)
        seed_rows.append(row)
    return output + _command(names[1], seed_rows)


def tables(data):
    costs = json.loads((data / "peg-costs.json").read_text())
    output = _study(
        data, costs, "", METHODS, range(801, 806), "clearance", ("scoreRows", "seedRows")
    )
    output += _study(
        data,
        costs,
        "adaptive-",
        REVISED,
        range(901, 909),
        "adaptive",
        ("adaptiveRows", "adaptiveSeeds"),
    )
    groups = {
        "Three initial grids": ["attachment", "insertion", "housing"],
        "Grip by wrist refit": ["factorial"],
        "Forward": ["forward"],
        "Short": ["short"],
        "Single edits": ["edits"],
        "Verification of single edits": ["edits-verification"],
        "Adaptive, first forward run": ["adaptive-interrupted"],
        "Adaptive, forward verification": ["adaptive-forward"],
        "Adaptive, short stroke": ["adaptive-short"],
        "Opening measurement": ["reobserve"],
        "Verification of measurement": ["reobserve-verification"],
        "Lower-edge estimate": ["square"],
    }
    cost_rows = []
    for title, names in groups.items():
        items = [costs[n] for n in names]
        total = [sum(i[k] for i in items) for k in ("episodes", "commands", "active_s")]
        solves = sum(i["ik_calls"] or 0 for i in items)
        cost_rows.append(
            [
                title,
                f"{total[0]:,}",
                f"{total[1]:,}",
                f"{total[2]:,.2f}",
                "---" if items[0]["ik_calls"] is None else f"{solves:,}",
            ]
        )
    output += _command("costRows", cost_rows)
    output += _command("pairedRows", live.paired(data / "discovery" / "paired"))
    output += _command("nativeRows", live.native(data / "discovery" / "paired"))
    output += _command("autonomousRows", live.searches(data / "discovery"))
    output += _command("founderRows", live.founders(data / "discovery"))
    return output + _command("autonomousCosts", live.costs(data / "discovery"))


def build(folder, style):
    from imageio_ffmpeg import get_ffmpeg_exe

    from study.plots import planning

    from .figures import draw

    os.environ["SOURCE_DATE_EPOCH"] = "1797206400"
    install_style(folder, style)
    shutil.copyfile(HERE / "study.tex", folder / "study.tex")
    (folder / "numbers.tex").write_text(tables(DATA))
    videos = {
        "fixed-96": "peg-housing-fixed-96",
        "housing-96": "peg-housing-housing-96",
        "housing-97": "peg-housing-housing-97",
        "square-original-20": "peg-square-original-20",
        "square-retry-20": "peg-square-retry-20",
    }
    for label, name in videos.items():
        # These are the last recorded frames from the verified replays.
        video = DATA / f"{name}.mp4"
        subprocess.run(
            [
                get_ffmpeg_exe(),
                "-loglevel",
                "error",
                "-sseof",
                "-0.1",
                "-i",
                video,
                "-update",
                "1",
                folder / f"{label}.png",
            ],
            check=True,
        )
    draw(DATA, folder)
    with (HERE.parent / "study/planning/power.csv").open(newline="") as stream:
        planning(list(csv.DictReader(stream)), folder / "power.pdf")
    subprocess.run(["tectonic", "--untrusted", "--keep-logs", "study.tex"], cwd=folder, check=True)
    for line in (folder / "study.log").read_text(errors="replace").splitlines():
        if any(s in line for s in ("Overfull", "Missing character:", "undefined references")):
            raise ValueError(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", type=Path, help="Local copy of the ICML 2025 zip")
    parser.add_argument("--output", type=Path, default=HERE / "development.pdf")
    args = parser.parse_args()
    if not shutil.which("tectonic"):
        parser.error("Install Tectonic and put it on PATH. See report/README.md.")
    if args.output.suffix.lower() != ".pdf":
        parser.error("Use a .pdf output path")
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        build(folder, args.style)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(folder / "study.pdf", args.output)
    print(args.output)


if __name__ == "__main__":
    main()
