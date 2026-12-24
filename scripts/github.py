"""Check a branch for GitHub and send its original commits in bounded fast-forwards."""

import argparse
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Leave headroom below GitHub's 2 GiB transport limit for pack framing/compression.
# All planning uses uncompressed object sizes, including commits and trees.
BATCH = 1_500_000_000
BLOB = 100 * 1024**2
RECEIVE = 2_000_000_000


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args])


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class Batch:
    tip: str
    size: int


def inventory(repo, tip):
    """Check all reachable objects, even files later deleted or moved."""
    require(
        git(repo, "rev-parse", "--is-shallow-repository").strip() == b"false",
        "Use a full clone to inspect all ancestors.",
    )
    # A size check on a partial clone could otherwise fetch gigabytes without
    # a request to use the network. A sparse reader can stay entirely local.
    partial = subprocess.run(
        [
            "git",
            "-C",
            repo,
            "config",
            "--get-regexp",
            r"^remote\..*\.promisor$|^extensions\.partialclone$",
        ],
        stdout=subprocess.DEVNULL,
        check=False,
    )
    require(partial.returncode == 1, "Use a full clone for publication, not a partial clone.")
    names = git(repo, "log", "-m", "--no-renames", "-z", "--format=", "--name-only", tip)
    for name in set(names.split(b"\0")):
        path = Path(name.decode(errors="replace"))
        require(
            path.name != ".env"
            and (not path.name.startswith(".env.") or path.name == ".env.example")
            and not {".venv", ".git-local"} & set(path.parts)
            and path.parts[:1] != ("runs",),
            f"Local-only path in history: {path}. Check the affected commits before sharing.",
        )
    paths = {}
    for item in git(repo, "rev-list", "--objects", tip).splitlines():
        key, _, path = item.partition(b" ")
        paths[key] = path
    details = subprocess.check_output(
        ["git", "-C", repo, "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        input=b"".join(k + b"\n" for k in paths),
    )
    largest, filename = 0, ""
    sizes = {}
    for line in details.splitlines():
        key, kind, value = line.split()
        size = int(value)
        sizes[key] = size
        if kind == b"blob" and size > largest:
            largest, filename = size, paths[key].decode(errors="replace")
    require(
        largest <= BLOB,
        f"Blob exceeds 100 MiB ({largest:,} bytes) in history: {filename}. "
        "Splitting pushes cannot fix an oversized blob.",
    )
    return sizes, largest, filename


def plan(repo, tip, sizes, start=None, limit=BATCH):
    """Find the farthest safe prefix repeatedly. A merge includes all side branches."""
    if start == tip:
        return []
    excluded = ["^" + start] if start else []
    if start:
        require(
            subprocess.run(
                ["git", "-C", repo, "merge-base", "--is-ancestor", start, tip],
                stderr=subprocess.DEVNULL,
                check=False,
            ).returncode
            == 0,
            "The remote tip is not an ancestor of this branch. Fetch and review the divergence.",
        )
    commits = git(repo, "rev-list", "--reverse", "--first-parent", tip, *excluded).decode().split()
    if start:
        # A merge's other parent could be the remote branch. Every boundary must
        # itself be a fast-forward or the server would reject the first push.
        while (
            commits
            and subprocess.run(
                ["git", "-C", repo, "merge-base", "--is-ancestor", start, commits[0]], check=False
            ).returncode
        ):
            commits.pop(0)
    require(commits and commits[-1] == tip, "No fast-forward path found.")
    batches = []
    first = 0
    while first < len(commits):
        lo, hi = first, len(commits) - 1
        best = None
        while lo <= hi:
            mid = (lo + hi) // 2
            keys = git(
                repo, "rev-list", "--objects", "--no-object-names", commits[mid], *excluded
            ).split()
            size = sum(sizes[k] + 128 for k in keys)
            if size <= limit:
                best = Batch(commits[mid], size)
                lo = mid + 1
            else:
                hi = mid - 1
        require(
            best is not None,
            f"Commit {commits[first]} and its ancestors exceed the batch budget on their own.",
        )
        batches.append(best)
        first = lo
        excluded = ["^" + best.tip]
    return batches


def remote_tip(repo, remote, branch):
    """Consult the push endpoint only after an explicit request to publish."""
    require(remote in git(repo, "remote").decode().splitlines(), "Unknown Git remote.")
    require(not remote.startswith("-"), "Invalid remote name.")
    flags = git(
        repo, "config", "--type=bool", "--default=false", "--get", f"remote.{remote}.mirror"
    )
    require(flags.strip() == b"false", "A mirror remote is unsafe for a single branch.")
    urls = git(repo, "remote", "get-url", "--push", "--all", remote).splitlines()
    require(len(urls) == 1, "Use a remote with a single push URL.")
    require(
        urls == git(repo, "remote", "get-url", "--all", remote).splitlines(),
        "Use the same URL for fetching and pushing.",
    )
    refs = git(repo, "ls-remote", "--refs", remote, "refs/heads/*").decode().splitlines()
    heads = {name: oid for oid, name in (ref.split() for ref in refs)}
    return heads.get(branch)


def send(repo, destination, branch, batches, *, local=False):
    """Update only the named branch. No force, mirror, tag or deletion refspecs."""
    for i, batch in enumerate(batches, 1):
        print(f"Sending {i}/{len(batches)}  {batch.tip[:12]}", flush=True)
        subprocess.run(
            [
                "git",
                "-C",
                repo,
                "-c",
                # A sparse walk can resend moved archives even when the previous
                # commit is already on the receiver. Match rev-list's full walk.
                "pack.useSparse=false",
                "-c",
                "pack.window=0",
                "-c",
                "pack.threads=2",
                "-c",
                "pack.compression=1",
                "-c",
                "push.followTags=false",
                "push",
                "--quiet",
                "--no-thin",
                "--recurse-submodules=no",
                destination,
                f"{batch.tip}:{branch}",
            ],
            check=True,
            env={**os.environ, "GIT_ALLOW_PROTOCOL": "file"} if local else None,
        )


def rehearse(repo, branch, tip, batches):
    """Exercise Git's receiver without contacting a remote or changing any references."""
    directory = git(repo, "rev-parse", "--absolute-git-dir").decode().strip()
    with tempfile.TemporaryDirectory(prefix="github-test-", dir=directory) as path:
        git(
            repo,
            "init",
            "--quiet",
            "--bare",
            "--initial-branch",
            branch.removeprefix("refs/heads/"),
            path,
        )
        git(path, "config", "receive.maxInputSize", str(RECEIVE))
        git(path, "config", "receive.fsckObjects", "true")
        git(path, "config", "gc.auto", "0")
        git(path, "config", "receive.unpackLimit", "1")
        send(repo, path, branch, batches, local=True)
        require(git(path, "rev-parse", branch).decode().strip() == tip, "Receiver has wrong tip.")
        git(path, "fsck", "--connectivity-only", "--no-dangling")
        packets = [p.stat().st_size for p in (Path(path) / "objects/pack").glob("*.pack")]
        print(f"Received {len(packets)} packs. Largest pack: {max(packets, default=0):,} bytes.")
        print("Local receiver verified. No GitHub connection.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--rehearse", action="store_true", help="push to a disposable local repository"
    )
    mode.add_argument(
        "--push", action="store_true", help="publish the current branch to the named remote"
    )
    parser.add_argument(
        "--remote", default="origin", help="configured remote name (only for --push)"
    )
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    try:
        require(
            not {
                "GIT_DIR",
                "GIT_COMMON_DIR",
                "GIT_WORK_TREE",
                "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            }
            & os.environ.keys(),
            "Use a shell without repository-specific Git environment variables.",
        )
        branch = git(repo, "symbolic-ref", "--quiet", "HEAD").decode().strip()
        require(branch.startswith("refs/heads/"), "Check out a named branch.")
        tip = git(repo, "rev-parse", "--verify", branch).decode().strip()
        sizes, largest, filename = inventory(repo, tip)
        print(f"{branch}  {tip[:12]}  {len(sizes):,} objects")
        print(f"Largest file in history: {largest:,} bytes  {filename}")
        if args.push:
            require(
                not git(repo, "status", "--porcelain"), "Commit or set aside local changes first."
            )
        start = remote_tip(repo, args.remote, branch) if args.push else None
        batches = plan(repo, tip, sizes, start)
        for i, batch in enumerate(batches, 1):
            print(f"{i:2}/{len(batches)}  {batch.tip[:12]}   {batch.size / 1e6:8.1f} MB estimated")
        if not batches:
            print("Already up to date.")
        elif args.rehearse:
            rehearse(repo, branch, tip, batches)
        elif args.push:
            send(repo, args.remote, branch, batches)
            require(remote_tip(repo, args.remote, branch) == tip, "Remote tip differs after push.")
        else:
            print("Local plan only. Use --rehearse for a local transfer or --push to publish.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Stopped: {error}\n")


if __name__ == "__main__":
    main()
