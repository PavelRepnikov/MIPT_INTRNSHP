"""Pack three linked readers and, optionally, this study's complete raw records."""

import argparse
import hashlib
import subprocess
from pathlib import Path

from discovery.design import check
from joint import release as package
from lessons import release as previous
from scripts.sync_docs import Viewer
from search import logs

from . import check as independent
from . import evidence, films, plan, replay, sensitivity, view

BASE = Path("intent")
GUIDES = (
    "README.md",
    "OBSERVATIONS_RU.md",
    "AFFINITY_RU.md",
    "ARCHIVES_RU.md",
    "CONDITIONS_RU.md",
    "PROTOCOL.md",
    "REPLAY_RU.md",
    "RUNTIME_RU.md",
    "SIGNALS_RU.md",
    "REPRODUCTION.md",
)
CODE = (
    "__init__.py",
    "__main__.py",
    "affinity.py",
    "analysis.py",
    "archive_choices.py",
    "archive_review.py",
    "check.py",
    "conditions.py",
    "evidence.py",
    "figures.py",
    "films.py",
    "markers.py",
    "measure.py",
    "messages.py",
    "origin.py",
    "paper.py",
    "plan.py",
    "play.js",
    "progress.py",
    "publish.py",
    "release.py",
    "replay.py",
    "runtime.py",
    "sensitivity.py",
    "settling.py",
    "study.py",
    "view.py",
    "viewer.css",
    "viewer.html",
    "viewer.js",
)
PLOTS = ("pipeline", "forecasts", "learning", "steps", "lifts", "events", "accuracy", "closing")


def recordings():
    """Only choose named video pairs from the index. Check each checksum."""
    data = logs.read(films.OUT / "index.json")
    for movie in data["movies"]:
        for suffix, key in ((".mp4", "sha256"), (".png", "still_sha256")):
            path = BASE / "movies" / (movie["name"] + suffix)
            check(
                path.parent == BASE / "movies"
                and hashlib.sha256(package.member(path)).hexdigest() == movie[key],
                "movie integrity",
            )
            yield path


def tables():
    for folder in ("results", "diagnostics"):
        manifest = BASE / folder / "summary.json"
        yield manifest
        for name, value in logs.read(plan.PROJECT / manifest)["files"].items():
            path = BASE / folder / name
            check(
                path.parent == BASE / folder
                and (path.suffix == ".csv" or name == "journal.json")
                and hashlib.sha256(package.member(path)).hexdigest() == value,
                "named result",
            )
            yield path
    for name in (
        "physics.json",
        "policy.json",
        "settling.json",
        "settling.csv",
        "policy.csv",
        "forecasts.csv",
    ):
        yield BASE / "replay" / name
    for name in ("allocation.json", "summary.json", "choices.csv", "cases.csv"):
        yield BASE / "affinity" / name
    for name, _ in sensitivity.ORDER:
        yield BASE / "affinity" / (name + ".json")
    for name in (*plan.PHASES, "signals", "runtime", "choices", "result"):
        yield BASE / "receipts" / (name + ".json")


def archives():
    for stage in plan.PHASES:
        evidence.verify(stage)
        manifest = BASE / "evidence" / (stage + ".json")
        yield manifest
        for part in logs.read(plan.PROJECT / manifest)["parts"]:
            yield manifest.parent / part["name"]
    data = BASE / "replay/policy.json.xz"
    check(
        hashlib.sha256(package.member(data)).hexdigest()
        == logs.read(replay.OUT / "policy.json")["compressed_sha256"],
        "raw verification",
    )
    yield data


def members(*, raw=False):
    index = BASE / "index.html"
    needed = Viewer(index, package.member(index).decode()).links
    check(
        all(
            p.parts[0] == "intent"
            or p in {Path("lessons/index.html"), Path("discovery/index.html")}
            for p in needed
        ),
        "only linked studies",
    )
    media = set(recordings())
    check(media <= needed, "static access to every movie")
    members = {
        *previous.members(),
        *(BASE / name for name in (*GUIDES, *CODE)),
        *(BASE / "plots" / f"{name}.png" for name in PLOTS),
        *tables(),
        *media,
        index,
        BASE / "movies/index.json",
        BASE / "registration.json",
        BASE / "runtime.json",
        Path("lessons/runtime.py"),
        Path("lessons/tokens.py"),
        Path("discovery/readings.py"),
        Path("discovery/progress.py"),
        Path("evaluator/osc.py"),
        Path("evaluator/simulator.py"),
        Path("evaluator/mimicgen/d2.py"),
        BASE / "conditions/summary.json",
        BASE / "conditions/episodes.csv",
        BASE / "conditions/margins.jsonl.xz",
        BASE / "archives/training.json",
        *(
            BASE / "archives/results" / name
            for name in ("accuracy.csv", "choices.csv", "readings.csv", "summary.json")
        ),
        BASE / "intent.tex",
        BASE / "intent.pdf",
    }
    check(needed <= members, "viewer references only named review files")
    if raw:
        members.update(archives())
    check(members <= previous.earlier.tracked(), "unpublished review file")
    return sorted(members)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path, help="Also verify reader against restored records")
    parser.add_argument(
        "--raw", action="store_true", help="Include raw evidence from the third pilot"
    )
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink() or args.out.suffix != ".zip":
        parser.error("Choose a new .zip file")
    independent.verify()
    independent.replays()
    independent.signals()
    independent.timing()
    independent.earlier()
    independent.conditions()
    sensitivity.verify()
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
