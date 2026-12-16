"""Verify the publication offline. Use --full to restore and audit the original journals."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from search import logs
from study import design, register, workflow

from . import (
    cue_plan,
    peg_figure,
    portability_plan,
    race_plan,
    rank_eval,
    refit_plan,
    route_eval,
    uptake_plan,
)

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
REG = RESULTS / "registered"
ARCHIVES = {
    RESULTS: register.ROOT,
    HERE / "ranking": rank_eval.ROOT,
    HERE / "routing": route_eval.ROOT,
    HERE / "refit": refit_plan.ROOT,
    HERE / "race": race_plan.ROOT,
    HERE / "cues": cue_plan.ROOT,
    HERE / "uptake": uptake_plan.ROOT,
    HERE / "portability": portability_plan.ROOT,
}


DEVELOPMENT = {
    "ranking": 1220,
    "routing": 2400,
    "refit": 8316,
    "race": 34200,
    "uptake": 4320,
    "cues": 1780,
    "portability": 28600,
}


PAGES = ("results", "race", "cues", "refit", "next/results")


class Navigation(HTMLParser):
    """Collect static links only. The publication checks the embedded case data separately."""

    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                if value in self.ids:
                    raise ValueError(f"Duplicate page anchor {value}")
                self.ids.add(value)
            if key in ("href", "src") and value:
                self.links.append(value)


def check_pages(root=HERE):
    """Keep local navigation intact when individual studies are republished."""
    pages = {}
    for folder in PAGES:
        path = root / folder / "index.html"
        page = Navigation()
        page.feed(path.read_text())
        page.close()
        pages[path] = page
    for path, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            item = Path(unquote(url.path))
            if url.scheme or url.netloc or item.is_absolute():
                raise ValueError(f"Expected local reference in {path}: {link}")
            target = (path.parent / item).resolve() if url.path else path
            if not target.is_relative_to(root.parent) or not target.exists():
                raise ValueError(f"Missing local target in {path}: {link}")
            if url.fragment and target in pages and unquote(url.fragment) not in pages[target].ids:
                raise ValueError(f"Missing page anchor in {path}: {link}")


def cost(name, entry, planned, requests, *, development=False):
    counts, timer, seal = entry["counts"], entry["timing"], entry["seal"]
    n, lost = counts["episodes"], counts.get("lost_attempts", 0)
    # Main journals also contain deterministic decisions and proposal receipts.
    if (
        min(n, lost, counts["actions"], requests) < 0
        or seal["count"] < n + lost
        or (development and (entry["episodes"] != n + lost or seal["count"] != n + lost))
        or seal["pending"] is not None
        or n + lost > planned
        or counts["state_hashes"] != n + counts["actions"]
        or timer["running"]
        or timer["active_s"] <= 0
    ):
        raise ValueError(f"Inconsistent budget for {name}")
    return {
        "stage": name,
        "assigned": planned,
        "unused": planned - n - lost,
        "lost": lost,
        "recorded": n,
        "commands": counts["actions"],
        "active_s": timer["active_s"],
        "partial": timer["partial"],
        "requests": requests,
    }


def budget(root=HERE):
    """Count original and supplementary assignments once, apart from replay work."""
    report = json.loads((root / "results" / "registered" / "summary.json").read_text())
    plan = design.main_plan()["budget"]
    lines = []
    for stage in workflow.STAGES:
        calls = report["usage"]["live_requests"] if stage == "search" else 0
        lines.append(cost(stage, report["stages"][stage], plan[stage], calls))
    for key, field in (
        ("assigned", "assigned"),
        ("unused", "unattempted"),
        ("lost", "lost_attempts"),
        ("recorded", "episodes"),
        ("commands", "actions"),
    ):
        if sum(row[key] for row in lines) != report["usage"][field]:
            raise ValueError(f"Main study totals disagree for {field}")
    for section, planned in DEVELOPMENT.items():
        usage = json.loads((root / section / "results" / "summary.json").read_text())["usage"]
        line = cost(section, usage, planned, usage["requests"], development=True)
        if line["requests"] or line["unused"]:
            raise ValueError("Unexpected extra request or missing development assignment")
        lines.append(line)
    return lines


def development_table(lines):
    """Report the physical work once per experiment, independently of re-used comparisons."""
    names = {
        "ranking": "Leader tie break",
        "routing": "Kit backups",
        "refit": "Selected peg programs",
        "race": "Wider validation",
        "uptake": "All peg proposals",
        "cues": "ToolHang recognition",
        "portability": "Selected programs on new starts",
    }
    supplements = [line for line in lines if line["stage"] in names]
    if [line["stage"] for line in supplements] != list(names):
        raise ValueError("Incomplete development budget")
    totals = {
        k: sum(line[k] for line in supplements)
        for k in ("assigned", "recorded", "lost", "commands", "active_s")
    }
    rows = [
        "| Development experiment | Assigned | Recorded | Lost | Recorded commands | Active hours |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in [*supplements, totals]:
        label = "**Total**"
        if row is not totals:
            key = row["stage"]
            label = f"[{names[key]}]({key}/results/summary.json)"
        rows.append(
            f"| {label} | {row['assigned']:,} | {row['recorded']:,} | {row['lost']:,} "
            f"| {row['commands']:,} | {row['active_s'] / 3600:.2f} |"
        )
    return "\n".join(rows)


def digest(file):
    if file.is_symlink() or not file.is_file():
        raise ValueError(f"Expected regular file {file}")
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def same_directory(reference, new):
    def contents(folder):
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError(f"Missing evidence directory {folder}")
        return {
            p.relative_to(folder): digest(p)
            for p in folder.rglob("*")
            if p.is_symlink() or not p.is_dir()
        }

    a, b = contents(reference), contents(new)
    changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    if not a or changed:
        raise ValueError(f"Regenerated files differ in {reference}: {changed}")


def compressed(directory, study, seals):
    """Fast transport check. The full audit also extracts, binds and checks every member."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"Missing evidence directory {directory}")
    count = size = files = 0
    expected = set()
    manifests = set()
    for stage, seal in seals.items():
        name = f"{stage}.json"
        expected.add(name)
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected regular file {path}")
        index = logs.read(path)
        if (
            index["schema"] != 1
            or index["study"] != study
            or index["stage"] != stage
            or index["seal"] != seal
            or not index["parts"]
        ):
            raise ValueError(f"Wrong stage index in {directory / name}")
        manifests.add(index["manifest"])
        for i, part in enumerate(index["parts"], 1):
            file = directory / f"{stage}-{i:03d}.tar.xz"
            if (
                file.name != part["name"]
                or digest(file) != part["sha256"]
                or file.stat().st_size != part["compressed"]
            ):
                raise ValueError(f"Archive differs at {file}")
            expected.add(file.name)
            count += 1
            size += part["compressed"]
            files += part["files"]
    if {p.name for p in directory.iterdir()} != expected or len(manifests) != 1:
        raise ValueError(f"Incomplete or mixed release in {directory}")
    print(f"{study}: {count} parts, {size:,} bytes, {files:,} indexed files", flush=True)


def check_archives():
    main = json.loads((REG / "summary.json").read_text())
    for directory, root in ARCHIVES.items():
        if directory == RESULTS:
            seals = {s: main["stages"][s]["seal"] for s in workflow.STAGES}
        else:
            report = json.loads((directory / "results" / "summary.json").read_text())
            seals = {"development": report["usage"]["seal"]}
        compressed(directory / "evidence", root.name, seals)


def run(module, *params):
    cmd = [sys.executable, "-m", module, *map(str, params)]
    env = dict(os.environ)
    env.pop("DEEPSEEK_API_KEY", None)
    env.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    print("Checking", module, flush=True)
    subprocess.run(cmd, check=True, env=env, cwd=design.PROJECT)


def restore():
    for directory, root in ARCHIVES.items():
        source = directory / "evidence"
        development = directory != RESULTS
        if root.exists():
            args = ["--stage", "development"] if development else []
            run("report.bundle", "verify", source, *args, "--against", root)
        else:
            args = ["--development"] if development else []
            run("report.bundle", "restore", source, root, *args)


def reconstruct(tmp):
    # This runs the amended workflow in audit mode, without the video option.
    run("report.diagnostics", tmp / "diagnostics", "--registered", tmp / "registered")
    for section in ("registered", "diagnostics"):
        same_directory(RESULTS / section, tmp / section)
    run("collection.verify")
    for module, section, extra in (
        (
            "bottlenecks",
            "bottlenecks",
            ["--registered", REG, "--diagnostics", RESULTS / "diagnostics"],
        ),
        ("interruptions", "interruptions", ["--registered", REG]),
        ("dispatch", "dispatch", []),
        (
            "frame_transfer",
            "frame-transfer",
            ["--registered", REG, "--diagnostics", RESULTS / "diagnostics"],
        ),
    ):
        run(f"report.{module}", tmp / section, *extra)
        same_directory(RESULTS / section, tmp / section)
    run("report.frame_check", RESULTS / "frames", "--verify")
    run("report.peg_edits", RESULTS / "mechanics", "--verify")
    run("report.tool_lifts", RESULTS / "tool-lifts", "--verify")
    run("report.peg_signal", RESULTS / "peg-signal", "--verify")
    run("report.feedback_check", "--verify", "--journal")
    run("report.cue_cases", HERE / "cues" / "videos", "--verify")
    # Panel verification includes the public search replay and both frozen choices.
    run("report.cue_eval", "panel", "--verify", "--output", HERE / "cues" / "results")
    run("report.repeatability", "overlap", tmp / "overlap", "--registered", REG)
    same_directory(RESULTS / "overlap", tmp / "overlap")
    run("report.repeatability", "verify", RESULTS / "serial", "--registered", REG)
    run("report.replica", "verify", RESULTS / "replica", "--registered", REG)
    for study, folder in (
        ("rank", "ranking"),
        ("route", "routing"),
        ("refit", "refit"),
        ("race", "race"),
        ("uptake", "uptake"),
        ("portability", "portability"),
    ):
        run(f"report.{study}_plan", "verify")
        args = ["--registered", REG] if study in ("rank", "route") else []
        run(f"report.{study}_eval", "export", *args, "--output", tmp / folder)
        same_directory(HERE / folder / "results", tmp / folder)
    for folder in ("routing", "race"):
        path = tmp / (folder + "-targets")
        run("report.target_check", folder, path)
        same_directory(HERE / folder / "targets", path)
    run("report.refit_cases", HERE / "refit" / "videos", "--verify")
    run("report.explorer", RESULTS, "--ranking", HERE / "ranking" / "results", "--verify")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full",
        action="store_true",
        help="Restore missing journals under runs/ and check each execution record",
    )
    args = parser.parse_args()
    run("study", "verify", "--history")
    run("report.check_main", REG)
    run("report.repair_chains", "--verify")
    run("report.main_videos", RESULTS / "videos", "--verify", REG)
    run("report.refit_view", "--verify")
    run("report.race_view", "--verify")
    run("report.cue_view", "--verify")
    check_archives()
    check_pages()
    peg_figure.read()
    run("report.feedback_check", "--verify")
    run("report.next_budget", "--verify")
    run("report.branch_eval", "--verify")
    lines = budget()
    for line in lines:
        print(json.dumps(line))
    if development_table(lines) not in (HERE / "README.md").read_text():
        raise ValueError("The published development cost table is out of date")
    if args.full:
        restore()
        with tempfile.TemporaryDirectory() as work:
            reconstruct(Path(work))
        print("Full offline journal, table, replay receipt and viewer audit passed.")
    else:
        print("Statistical, video, peg comparison and compressed file checks passed.")
        print("Use --full to reconstruct the journals and verify all decisions.")


if __name__ == "__main__":
    main()
