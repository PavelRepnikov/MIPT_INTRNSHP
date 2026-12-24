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


def _founders(root):
    """Collect identities after proposals() has checked all requests and raw replies."""
    for path in sorted((root / "searches").glob("*/*/*/checkpoint.json")):
        rows = logs.read(path)["history"]
        for row in rows:
            if row["operation"] != "initialize":
                continue
            f = logs.folder(path.parent, row["slot"])
            request = logs.read(f / "request.json")
            reply = logs.read(f / "response.json")["generation"]
            yield {
                "job": path.parent.relative_to(root / "searches").as_posix(),
                "slot": row["slot"],
                "prompt": logs.digest(request["body"]),
                "reply": hashlib.sha256(reply["source"].encode()).hexdigest(),
                "program": row.get("identity"),
                "status": row["status"],
            }


def _rotation(rows):
    """Require each search to contain three different prompts, balanced over slots."""
    jobs = {row["job"] for row in rows}
    prompts = {row["prompt"] for row in rows}
    positions = Counter((row["prompt"], row["slot"]) for row in rows)
    if not jobs or len(prompts) != 3 or len(rows) != 3 * len(jobs):
        raise ValueError("Unexpected number of founders")
    for job in jobs:
        selected = [r for r in rows if r["job"] == job]
        if {r["prompt"] for r in selected} != prompts or {r["slot"] for r in selected} != {1, 2, 3}:
            raise ValueError(f"{job} is missing a founder instruction or position")
    if any(positions[p, s] * 3 != len(jobs) for p in prompts for s in (1, 2, 3)):
        raise ValueError("Unequal rotation of founder instructions")
    return prompts


def _lineages(root):
    """Describe initial prompts and unequal follow-up budgets. Never pool pilot versions."""
    labels = ("center", "white_end", "independent")
    groups = {name: Counter() for name in labels}
    for path in sorted((root / "searches").glob("*/*/*/checkpoint.json")):
        history = logs.read(path)["history"]
        ancestry, solved = {}, set()
        for row in history:
            slot = row["slot"]
            folder = logs.folder(path.parent, slot)
            if row["operation"] == "initialize":
                prompt = logs.read(folder / "request.json")["body"]["messages"][-1]["content"]
                (name,) = [
                    k
                    for k, s in zip(labels, population.PEG_IDEAS, strict=True)
                    if prompt.endswith(s)
                ]
                entered = lifts = 0
                for t in row["trials"]:
                    episode = logs.read(folder / f"{t['seed']}.json")["episode"]
                    lifts += int("lifted" in episode["milestones"])
                    entered += int("entered" in episode["milestones"])
                groups[name].update(
                    founders=1,
                    evaluated=int(row["status"] == "evaluated"),
                    executed=len(row["trials"]),
                    lifted=lifts,
                    entered=entered,
                    founder_wins=row["successes"],
                )
            else:
                name = ancestry[row["parent"]]
                groups[name]["later_requests"] += 1
            ancestry[slot] = name
            groups[name]["all_search_wins"] += row["successes"]
            if row["successes"]:
                solved.add(name)
        for group in labels:
            groups[group]["winning_lineages"] += int(group in solved)
    return {name: dict(totals) for name, totals in groups.items()}


def cohort_origins(earlier, pilot, cohort):
    """Count collisions without discarding repeats or inferring provider randomness."""
    before = list(_founders(pilot))
    after = list(_founders(cohort))
    templates = _rotation(before)
    if templates != _rotation(after):
        raise ValueError("The new cohort received different founder prompts")
    previous_programs = {
        r["identity"]
        for root in earlier
        for path in (root / "searches").glob("*/*/*/checkpoint.json")
        for r in logs.read(path)["history"]
        if r.get("identity")
    }
    valid = [r["program"] for r in after if r["program"]]
    return {
        "matches_pilot_prompts": True,
        "per_prompt_and_slot": len(after) // 9,
        "template_hashes": sorted(templates),
        "requests": len(after),
        "status": dict(Counter(r["status"] for r in after)),
        "distinct_replies": len({r["reply"] for r in after}),
        "valid_sources": len(valid),
        "distinct_syntax_trees": len(set(valid)),
        "distinct_earlier_programs": len(previous_programs),
        "matching_earlier_trees": len(previous_programs.intersection(valid)),
        "by_instruction": _lineages(cohort),
    }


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
    if name in {"peg-entry", "peg-mechanism"}:
        plan = "FEASIBILITY_PLAN.md" if name == "peg-entry" else "MECHANISM_PLAN.md"
        path = Path("experiments") / plan
        if _file(commit, path) != (PROJECT / path).read_bytes():
            raise ValueError(f"{plan} differs from the original study plan")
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
    _git("merge-base", "--is-ancestor", revision, history + "^")
    if _file(history + "^", receipt.relative_to(PROJECT)) != receipt.read_bytes():
        raise ValueError("Predictions differ from the parent of the publication commit")
    if _file(history, journal.relative_to(PROJECT)) != journal.read_bytes():
        raise ValueError("Paired journal differs from its first publication")
    return history
