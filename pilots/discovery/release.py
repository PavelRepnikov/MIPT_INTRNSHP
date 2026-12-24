"""Package the offline reader, videos and independent counter from a published checkout."""

import argparse
import hashlib
import subprocess
from pathlib import Path

from joint import release as package
from scripts.sync_docs import Viewer
from search import logs

from . import check, closed_loop, evidence, reference, view, visibility
from . import design as d


def tracked():
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=d.PROJECT)
    return {Path(p) for p in names.decode().split("\0") if p}


def members(*, raw=False):
    """Include static links and only videos identified by published viewer manifests."""
    files = {
        Path("START_HERE.md"),
        Path("test_task_evolve (3).pdf"),
        Path("discovery/README.md"),
        Path("discovery/check.py"),
        Path("discovery/discovery.tex"),
    }
    for label in ("events", "curves", "pipeline", "training", "lift", "assembly", "measurements"):
        files.add(Path("discovery/plots") / f"{label}.png")
    for folder in (Path("discovery"), Path("joint/grip"), Path("joint")):
        index = folder / "index.html"
        files.add(index)
        links = Viewer(index, package.member(index).decode()).links
        d.check(all(p.parts[0] in ("discovery", "joint") for p in links), "review links")
        files.update(links)
        if folder.parts[0] == "joint":
            path = folder / "videos/index.json"
            files.add(path)
            clips = logs.read(d.PROJECT / path)["videos"].values()
            for clip in clips:
                movie = path.parent / clip["file"]
                d.check(movie.parent == path.parent and movie.suffix == ".mp4", "reference video")
                files.add(movie)
    for folder in (
        Path("discovery/movies"),
        Path("discovery/movies/revisions"),
        Path("discovery/movies/retries"),
        Path("discovery/movies/remeasure"),
    ):
        for key in ("kits",) if folder.name in ("retries", "remeasure") else d.TASKS:
            path = folder / f"{key}.json"
            d.check(path in files, "linked film record")
            for clip in logs.read(d.PROJECT / path)["clips"]:
                movie = folder / clip["file"]
                d.check(movie.parent == folder and movie.suffix == ".mp4", "discovery video")
                d.check(
                    hashlib.sha256(package.member(movie)).hexdigest() == clip["sha256"],
                    "film bytes",
                )
                files.add(movie)
    if raw:
        for stage in d.STAGES:
            evidence.verify(stage)
            name = Path("discovery/evidence") / f"{stage}.json"
            files.add(name)
            for part in logs.read(d.PROJECT / name)["parts"]:
                files.add(name.parent / part["name"])
        for path, report in (
            (reference.DATA, reference.SUMMARY),
            (visibility.RAW, visibility.OUT),
            (closed_loop.RAW, closed_loop.OUT),
        ):
            member = path.relative_to(d.PROJECT)
            d.check(
                hashlib.sha256(package.member(member)).hexdigest() == logs.read(report)["sha256"],
                "verified supplemental archive",
            )
            files.add(member)
    d.check(files <= tracked(), "tracked review members")
    return sorted(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--raw", action="store_true", help="Include the compressed pilot evidence")
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink() or args.out.suffix != ".zip":
        parser.error("Choose a new .zip file")
    check.verify()
    d.check(view.render(view.collect()) == view.OUTPUT.read_bytes(), "reader matches evidence")
    paths = members(raw=args.raw)
    d.check(
        not subprocess.check_output(
            ["git", "diff", "--name-only", "HEAD", "--", *paths], cwd=d.PROJECT
        ),
        "unchanged published files",
    )
    package.write(args.out, paths)
    with args.out.open("rb") as file:
        print(hashlib.file_digest(file, "sha256").hexdigest(), args.out)


if __name__ == "__main__":
    main()
