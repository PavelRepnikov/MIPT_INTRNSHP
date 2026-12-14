"""Audit live proposal origins and check recorded revisions using local Git objects."""

import hashlib
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from experiments import config
from search import engine, logs, population

PROJECT = Path(__file__).resolve().parents[1]


def proposals(root, manifest):
    """Regenerate every request and parsed candidate without executing model-supplied code."""
    plan = config.build(manifest["spec"])
    if plan.spec["mode"] != "live" or manifest["git"]["dirty"] is not False:
        raise ValueError("Expected live discovery from a clean checkout")
    counts = Counter()
    for job in plan.jobs:
        path = root / "searches" / job.key
        history = logs.read(path / "checkpoint.json")["history"]
        with tempfile.TemporaryDirectory() as work:
            for slot, row in enumerate(history, 1):
                prefix = history[: slot - 1]
                folder = logs.folder(path, slot)
                request = engine._request(path, job.config, prefix)
                if request != logs.read(folder / "request.json") or row["origin"] != "live":
                    raise ValueError(f"{job.key}/{slot} has a different request or source")
                reply = logs.read(folder / "response.json")
                if reply["request"] != logs.digest(request):
                    raise ValueError("Response belongs to another request")
                # _prepare can write source. Use a disposable tree where every
                # anchor program has itself been rebuilt from a previous reply.
                scratch = logs.folder(Path(work), slot)
                scratch.mkdir(parents=True)
                decision, source = engine._prepare(
                    scratch,
                    request,
                    reply["generation"],
                    prefix,
                    patches=job.config.prompt_profile in population.PATCH_PROFILES,
                )
                for key in ("usage", "policy", "identity", "changed"):
                    if decision.get(key) != row.get(key):
                        raise ValueError(f"{job.key}/{slot} mismatched {key}")
                saved = folder / "program.py"
                if source is None:
                    if (
                        saved.exists()
                        or row["status"] != decision["status"]
                        or row["diagnostic"] != decision["diagnostic"]
                    ):
                        raise ValueError(f"{job.key}/{slot} inconsistent proposal rejection")
                elif saved.read_bytes() != source:
                    raise ValueError(f"{job.key}/{slot} stored program differs from reply")
                counts["requests"] += 1
                counts["programs"] += int(source is not None)
                counts["founder_requests"] += int(row["operation"] == "initialize")
            if len(history) != job.config.slots:
                raise ValueError("Unexpected search length")
    return dict(counts)


def _git(*args):
    return subprocess.check_output(["git", "-C", PROJECT, *args])


def _file(commit, path):
    return _git("show", f"{commit}:{path}")


def verify_version(manifest):
    """Recompute the original code fingerprints from the commit, never importing old code."""
    commit = manifest["git"]["commit"]
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Missing or invalid Git commit")
    name = manifest["spec"]["id"]
    design = json.loads(_file(commit, f"experiments/configs/{name}.json"))
    if design != manifest["spec"]:
        raise ValueError(f"Different planned settings for {name}")
    files = _git("ls-tree", "-r", "--name-only", commit).decode().splitlines()
    extra = {"benchmarks/deepseek.py", "benchmarks/splits.py", "benchmarks/splits.json", "uv.lock"}
    search, manager = {}, {}
    for path in files:
        if path in extra or (path.startswith(("evaluator/", "search/")) and path.endswith(".py")):
            search[path] = hashlib.sha256(_file(commit, path)).hexdigest()
        if Path(path).parent == Path("experiments") and path.endswith(".py"):
            manager[Path(path).name] = hashlib.sha256(_file(commit, path)).hexdigest()
    actual = {
        "search": logs.digest(search),
        "manager": logs.digest(manager),
        "dependencies": search["uv.lock"],
        "splits": search["benchmarks/splits.json"],
    }
    if actual != manifest["code"]:
        raise ValueError(f"Source tree disagrees with {commit}")
    return commit


def check_order(design, receipt, journal):
    """Check that the prospective design and prediction file preceded the result in Git."""
    revision = json.loads(receipt.read_text())["collection_revision"]
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("Invalid collection revision")
    if _file(revision, design.relative_to(PROJECT)) != design.read_bytes():
        raise ValueError("Paired design differs from the collection commit")
    history = (
        _git("log", "-1", "--diff-filter=A", "--format=%H", "--", journal.relative_to(PROJECT))
        .decode()
        .strip()
    )
    if not history:
        raise ValueError("Missing publication commit for the paired results")
    if _file(history + "^", receipt.relative_to(PROJECT)) != receipt.read_bytes():
        raise ValueError("Predictions differ from the parent of the publication commit")
    return history
