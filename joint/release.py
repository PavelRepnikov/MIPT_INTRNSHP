"""Build a portable viewer and independent evidence check from the published checkout."""

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from guard.release import info
from report.evidence import _PRIVATE
from scripts.sync_docs import Viewer
from search import logs

from . import design, view
from .aperture import design as aperture
from .aperture import once
from .grip import ablate
from .grip import design as grip
from .grip import view as grip_view
from .pace import design as pace
from .policy import PROJECT, require
from .route import design as route


def members(*, raw):
    """Include the viewer's assets, the checker's inputs and only named archive parts."""
    index = Path("joint/index.html")
    names = {
        index,
        Path("joint/REVIEW.txt"),
        Path("joint/check.py"),
        Path("joint/joint.pdf"),
        Path("joint/joint.tex"),
        Path("joint/videos/index.json"),
        *Viewer(index, (PROJECT / index).read_text(encoding="utf-8")).links,
    }
    studies = [design, route, aperture, pace, once]
    viewers = [index]
    extra = Path("joint/grip/index.html")
    if (PROJECT / extra).is_file():
        studies.append(grip)
        if (PROJECT / extra.parent / "ablation/registration.json").is_file():
            studies.append(ablate)
        viewers.append(extra)
        names.add(extra)
        names.add(extra.parent / "grip.tex")
        names.update(Viewer(extra, (PROJECT / extra).read_text(encoding="utf-8")).links)
    for study in studies:
        names.add(study.LOCK.relative_to(PROJECT))
        names.update(Path(k) for k in logs.read(study.LOCK)["inputs"])
        names.update(p.relative_to(PROJECT) for p in study.RECEIPTS.values())
        if raw:
            for stage in study.STAGES:
                folder = study.HERE.relative_to(PROJECT) / "evidence"
                manifest = folder / f"{stage}.json"
                names.add(manifest)
                packet = logs.read(PROJECT / manifest)
                require(packet["stage"] == stage and packet["parts"], "journal index")
                for i, part in enumerate(packet["parts"], 1):
                    require(part["name"] == f"{stage}-{i:03}.tar.xz", "journal name")
                    names.add(folder / part["name"])
    for page in viewers:
        manifest = page.parent / "videos/index.json"
        names.add(manifest)
        for clip in logs.read(PROJECT / manifest)["videos"].values():
            path = manifest.parent / clip["file"]
            require(path.parent == manifest.parent and path.suffix == ".mp4", "review movie")
            names.add(path)
    tracked = set(
        subprocess.check_output(["git", "ls-files", "-z"], cwd=PROJECT).decode().split("\0")
    )
    for s in tracked:
        p = Path(s)
        if p.parts[:1] == ("joint",) and p.suffix in {".md", ".py", ".png"}:
            names.add(p)
    require(all(p.as_posix() in tracked for p in names), "published review files")
    return sorted(names)


def member(path):
    absolute = PROJECT / path
    require(
        not path.is_absolute()
        and "\\" not in str(path)
        and not any(part.startswith(".") or ":" in part for part in path.parts)
        and absolute.is_file()
        and absolute.resolve() == absolute,
        "unsafe review path",
    )
    data = absolute.read_bytes()
    if path.suffix not in {".mp4", ".pdf", ".png", ".xz"}:
        require(not _PRIVATE.search(data), "private text in " + str(path))
    return data


def write(destination, paths):
    """Verify every byte before making a new file visible. Never replace an existing ZIP."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        pending = Path(tmp) / "review.zip"
        hashes = {}
        with zipfile.ZipFile(pending, "x") as archive:
            for path in paths:
                name = "START_HERE.txt" if path == Path("joint/REVIEW.txt") else path.as_posix()
                require(name not in hashes and name != "SHA256SUMS", "duplicate review path")
                data = member(path)
                archive.writestr(info(name), data)
                hashes[name] = hashlib.sha256(data).hexdigest()
            manifest = "".join(f"{h}  {k}\n" for k, h in hashes.items()).encode()
            archive.writestr(info("SHA256SUMS"), manifest)
        with zipfile.ZipFile(pending) as archive:
            require(archive.namelist() == [*hashes, "SHA256SUMS"], "review inventory")
            require(archive.read("SHA256SUMS") == manifest, "review manifest")
            for name, digest in hashes.items():
                require(hashlib.sha256(archive.read(name)).hexdigest() == digest, name)
        os.link(pending, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--raw", action="store_true", help="include all compressed episode logs")
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        raise FileExistsError("Choose a fresh ZIP destination")
    paths = members(raw=args.raw)
    require(
        not subprocess.check_output(
            ["git", "diff", "--name-only", "HEAD", "--", *paths], cwd=PROJECT
        ),
        "unchanged review files",
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "joint/check.py",
            "--route",
            "--aperture",
            "--pace",
            *(["--grip"] if Path("joint/grip/index.html") in paths else []),
            *(["--raw"] if args.raw else []),
        ],
        cwd=PROJECT,
        check=True,
    )
    require(view.render(view.content(design.HERE)) == member(Path("joint/index.html")), "viewer")
    if Path("joint/grip/index.html") in paths:
        require(
            grip_view.render(grip_view.content(grip.HERE)) == member(Path("joint/grip/index.html")),
            "pickup viewer",
        )
    write(args.out, paths)
    with args.out.open("rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest(), args.out)


if __name__ == "__main__":
    main()
