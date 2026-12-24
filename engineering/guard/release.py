"""Audit a checkout and create an offline review with or without the raw journals."""

import argparse
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

from report.evidence import _PRIVATE

from .scoring import require
from .sourcecheck import HERE, read

ROOT = HERE.parent
SUPPORT = (
    "evaluator/protocol.py",
    "search/program.py",
    "recovery/__init__.py",
    "recovery/registration.json",
    "recovery/confirmation/__init__.py",
    "recovery/confirmation/approach.py",
    "recovery/confirmation/programs/parent.py.txt",
    "recovery/confirmation/programs/subset.py.txt",
)
RAW_SUPPORT = (
    "recovery/rawcheck.py",
    "collection/__init__.py",
    "collection/__main__.py",
    "collection/pool.py",
)


def run(*words):
    print("Checking", " ".join(words), flush=True)
    subprocess.run([sys.executable, *words], cwd=ROOT, check=True)


def validate(full):
    run("-I", "guard/review.py", "--intervals")
    run("-m", "guard.case", "verify")
    run("-m", "guard", "verify")
    if not full:
        return
    for study, directory in (("case", "peg-guard-case-v1"), ("main", "peg-guard-v1")):
        path = "runs/" + directory
        if (ROOT / path).exists():
            run("-m", "guard.evidence", study, "verify", "--against", path)
        else:
            run("-m", "guard.evidence", study, "restore")
        if study == "case":
            run("-m", "guard.case", "audit")
        else:
            run("-m", "guard", "audit", "test")
        run("-m", "guard.export", study, "--verify")
        run("-m", "guard.replay", study, "verify")
        run("-m", "guard.positions", study, "--verify")
        run("-m", "guard.movies", study, "--verify")
    run("-m", "guard.exposure", "--full")
    run("-m", "guard.view", "--verify")


def journal_files():
    """Only the five sealed indices and the parts they identify belong in the raw ZIP."""
    result = set()
    for folder, stages in (
        ("guard/case/evidence", ("test",)),
        ("guard/evidence", ("survey", "parents", "repairs", "test")),
    ):
        for stage in stages:
            name = f"{folder}/{stage}.json"
            index = read(ROOT / name)
            require(index["stage"] == stage and index["parts"], "journal index")
            result.add(name)
            for i, part in enumerate(index["parts"], 1):
                require(part["name"] == f"{stage}-{i:03}.tar.xz", "journal part name")
                result.add(f"{folder}/{part['name']}")
    return result


def paths(*, journals=False):
    support = (*SUPPORT, *RAW_SUPPORT) if journals else SUPPORT
    raw = subprocess.check_output(["git", "ls-files", "-z", "--", "guard", *support], cwd=ROOT)
    names = set(raw.decode().split("\0")) - {""}
    expected = {
        "guard/index.html",
        "guard/branch.pdf",
        "guard/README.md",
        "guard/REVIEW.txt",
        *support,
    }
    if journals:
        expected.update(journal_files())
    require(expected <= names, "published review materials")
    for name in sorted(names):
        p = Path(name)
        if "evidence" in p.parts and name not in expected:
            continue
        require(
            not p.is_absolute()
            and ".." not in p.parts
            and not any(t.startswith(".") for t in p.parts)
            and (ROOT / p).is_file()
            and (ROOT / p).resolve() == ROOT / p,
            "archive input",
        )
        yield name


def info(name):
    entry = zipfile.ZipInfo(name, date_time=(2026, 12, 18, 0, 0, 0))
    entry.external_attr = 0o100644 << 16
    entry.create_system = 3
    if not name.endswith((".png", ".mp4", ".xz", ".pdf")):
        entry.compress_type = zipfile.ZIP_DEFLATED
    return entry


def package(path, *, journals=False):
    if path.exists() or path.is_symlink():
        raise FileExistsError("Use a fresh output file")
    require(
        not subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT), "clean checkout"
    )
    names = list(paths(journals=journals))
    hashes = []
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "x") as archive:
        for name in names:
            data = (ROOT / name).read_bytes()
            if info(name).compress_type == zipfile.ZIP_DEFLATED:
                require(not _PRIVATE.search(data), "possible private text in " + name)
            archive.writestr(info(name), data)
            hashes.append(hashlib.sha256(data).hexdigest() + "  " + name + "\n")
        archive.writestr(info("SHA256SUMS"), "".join(hashes))
    with zipfile.ZipFile(path) as archive:
        require(
            archive.namelist() == [*names, "SHA256SUMS"]
            and archive.testzip() is None
            and all(archive.read(k) == (ROOT / k).read_bytes() for k in names),
            "published ZIP",
        )
    with path.open("rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest() + "  " + path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="Restore missing journals and audit all decisions."
    )
    parser.add_argument("--review-zip", type=Path, help="Compact review with no raw journals.")
    parser.add_argument(
        "--evidence-zip", type=Path, help="Include the journals and worker sources."
    )
    args = parser.parse_args()
    validate(args.full)
    if args.review_zip:
        package(args.review_zip)
    if args.evidence_zip:
        for study in ("case", "main"):
            run("-S", "-m", "guard.rawcheck", study)
        package(args.evidence_zip, journals=True)
