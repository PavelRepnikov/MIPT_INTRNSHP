"""Verify the four published repair studies from a checkout or combined review ZIP."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLANS = ("PROTOCOL.md", "subsets/PLAN.md", "transfer/PLAN.md", "confirmation/PLAN.md")
CHECKS = (
    "check.py",
    "distance_check.py",
    "subsets/check.py",
    "transfer/check.py",
    "confirmation/check.py",
    "confirmation/trajectories.py",
    "confirmation/approach.py",
)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(f"Review check failed for {label}")


def check_files(root):
    path = root / "SHA256SUMS"
    if not path.exists():
        return None  # The manifest is added to the combined review ZIP only.
    expected = {}
    for line in path.read_text().splitlines():
        digest, name = line.split("  ", 1)
        file = root / name
        require(
            name not in expected
            and file.is_file()
            and not file.is_symlink()
            and file.resolve().is_relative_to(root.resolve())
            and sha(file) == digest,
            name,
        )
        expected[name] = digest
    for name in (*CHECKS, *PLANS, "index.html", "repair.pdf", "review.py"):
        require(name in expected, name)
    return len(expected)


def check_plans(root):
    for name in PLANS:
        file = root / name
        lock = json.loads((file.parent / "registration.json").read_bytes())
        stamp = lock.pop("checksum")
        data = json.dumps(lock, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        require(hashlib.sha256(data).hexdigest() == stamp, "registration " + name)
        inputs = lock["materials" if name == "PROTOCOL.md" else "inputs"]
        require(sha(file) == inputs["recovery/" + name], name)


def run(root=HERE, *, intervals=False, verbose=False):
    count = check_files(root)
    if count is not None:
        print("Verified", count, "review files", flush=True)
    check_plans(root)
    print("All four protocols match the registrations.", flush=True)
    for name in CHECKS:
        extra = intervals and name in ("check.py", "subsets/check.py")
        command = (
            [sys.executable, "-I", str(root / name), "--intervals"]
            if extra
            else [sys.executable, "-I", "-S", str(root / name)]
        )
        subprocess.run(command, check=True, stdout=None if verbose else subprocess.DEVNULL)
        print("Verified", name, "including intervals" if extra else "", flush=True)
    main = json.loads((root / "results/summary.json").read_bytes())["registered"]
    print(f"Context minus ordinary insertion rate {main['primary']['effect_pp']:+.2f} pp")
    print(f"Ordinary minus context fault rate {main['secondary']['effect_pp']:+.2f} pp")
    case = json.loads((root / "confirmation/results/summary.json").read_bytes())
    row = case["programs"]["subset"]
    print(
        f"Selected case on {row['observed']:,} new starts. "
        f"Cleared {row['cleared']}/{row['original_faults']} faults, "
        f"converted {row['fault_to_win']} to insertions, "
        f"kept {row['kept']}/{row['original_wins']} wins."
    )
    print(
        "Complete repair criterion",
        {True: "passed", False: "failed", None: "unassessable"}[case["primary"]],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--intervals", action="store_true", help="Also check intervals with NumPy and SciPy"
    )
    parser.add_argument("--verbose", action="store_true", help="Show each standalone analysis")
    args = parser.parse_args()
    run(intervals=args.intervals, verbose=args.verbose)
