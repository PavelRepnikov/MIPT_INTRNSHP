"""Build a portable review of both autonomous pilots without running model code."""

import argparse
import hashlib
import subprocess
from pathlib import Path

from discovery import release as earlier
from discovery.design import check
from joint import release as package
from scripts.sync_docs import Viewer
from search import logs

from . import check as independent
from . import evidence, films, plan, replay, view

# The Russian guides also link to these files outside the HTML viewer. Keep the
# list explicit so an arbitrary link in Markdown cannot add a file to a ZIP.
GUIDE_SOURCES = {
    Path("README.md"),
    Path("discovery/evolution.py"),
    Path("discovery/runtime.py"),
    Path("evaluator/robot.py"),
    Path("guard/README.md"),
    Path("lessons/feedback.py"),
    Path("lessons/history.py"),
    Path("lessons/memory.py"),
    Path("lessons/preview.py"),
    Path("lessons/replay.py"),
    Path("lessons/source.py"),
    Path("lessons/study.py"),
}


def reviewed_parts(stage):
    """Only add files listed in the matching verified archive."""
    evidence.verify(stage)
    manifest = evidence.DIRECTORY / f"{stage}.json"
    yield manifest.relative_to(plan.PROJECT)
    for part in logs.read(manifest)["parts"]:
        yield (manifest.parent / part["name"]).relative_to(plan.PROJECT)


def members(*, raw=False):
    """Follow viewer links. Include the old pilot because the new GUI links to it."""
    base = Path("lessons")
    index = base / "index.html"
    prior = set(earlier.members())
    permitted = {Path("references/DISCOVERY_RU.md"), Path("discovery/index.html")}
    links = set(Viewer(index, package.member(index).decode()).links)
    check(
        all(name.parts[0] == "lessons" or name in permitted for name in links),
        "only local pilot files",
    )
    files = (
        prior
        | links
        | GUIDE_SOURCES
        | {
            index,
            base / "check.py",
            base / "lessons.tex",
            base / "registration.json",
            base / "REPRODUCTION.md",
            *(
                base / "plots" / f"{name}.png"
                for name in (
                    "pipeline",
                    "training",
                    "learning",
                    "steps",
                    "events",
                    "motion",
                    "example",
                )
            ),
            *(
                base / "receipts" / f"{k}.json"
                for k in (*plan.PHASES, "choices", "alternatives", "result")
            ),
            *(base / "replay" / f"{k}.json" for k in replay.MODES),
            base / "replay/policy.csv",
        }
    )
    for item in logs.read(films.OUT / "index.json")["movies"]:
        for ext in (".mp4", ".png"):
            video = base / "movies" / (item["name"] + ext)
            check(video in links and video.parent == base / "movies", "named film and preview")
            if ext == ".mp4":
                check(hashlib.sha256(package.member(video)).hexdigest() == item["sha256"], "film")
    if raw:
        for stage in evidence.PHASES:
            files.update(reviewed_parts(stage))
        blob = base / "replay/policy.json.xz"
        check(
            hashlib.sha256(package.member(blob)).hexdigest()
            == logs.read(replay.OUT / "policy.json")["compressed_sha256"],
            "repeated trials",
        )
        files.add(blob)
    check(files <= earlier.tracked(), "unpublished review file")
    return sorted(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, help="Also compare to an expanded study")
    parser.add_argument("--raw", action="store_true", help="Include the new pilot's raw records")
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink() or args.out.suffix != ".zip":
        parser.error("Choose a new .zip file")
    independent.verify()
    independent.replays()
    if args.root:
        check(view.render(view.collect(args.root)) == view.OUTPUT.read_bytes(), "review contents")
    paths = members(raw=args.raw)
    check(
        not subprocess.check_output(
            ["git", "diff", "--name-only", "HEAD", "--", *paths], cwd=plan.PROJECT
        ),
        "unchanged published files",
    )
    package.write(args.out, paths)
    with args.out.open("rb") as file:
        print(hashlib.file_digest(file, "sha256").hexdigest(), args.out)


if __name__ == "__main__":
    main()
