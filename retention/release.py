"""Build a self-contained offline review with an optional raw evidence archive."""

import argparse
import hashlib
import subprocess
from pathlib import Path

from discovery.design import check
from discovery.release import tracked
from joint import release as package
from scripts.sync_docs import Viewer
from search import logs

from . import check as independent
from . import evidence, films, interruption, missing, paper, plan, replay, retry, view

BASE = Path("retention")
GUIDES = (
    "README",
    "ANALYSIS_RU",
    "FAMILY_RU",
    "FEEDBACK_RU",
    "INTERRUPTION_RU",
    "MISSING_RU",
    "OBSERVATIONS_RU",
    "PROTOCOL",
    "REPACK_RU",
    "REPLAY_RU",
    "REPRODUCTION",
    "RETRY_RU",
    "VARIANTS_RU",
)
# Fixed list of project sources referenced directly by this study's guides.
# Adding a link to a page or a guide cannot add an arbitrary archive member.
CONTEXT = (
    "README.md",
    "discovery/README.md",
    "intent/SIGNALS_RU.md",
    "intent/conditions.py",
    "intent/markers.py",
    "joint/grip/README.md",
    "lessons/tokens.py",
    "test_task_evolve (3).pdf",
)
PLOTS = ("pipeline", "learning", "evidence", "heldout", "differences", "angle", "placement")
MODULES = (
    "__init__",
    "__main__",
    "analysis",
    "ancestry",
    "archive",
    "check",
    "credit",
    "dataset",
    "demo",
    "evidence",
    "export",
    "exposure",
    "feedback",
    "figures",
    "films",
    "interruption",
    "messages",
    "missing",
    "paper",
    "plan",
    "release",
    "repack",
    "replay",
    "retry",
    "study",
    "transfer",
    "variation",
    "view",
    "visibility",
)
TABLES = (
    "calls",
    "changes",
    "descent",
    "direction",
    "exposure",
    "exposure_budget",
    "exposure_groups",
    "feedback",
    "feedback_groups",
    "immediate",
    "learning",
    "markers",
    "pairs",
    "programs",
    "timing",
    "totals",
    "trials",
    "variants",
    "winner_prompts",
)


def recorded():
    for item in logs.read(films.OUT / "manifest.json")["items"]:
        for suffix, key in ((".mp4", "sha256"), (".png", "still_sha256")):
            path = BASE / "movies" / (item["name"] + suffix)
            check(
                path.parent == BASE / "movies"
                and hashlib.sha256(package.member(path)).hexdigest() == item[key],
                "movie contents",
            )
            yield path


def archives():
    for phase in plan.PHASES:
        evidence.verify(phase)
        path = BASE / "evidence" / (phase + ".json")
        yield path
        for part in logs.read(plan.PROJECT / path)["parts"]:
            yield path.parent / part["name"]


def members(*, raw=False, series=False):
    index = BASE / "index.html"
    needed = Viewer(index, package.member(index).decode()).links
    assets = set(recorded())
    files = {
        index,
        *assets,
        *(BASE / (title + ".md") for title in GUIDES),
        *(BASE / (module + ".py") for module in MODULES),
        *(BASE / "plots" / (plot + ".png") for plot in PLOTS),
        *(BASE / "results" / (data + ".csv") for data in TABLES),
        *(
            BASE / "results" / (data + ".json")
            for data in ("summary", "journal", "variation", "paired_prompts", "family_prompts")
        ),
        *(BASE / "receipts" / (k + ".json") for k in (*plan.PHASES, "choices", "result")),
        *(
            BASE / "replay" / (mode + suffix)
            for mode in replay.MODES
            for suffix in (".json", ".jsonl.xz")
        ),
        *(BASE / "replay" / (tab + ".csv") for tab in ("geometry", "visibility", "policy")),
        *(
            BASE / folder / name
            for folder in ("missing", "retry", "faults")
            for name in ("counts.csv", "episodes.csv", "sample.json")
        ),
        *(BASE / "interruption" / k for k in ("summary.json", "sample.json", "combinations.csv")),
        *(
            BASE / name
            for name in (
                "retention.pdf",
                "retention.tex",
                "archive.json",
                "screen.csv",
                "registration.json",
                "movies/manifest.json",
                "missing/attempt-01.json",
                "viewer.js",
                "viewer.html.in",
                "viewer.css",
            )
        ),
        *map(Path, CONTEXT),
    }
    check(assets <= needed <= files, "only named viewer files and links to every video")
    if raw:
        files.update(archives())
    if series:
        from intent import release as earlier

        files.update(earlier.members())
    check(files <= tracked(), "publication required")
    return sorted(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, help="Verify against a restored copy before packing")
    parser.add_argument(
        "--raw", action="store_true", help="Include all original records of pilot 4"
    )
    parser.add_argument(
        "--series", action="store_true", help="Add the three preceding pilot readers"
    )
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink() or args.out.suffix != ".zip":
        parser.error("Provide an unused .zip path")
    data = paper.load()
    check(data["summary"]["primary"] == independent.verify()["primary"], "headline")
    check(view.PAGE.read_bytes() == view.render(view.collect()), "current viewer")
    if args.root:
        for module in (interruption, missing, retry):
            module.study(args.root)
        missing.study(args.root, plan.HERE / "faults", faults=True)
        films.verify(args.root)
        for mode in replay.MODES:
            replay.audit(args.root, mode)
    paths = members(raw=args.raw, series=args.series)
    check(
        not subprocess.check_output(
            ["git", "diff", "--name-only", "HEAD", "--", *paths], cwd=plan.PROJECT
        ),
        "unchanged published files",
    )
    package.write(args.out, paths)
    with args.out.open("rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest(), args.out)


if __name__ == "__main__":
    main()
