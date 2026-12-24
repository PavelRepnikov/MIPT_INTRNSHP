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

from . import cap, evidence, films, paper, plan, refits, replay, view
from . import check as independent

BASE = Path("contrast")
GUIDES = (
    "README",
    "ANALYSIS_RU",
    "DECODE_RU",
    "DISCRIMINATION_RU",
    "DELAY_RU",
    "INTERVALS_RU",
    "OBSERVATIONS_RU",
    "PREFERENCE_RU",
    "PROTOCOL",
    "REFIT_RU",
    "REPLAY_RU",
    "REPRODUCTION",
    "TELEMETRY_RU",
    "TRANSFER_RU",
)
CONTEXT = (
    "README.md",
    "test_task_evolve (3).pdf",
    "retention/__init__.py",
    "retention/check.py",
    "retention/repack.py",
    "retention/FAMILY_RU.md",
    "retention/README.md",
    "lessons/tokens.py",
    "evaluator/vision/peg.py",
)
PLOTS = ("pipeline", "learning", "exposure", "heldout", "reporting", "aperture", "transfer")
MODULES = (
    "__init__",
    "__main__",
    "_sites",
    "analysis",
    "archive",
    "around",
    "availability",
    "cameras",
    "cap",
    "check",
    "credit",
    "dataset",
    "decode",
    "demo",
    "discrimination",
    "evidence",
    "export",
    "exposure",
    "figures",
    "films",
    "goals",
    "intervals",
    "messages",
    "paper",
    "plan",
    "preference",
    "reach",
    "refit_run",
    "refits",
    "release",
    "replay",
    "signals",
    "stats",
    "study",
    "telemetry",
    "timeline",
    "tracking",
    "transfer",
    "view",
    "windows",
)
TABLES = (
    "availability_cost",
    "around_delivery",
    "around_cost",
    "budget",
    "calls",
    "cameras",
    "combined_cost",
    "decode_controls",
    "decode_predictions",
    "decode_scores",
    "delivery",
    "delay",
    "hand_windows",
    "discrimination",
    "exposure",
    "exposure_groups",
    "forecast",
    "interval_events",
    "interval_cost",
    "learning",
    "map_cost",
    "overlap",
    "pairs",
    "preference",
    "preference_totals",
    "programs",
    "refits",
    "reports",
    "siblings",
    "targets",
    "signals",
    "timing",
    "totals",
    "tracking",
    "trials",
)


def repeats():
    for mode in replay.MODES:
        path = BASE / "replay" / (mode + ".json")
        yield path
        audit = logs.read(plan.PROJECT / path)
        check(audit["binding"]["mode"] == mode and audit["parts"], "repeat partition")
        for i, part in enumerate(audit["parts"], 1):
            name = f"{mode}-{i:03}.jsonl.xz"
            check(part["name"] == name, "known repeat filename")
            part_path = path.parent / name
            check(
                hashlib.sha256(package.member(part_path)).hexdigest() == part["sha256"],
                "repeat contents",
            )
            yield part_path


def recorded():
    cap.read()
    yield BASE / cap.MP4
    yield BASE / cap.PNG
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
        BASE / cap.META,
        BASE / refits.PACK,
        *(BASE / (title + ".md") for title in GUIDES),
        *(BASE / (module + ".py") for module in MODULES),
        *(BASE / "plots" / (plot + ".png") for plot in PLOTS),
        *(BASE / "results" / (data + ".csv") for data in TABLES),
        *(
            BASE / "results" / (data + ".json")
            for data in (
                "summary",
                "journal",
                "windows",
                "maps",
                "around",
                "intervals",
                "gripper",
                "availability",
                "decode_models",
            )
        ),
        *(BASE / "receipts" / (k + ".json") for k in (*plan.PHASES, "choices", "result")),
        *repeats(),
        *(BASE / "replay" / (k + ".csv") for k in ("geometry", "policy", "reach", "alignment")),
        *(
            BASE / name
            for name in (
                "contrast.pdf",
                "contrast.tex",
                "archive.json",
                "screen.csv",
                "registration.json",
                "preference.json",
                "movies/manifest.json",
                "replay/sites.json",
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
        from retention import release as earlier

        files.update(earlier.members(series=True))
    check(files <= tracked(), "publication required")
    return sorted(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, help="Verify against a restored copy before packing")
    parser.add_argument(
        "--raw", action="store_true", help="Include all original records of pilot 5"
    )
    parser.add_argument(
        "--series", action="store_true", help="Add the four preceding pilot readers"
    )
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink() or args.out.suffix != ".zip":
        parser.error("Provide an unused .zip path")
    data = paper.load()
    check(
        data["summary"]["primary"]["assignment_test"] == independent.verify()["assignment"],
        "assignment",
    )
    check(view.PAGE.read_bytes() == view.render(view.collect()), "current viewer")
    if args.root:
        films.verify(args.root)
        cap.verify(args.root)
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
