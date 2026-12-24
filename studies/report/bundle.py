"""Publish the sealed study as small, ordinary tar.xz parts and verify before restore.

No generated file is imported. Restores are staged in a new directory. A normal
study audit must subsequently reconstruct all decisions and stage seals.
"""

import argparse
import hashlib
import io
import json
import re
import tarfile
import tempfile
from pathlib import Path

from search import logs
from study import design, register, rehearsal, workflow

from .evidence import _PRIVATE

# Keep below typical Git hosting limits even when trajectories are hard to compress.
MAX_PART = 45 * 1024**2
BATCH = 192 * 1024**2
MAX_FILE = 16 * 1024**2
MAX_FILES = 400_000
MAX_RAW = 32 * 1024**3
_TASK = "(?:" + "|".join(map(re.escape, design.TASKS)) + ")"
_METHOD = "(?:" + "|".join(map(re.escape, design.METHODS)) + ")"
_JOB = rf"{_TASK}/[0-9]+/{_METHOD}"
_WRIST_STUDIES = (
    "peg-feedback-v1",
    "peg-feedback-removal-v1",
    "peg-feedback-archive-v1",
    "peg-deployment-v1",
    "peg-quartets-v1",
)
_WRIST_TASK = re.escape(design.PRIMARY[0])
_WRIST_JOB = rf"{_WRIST_TASK}/[0-9]+/(?:phase|wrist|fresh)"
_PATH = {
    "search": r"/slots/[0-9]{4}",
    "validation": r"/[0-9]+",
    "test": "",
    "development": r"/[0-9]+",
}
_EXTRA = {
    "search": "manifest.json",
    "validation": "selection.json",
    "test": None,
    "development": "manifest.json",
}


def allowed(stage, name, *, wrist=False):
    """Allow only the documented journal files in their exact directory positions."""
    if name == _EXTRA[stage]:
        return True
    if name in {f"{stage}/{n}.json" for n in ("cursor", "seal", "timing")}:
        return True
    if name == f"dispatch/{stage}/implementation.json":
        return True
    job = _WRIST_JOB if wrist else _JOB
    task = _WRIST_TASK if wrist else _TASK
    spec = rf"{stage}/{job}{_PATH[stage]}"
    if re.fullmatch(rf"dispatch/{spec}/batch-[0-9]{{3}}/(?:intent|complete|[0-9]+)\.json", name):
        return True
    if re.fullmatch(rf"{stage}/{task}/starts/[0-9]+\.bin", name):
        return True
    if re.fullmatch(rf"{spec}/[0-9]+\.json", name):
        return True
    if stage == "search":
        return bool(
            re.fullmatch(rf"{spec}/(?:(?:request|response|decision)\.json|program\.py)", name)
        )
    return bool(re.fullmatch(rf"{stage}/{job}/panel\.json", name))


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _bind(chain, name, data):
    if not 0 < len(data) <= MAX_FILE:
        raise ValueError(f"Unreasonable record size in {name}")
    if not name.endswith(".bin") and _PRIVATE.search(data):
        raise ValueError(f"Check private content in {name} before publishing")
    chain.update(name.encode("ascii") + b"\0" + hashlib.sha256(data).digest())


def _key(name):
    """Place the same scene and its dispatch evidence together for compression."""
    path = name.removeprefix("dispatch/").split("/")
    if len(path) < 5:
        return ("", "", "", "", "", name)
    stage, task, seed, method = path[:4]
    file = path[-1]
    numeric = file.removesuffix(".json").isdigit()
    slot = path[5] if stage == "search" else ""
    return (task, seed, file if numeric else "", slot, method, name)


def _paths(root, stage, *, wrist=False):
    for base in (root / stage, root / "dispatch" / stage):
        if base.is_symlink() or base.resolve() != root.resolve() / base.relative_to(root):
            raise ValueError("Unexpected link in bundle inputs")
        for path in base.rglob("*"):
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                raise ValueError(f"Unexpected link at {name}")
            if path.is_dir() or path.suffix == ".tmp":
                continue
            if not path.is_file() or not allowed(stage, name, wrist=wrist):
                raise ValueError(f"Unexpected journal file {name}")
            yield name
    if _EXTRA[stage]:
        yield _EXTRA[stage]


def _write(root, stage, tmp, names, records):
    file = tmp / f"{stage}-{len(records) + 1:03d}.tar.xz"
    total = 0
    chain = hashlib.sha256()
    with tarfile.open(file, "x:xz", format=tarfile.USTAR_FORMAT, preset=3) as tar:
        for name in names:
            path = root / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE:
                raise ValueError(f"Invalid record {name}")
            data = path.read_bytes()
            _bind(chain, name, data)
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
            total += len(data)
    if file.stat().st_size > MAX_PART:
        if len(names) < 2:
            raise ValueError("Cannot fit one record in a release part")
        file.unlink()  # Discard this temporary encoding only.
        at = len(names) // 2
        _write(root, stage, tmp, names[:at], records)
        _write(root, stage, tmp, names[at:], records)
        return
    records.append(
        {
            "name": file.name,
            "files": len(names),
            "bytes": total,
            "content_sha256": chain.hexdigest(),
            "compressed": file.stat().st_size,
            "sha256": _digest(file),
        }
    )


def _identity(root):
    manifest = logs.read(root / "manifest.json")
    identity = manifest["identity"]
    plan = identity["plan"]
    if identity["id"] == rehearsal.ID:
        if plan != rehearsal.plan():
            raise ValueError("Unexpected rehearsal plan")
    elif identity["id"] == "leader-check-v1":
        from . import rank_plan

        if plan != logs.read(rank_plan.PLAN):
            raise ValueError("Unexpected follow-up plan")
    elif identity["id"] == "kit-routing-v1":
        from . import route_plan

        if plan != logs.read(route_plan.PLAN):
            raise ValueError("Unexpected kit follow-up plan")
    elif identity["id"] == "peg-refit-v1":
        from . import refit_plan

        if plan != logs.read(refit_plan.PLAN):
            raise ValueError("Unexpected peg ablation plan")
    elif identity["id"] == "archive-race-v1":
        from . import race_plan

        if plan != logs.read(race_plan.PLAN):
            raise ValueError("Unexpected validation comparison plan")
    elif identity["id"] == "frame-cues-v1":
        from . import cue_plan

        if plan != logs.read(cue_plan.PLAN):
            raise ValueError("Unexpected frame cue comparison plan")
    elif identity["id"] == "peg-uptake-v1":
        from . import uptake_plan

        if plan != logs.read(uptake_plan.PLAN):
            raise ValueError("Unexpected peg archive intervention")
    elif identity["id"] == "selection-transfer-v1":
        from . import portability_plan

        if plan != logs.read(portability_plan.PLAN):
            raise ValueError("Unexpected validation transfer plan")
    elif identity["id"] == "peg-feedback-v1":
        from wrist import protocol

        if identity != protocol.identity(demo=False, runtime=False):
            raise ValueError("Unexpected camera feedback registration")
    elif identity["id"] == "peg-quartets-v1":
        from quartet import protocol

        if identity != protocol.identity(demo=False, runtime=False):
            raise ValueError("Unexpected quartet registration")
    elif identity["id"] == "peg-feedback-removal-v1":
        from wrist import probe

        if plan != logs.read(probe.PLAN) or identity["plan_commit"] != register.publication(
            probe.PLAN
        ):
            raise ValueError("Unexpected camera removal plan")
    elif identity["id"] == "peg-feedback-archive-v1":
        from wrist import census

        if plan != logs.read(census.PLAN) or identity["plan_commit"] != register.publication(
            census.PLAN
        ):
            raise ValueError("Unexpected pilot archive allocation")
    elif identity["id"] == "peg-deployment-v1":
        from wrist import deploy

        if plan != logs.read(deploy.PLAN) or identity["plan_commit"] != register.publication(
            deploy.PLAN
        ):
            raise ValueError("Unexpected deployment plan")
    elif identity["id"] == design.ID:
        lock = register.verify(history=True)
        if plan != lock["plan"] or identity["registration"] != logs.digest(lock):
            raise ValueError("Study or registration mismatch")
    else:
        raise ValueError("Unknown study")
    return {"study": identity["id"], "manifest": logs.digest(manifest)}


def pack(root, stage, directory):
    """Pack a sealed prefix while the next stage runs independently."""
    identity = _identity(root)
    supplementary = (
        "leader-check-v1",
        "kit-routing-v1",
        "peg-refit-v1",
        "archive-race-v1",
        "frame-cues-v1",
        "peg-uptake-v1",
        "selection-transfer-v1",
        "peg-feedback-removal-v1",
        "peg-feedback-archive-v1",
        "peg-deployment-v1",
    )
    if (identity["study"] in supplementary) != (stage == "development"):
        raise ValueError("Wrong release stage")
    seal = logs.read(root / stage / "seal.json")
    cursor = logs.read(root / stage / "cursor.json")
    if cursor["pending"] or any(seal[k] != v for k, v in cursor.items()):
        raise ValueError("Unsealed journal")
    records = []
    directory.mkdir(exist_ok=True, parents=True)
    if (directory / f"{stage}.json").exists() or any(directory.glob(f"{stage}-*.tar.xz")):
        raise FileExistsError("Use a new archive directory for this stage")
    with tempfile.TemporaryDirectory(dir=directory) as folder:
        tmp = Path(folder)
        batch = []
        size = 0
        wrist = identity["study"] in _WRIST_STUDIES
        for name in sorted(_paths(root, stage, wrist=wrist), key=_key):
            size += (root / name).stat().st_size
            batch.append(name)
            if size >= BATCH:
                _write(root, stage, tmp, batch, records)
                batch = []
                size = 0
        if batch:
            _write(root, stage, tmp, batch, records)
        listing = {"schema": 1, **identity, "stage": stage, "seal": seal, "parts": records}
        index = tmp / f"{stage}.json"
        logs.write(index, listing)
        for record in records:
            name = record["name"]
            (tmp / name).rename(directory / name)
        index.rename(directory / index.name)
    return _totals(records)


def _totals(records):
    return {
        "parts": len(records),
        **{k: sum(r[k] for r in records) for k in ("files", "bytes", "compressed")},
    }


def _read(directory, stage, record, seen, out, against, *, wrist=False):
    file = directory / record["name"]
    size = file.stat().st_size
    if (
        file.is_symlink()
        or not 0 < size <= MAX_PART
        or size != record["compressed"]
        or _digest(file) != record["sha256"]
    ):
        raise ValueError(f"Different archive part {file.name}")
    total = count = 0
    chain = hashlib.sha256()
    with tarfile.open(file, mode="r|xz") as tar:
        for info in tar:
            name = info.name
            if (
                not info.isfile()
                or not 0 < info.size <= MAX_FILE
                or not allowed(stage, name, wrist=wrist)
                or name in seen
                or len(seen) >= MAX_FILES
            ):
                raise ValueError(f"Unsafe or repeated journal member {name}")
            seen.add(name)
            total += info.size
            count += 1
            if count > record["files"] or total > record["bytes"]:
                raise ValueError("Part exceeds its index")
            data = tar.extractfile(info).read()
            _bind(chain, name, data)
            if against and (against / name).read_bytes() != data:
                raise ValueError(f"Different local record {name}")
            if out:
                dest = out / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    stream.write(data)
    if (count, total, chain.hexdigest()) != (
        record["files"],
        record["bytes"],
        record["content_sha256"],
    ):
        raise ValueError(f"Incorrect content in {file.name}")


def check(directory, *, stages=workflow.STAGES, out=None, against=None):
    seen = set()
    identity = None
    raw = 0
    results = {}
    for stage in stages:
        index = logs.read(directory / f"{stage}.json")
        parts = index["parts"]
        actual = {k: index[k] for k in ("study", "manifest")}
        if not identity:
            identity = actual
        if index["schema"] != 1 or actual != identity or index["stage"] != stage or not parts:
            raise ValueError("Mixed or incomplete stage manifests")
        expected = {f"{stage}-{i:03d}.tar.xz" for i in range(1, len(parts) + 1)}
        if {p.name for p in directory.glob(f"{stage}-*.tar.xz")} != expected:
            raise ValueError("Missing or unexpected archive parts")
        wrist = identity["study"] in _WRIST_STUDIES
        for idx, record in enumerate(parts, 1):
            raw += record["bytes"]
            if (
                record["name"] != f"{stage}-{idx:03d}.tar.xz"
                or record["bytes"] <= 0
                or raw > MAX_RAW
            ):
                raise ValueError("Unexpected part name or size")
            _read(directory, stage, record, seen, out, against, wrist=wrist)
        results[stage] = _totals(parts)
        for root in (out, against):
            if root:
                if (
                    _identity(root) != identity
                    or logs.read(root / stage / "seal.json") != index["seal"]
                ):
                    raise ValueError("Different source journal")
                if not set(_paths(root, stage, wrist=wrist)).issubset(seen):
                    raise ValueError("Bundle omitted local journal files")
    return results


def restore(directory, destination, *, development=False):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Restore only into a new directory")
    destination.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "journal"
        totals = check(
            directory, out=stage, stages=["development"] if development else workflow.STAGES
        )
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("A local run already exists")
        stage.rename(destination)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("pack", help="pack one sealed stage after study audit")
    save.add_argument("stage", choices=list(_PATH))
    save.add_argument("directory", type=Path)
    save.add_argument("--root", type=Path, default=register.ROOT)
    verify = commands.add_parser("verify", help="verify each byte without extracting code")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--against", type=Path)
    verify.add_argument("--stage", choices=list(_PATH))
    extract = commands.add_parser("restore", help="extract all stages into a new directory")
    extract.add_argument("directory", type=Path)
    extract.add_argument("destination", type=Path)
    extract.add_argument(
        "--development", action="store_true", help="Restore a separate development check"
    )
    args = parser.parse_args()
    if args.action == "pack":
        counts = pack(args.root, args.stage, args.directory)
    elif args.action == "verify":
        stages = [args.stage] if args.stage else workflow.STAGES
        counts = check(args.directory, stages=stages, against=args.against)
    else:
        counts = restore(args.directory, args.destination, development=args.development)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
