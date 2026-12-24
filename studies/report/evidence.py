"""Publish and audit complete, offline development journals in reproducible tar.xz files."""

import argparse
import csv
import io
import json
import re
import tarfile
import tempfile
from pathlib import Path

from experiments import audit, branches, config, dashboard, parents, records
from search import logs

# Journal inputs and outputs only. Exclude credentials, locks, caches, edited
# notes and generated web pages, even if they happen to be in the run folder.
_ROOT = {
    "manifest.json",
    "design.json",
    "inputs.json",
    "results.json",
    "replay.json",
    "conclusion.json",
    "timing.json",
}
_TREES = {"searches", "panels", "transcripts", "reservations"}
_PRIVATE = re.compile(rb"sk-[a-zA-Z0-9_-]{20,}|DEEPSEEK_API_KEY\s*=|/(?:home|tmp)/")


def _allowed(rel):
    if rel.is_absolute() or any(p.startswith(".") for p in rel.parts):
        return False
    if len(rel.parts) == 1:
        return rel.name in _ROOT
    return bool(
        rel.parts
        and rel.parts[0] in _TREES
        and (
            rel.suffix == ".json"
            or (rel.parent.name == "starts" and rel.suffix == ".bin" and rel.stem.isdigit())
            or (rel.parts[0] == "searches" and rel.name == "program.py")
        )
    )


def check(root):
    """No connection to a provider. Candidate source remains inert data."""
    if (root / "design.json").is_file():
        result = branches._verified(root)
        return {"paired": result["usage"], "estimates": result["estimates"]}
    counts = audit.audit(root, allow_interrupted=True)
    manifest, result = records.results(root)
    spec = manifest["spec"]
    if result["replayable"]:
        plan, _ = config.read(root / "replay.json")
        if not plan.recorded or plan.spec["replay"]["outcomes"] != result["outcomes"]:
            raise ValueError("Missing or inconsistent zero-call replay")
    summary = {
        "experiment": spec["id"],
        "commit": manifest["git"]["commit"],
        "active_s": result["active_s"],
        "partial_time": result["partial_time"],
        "replayable": result["replayable"],
        "verified": counts,
        "usage": result["usage"],
    }
    if "phase" in spec["methods"]:
        summary["parents"] = [
            parents.collect(root, task, allow_interrupted=True)["summary"]
            for task in sorted(spec["tasks"])
        ]
    return summary


def write_archive(root, output, allowed):
    """Write only ordinary files and strip local uid, gid and modification time."""
    files = [p for p in root.rglob("*") if allowed(p.relative_to(root)) and p.is_file()]
    # Place identical reset frames from multiple searches next to each other.
    files.sort(key=lambda p: (p.suffix, p.name, str(p.relative_to(root))))
    with tarfile.open(output, mode="x:xz", format=tarfile.USTAR_FORMAT) as tar:
        for path in files:
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError("Unexpected link in experiment journal")
            data = path.read_bytes()
            if path.suffix != ".bin" and _PRIVATE.search(data):
                raise ValueError(f"Check private content in {path.name}")
            info = tarfile.TarInfo(path.relative_to(root).as_posix())
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def pack(root, output):
    """Audit the original research journal before and after packing."""
    expected = check(root)
    write_archive(root, output, _allowed)
    with tempfile.TemporaryDirectory() as temp:
        actual = unpack(output, Path(temp) / "check")
        if actual != expected:
            raise ValueError("Published journal disagrees with local results")
    return actual


def extract_archive(archive, dest, allowed):
    """Use a fresh destination and disallow links, special files and overwrites."""
    dest.mkdir(parents=True, exist_ok=False)
    with tarfile.open(archive, mode="r:xz") as tar:
        for info in tar:
            rel = Path(info.name)
            if not info.isfile() or rel.is_absolute() or ".." in rel.parts or not allowed(rel):
                raise ValueError("Unexpected file in research archive")
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(info) as src, target.open("xb") as dst:
                dst.write(src.read())


def unpack(archive, dest):
    extract_archive(archive, dest, _allowed)
    return check(dest)


def _cost(root, checked):
    """Keep the original assigned slots and exclude all verification replays."""
    if (root / "design.json").exists():
        design = logs.read(root / "design.json")["design"]
        result = logs.read(root / "results.json")["results"]
        usage = result["usage"]
        name = design["collection"]["id"] + "-branches"
        assigned = usage["charged"]
        executed = usage["episodes"]
        attempted = usage["attempted"]
        interrupted = usage["statuses"].get("interrupted", 0)
        actions = usage["actions"]
        seconds = result["timing"]["active_s"]
        partial = result["timing"]["partial"]
        token = ""
    else:
        manifest, result = records.results(root)
        name = manifest["spec"]["id"]
        usage = result["usage"]
        panels = ("search", "validation", "research")
        assigned = sum(usage[f"charged_{p}"] for p in panels)
        attempted = sum(usage[f"{p}_calls"] for p in panels)
        executed = checked["verified"]["episodes"]
        interrupted = usage["interrupted"]
        actions = usage["steps"]
        seconds = result["active_s"]
        partial = result.get("partial_time", False)
        token = "live_"
    return {
        "study": name,
        "assigned": assigned,
        "attempted": attempted,
        "executed": executed,
        "interrupted_batches": interrupted,
        "actions": actions,
        "requests": usage["live_calls"],
        "unknown_usage": usage["unknown_usage"],
        "input_tokens": usage[token + "input_tokens"],
        "output_tokens": usage[token + "output_tokens"],
        "ik_calls": usage.get("ik_calls", 0),
        "observer_s": round(usage.get("geometry_s", 0), 3),
        "active_s": round(seconds, 3),
        "partial_time": int(partial),
    }


def index(archives, *, html=None, costs=None):
    """Rebuild the search dashboard and a separate cost ledger including paired edits."""
    rows = []
    with tempfile.TemporaryDirectory() as work:
        parent = Path(work)
        for i, archive in enumerate(archives):
            root = parent / str(i)
            checked = unpack(archive, root)
            rows.append(_cost(root, checked))
        if not rows or len({r["study"] for r in rows}) != len(rows):
            raise ValueError("Provide each distinct study once")
        if html:
            dashboard.render(parent, html)
        if costs:
            with costs.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
    return {k: round(sum(row[k] for row in rows), 3) for k in rows[0] if k != "study"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("pack", help="verify and package one complete journal")
    save.add_argument("root", type=Path)
    save.add_argument("output", type=Path)
    read = commands.add_parser("verify", help="audit a journal without a provider or simulator")
    read.add_argument("archive", type=Path)
    read.add_argument("--extract", type=Path, help="retain the verified records in a new directory")
    group = commands.add_parser(
        "index", help="audit all journals, optionally rebuild the dashboard and costs"
    )
    group.add_argument("archives", type=Path, nargs="+")
    group.add_argument(
        "--html", type=Path, help="dashboard for the searches, excluding paired edits"
    )
    group.add_argument("--costs", type=Path, help="CSV including any paired edit studies")
    args = parser.parse_args()
    if args.action == "index":
        summary = index(args.archives, html=args.html, costs=args.costs)
    elif args.action == "pack":
        summary = pack(args.root, args.output)
    elif args.extract:
        summary = unpack(args.archive, args.extract)
    else:
        with tempfile.TemporaryDirectory() as temp:
            summary = unpack(args.archive, Path(temp) / "check")
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
