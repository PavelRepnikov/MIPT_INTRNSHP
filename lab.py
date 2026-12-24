"""Run a Python command with the original import names and experiment paths."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.layout import SNAPSHOT, public

ROOT = Path(__file__).resolve().parent
LAB = ROOT / ".git-local" / "lab"


def git(root, *args, data=None):
    # A Git hook can pass its own index or work tree to every subprocess.
    # All operations must use the checkout selected by -C, including read-tree.
    env = os.environ.copy()
    for key in (
        "GIT_DIR",
        "GIT_COMMON_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_OBJECT_DIRECTORY",
        "GIT_SHALLOW_FILE",
    ):
        env.pop(key, None)
    env["GIT_ALLOW_PROTOCOL"] = "file"
    return subprocess.check_output(
        ["git", "-C", root, *args],
        input=data,
        env=env,
    )


def inputs():
    """Give the original checkers their byte-exact guides and link the actual code and data."""
    if not (ROOT / ".git").exists():
        raise ValueError("This command needs a full Git clone. Use scripts/results.py in a ZIP.")
    try:
        files = git(ROOT, "ls-tree", "-r", "--name-only", "-z", SNAPSHOT)
    except subprocess.CalledProcessError as error:
        raise ValueError("Missing research snapshot. Fetch the full Git history first.") from error
    for name in files.rstrip(b"\0").split(b"\0"):
        path = Path(os.fsdecode(name))
        # The old Markdown and HTML have relative links that assume the flat layout.
        original = (
            path.suffix in {".md", ".html"}
            or path.name in {".gitignore", ".gitattributes"}
            or path in {Path("scripts/sync_docs.py"), Path("references/download.sh")}
            or path.parts[:2] == ("docs", "_reader")
        )
        yield path, None if original else ROOT / public(path)


def link(source, target):
    if source.is_symlink() or source.resolve() != source or not source.is_file():
        raise ValueError(f"Expected a regular project file: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.link(source, target)


def create(destination, files):
    # A private local checkout keeps the original commit IDs for Git-backed
    # registration checks. Never change the current branch or the user's remotes.
    git(
        ROOT,
        "clone",
        "--quiet",
        "--shared",
        "--no-checkout",
        "--no-tags",
        str(ROOT),
        str(destination),
    )
    git_dir = Path(os.fsdecode(git(destination, "rev-parse", "--absolute-git-dir")).rstrip("\n"))
    if git_dir != destination / ".git" or git_dir.is_symlink():
        raise ValueError("Unexpected Git directory in the temporary checkout")
    git(destination, "update-ref", "--no-deref", "HEAD", SNAPSHOT)
    git(destination, "read-tree", "HEAD")
    restore = []
    for path, source in files:
        if source is None:
            restore.append(os.fsencode(path))
        else:
            link(source, destination / path)
    git(destination, "checkout-index", "-z", "--stdin", data=b"\0".join(restore) + b"\0")
    # Keep outputs in the visible runs/ directory. The old token reader looks
    # beside the project, even though credentials must never be copied into Git.
    for name in ("runs", ".venv", ".env"):
        (destination / name).symlink_to(ROOT / name)
    with (destination / ".git/info/exclude").open("a") as stream:
        stream.write("\n/runs\n/.venv\n/.env\n")
    (destination / ".git/layout-root").write_text(str(ROOT))


def refresh(files):
    """Editors and git checkout can replace a file instead of writing to its inode."""
    if (
        LAB.is_symlink()
        or (LAB / ".git").is_symlink()
        or (LAB / ".git/layout-root").is_symlink()
        or not (LAB / ".git/layout-root").is_file()
        or (LAB / ".git/layout-root").read_text() != str(ROOT)
        or git(LAB, "rev-parse", "HEAD").decode().strip() != SNAPSHOT
    ):
        raise ValueError(f"Unexpected checkout at {LAB}. Move it aside before preparing the lab.")
    for name in ("runs", ".venv", ".env"):
        local = LAB / name
        if not local.is_symlink() or local.readlink() != ROOT / name:
            raise ValueError(f"Unexpected local path: {local}")
    for path, source in files:
        if source is None:
            continue
        target = LAB / path
        if target.is_symlink() or source.is_symlink():
            raise ValueError(f"Unexpected link at {path}")
        if target.is_file() and target.samefile(source):
            continue
        if target.resolve() != target:
            raise ValueError(f"Unexpected link at {target}")
        if target.exists() and git(LAB, "diff", "--name-only", "HEAD", "--", str(path)):
            raise ValueError(f"Both versions of {path} changed. Save the copy at {target} first.")
        with tempfile.TemporaryDirectory(dir=LAB / ".git") as tmp:
            candidate = Path(tmp) / "replacement"
            link(source, candidate)
            os.replace(candidate, target)
    return LAB


def prepare():
    if LAB.parent.resolve() != LAB.parent or LAB.is_symlink():
        raise ValueError("Expected a local .git-local directory")
    files = list(inputs())
    if LAB.exists():
        return refresh(files)
    (ROOT / "runs").mkdir(exist_ok=True)
    LAB.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LAB.parent) as tmp:
        checkout = Path(tmp) / "checkout"
        create(checkout, files)
        checkout.rename(LAB)
    return LAB


def main(args):
    if not args or args == ["--help"]:
        print(__doc__)
        print("python3 lab.py --prepare              # print the local working directory")
        print("python3 lab.py -IBS contrast/check.py  # use the standard library only")
        print("uv run --locked python lab.py -m contrast history --through test")
        return 0
    try:
        folder = prepare()
        if args == ["--prepare"]:
            print(folder)
            return 0
        os.chdir(folder)
        os.execv(sys.executable, [sys.executable, *args])
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Could not prepare the research checkout: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
