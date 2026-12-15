"""Freeze a post hoc ablation of two public measurements in existing peg programs."""

import argparse
import ast
import itertools
import random
from pathlib import Path

from benchmarks import splits
from evaluator import protocol, sandbox
from evaluator import simulator as sim
from experiments import records
from search import logs
from study import design, register, workflow

from . import rank_plan

ID = "peg-refit-v1"
ROOT = design.PROJECT / "runs" / ID
PLAN = Path(__file__).parent / "refit" / "plan.json"
TASK = sim.PEG
SEED = 2026121503
CAP = 8400
MASKS = {
    "full": (),
    "hide_peg": ("track_peg",),
    "hide_opening": ("peg_opening",),
    "hide_both": ("track_peg", "peg_opening"),
}


def place(source):
    definitions = [
        f for f in ast.parse(source).body if isinstance(f, ast.FunctionDef) and f.name == "place"
    ]
    if len(definitions) != 1:
        raise ValueError("Require one placement body")
    return definitions[0]


def calls(source):
    """AST columns count UTF-8 bytes. Do not format or evaluate generated code."""
    fn = place(source)
    offsets = [0] + [i + 1 for i, char in enumerate(source) if char == 10]
    ranges = []
    for statement in fn.body:
        for node in ast.walk(statement):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            helper = node.func
            if helper.attr not in MASKS["hide_both"]:
                continue
            if not isinstance(helper.value, ast.Name) or helper.value.id != "robot":
                raise ValueError("Unexpected receiver for a camera measurement")
            start = offsets[node.lineno - 1] + node.col_offset
            end = offsets[node.end_lineno - 1] + node.end_col_offset
            ranges.append((start, end, helper.attr))
    ranges.sort()
    if any(a[1] > b[0] for a, b in itertools.pairwise(ranges)):
        raise ValueError("Nested measurement calls")
    return ranges


def variants(source):
    ranges = calls(source)
    results = {}
    for name, hidden in MASKS.items():
        data = source
        for start, end, helper in reversed(ranges):
            if helper in hidden:
                data = data[:start] + b"(" + data[start:end] + b", None)[1]" + data[end:]
        if len(data) > protocol.MAX_SOURCE:
            raise ValueError("Oversize transformed program")
        ast.parse(data)
        results[name] = data
    return results


def other_functions(source):
    tree = ast.parse(source)
    tree.body = [f for f in tree.body if not (isinstance(f, ast.FunctionDef) and f.name == "place")]
    return ast.dump(tree)


def layouts():
    excluded = set(logs.read(rank_plan.PLAN)["panels"][TASK])
    scenes = sorted(set(range(splits.DEVELOPMENT_END)) - excluded)
    if len(scenes) != 108 or any(
        set(scenes).intersection(p) for p in design.main_plan()["panels"][TASK].values()
    ):
        raise ValueError("Development layouts overlap another panel")
    return scenes


def read(root, key, slot):
    decision = logs.read(logs.folder(root / "search" / key, slot) / "decision.json")
    source = sandbox.load_source(workflow.program_path(root, key, slot))
    if (
        decision["slot"] != slot
        or decision["status"] != "evaluated"
        or decision["policy"] != sandbox.identifier(source)
    ):
        raise ValueError(f"Unverified original program {key}/{slot}")
    return decision, source


def references(root, job, selection):
    choice = selection["programs"][job.key]
    row, src = read(root, job.key, choice["slot"])
    if row["policy"] != choice["policy"]:
        raise ValueError("Different selection")
    yield "selected", row["slot"], src
    if job.condition == "phase" and row.get("edit", {}).get("allowed") == "place":
        anchor = row["edit"]["anchor"]
        old, before = read(root, job.key, anchor)
        if (
            anchor >= row["slot"]
            or row["changed"] != ["place"]
            or other_functions(before) != other_functions(src)
        ):
            raise ValueError("Unexpected change outside placement")
        yield "parent", old["slot"], before


def derive(root=register.ROOT):
    selection = logs.read(register.SELECTION)
    register.check_selection(selection)
    if selection != logs.read(root / "selection.json") or any(
        selection[stage] != logs.read(root / stage / "seal.json")
        for stage in ("search", "validation")
    ):
        raise ValueError("Different search or selection")
    scenes = layouts()
    programs = []
    distinct = {}
    for job in design.jobs(design.main_plan()):
        if job.task != TASK or job.condition not in rank_plan.METHODS:
            continue
        for role, slot, src in references(root, job, selection):
            choices = {k: sandbox.identifier(v) for k, v in variants(src).items()}
            programs.append(
                {
                    "job": job.key,
                    "repetition": job.repetition,
                    "role": role,
                    "slot": slot,
                    "calls": [name for _, _, name in calls(src)],
                    "conditions": choices,
                }
            )
            for condition, policy in choices.items():
                distinct.setdefault(
                    policy,
                    {
                        "job": job.key,
                        "source_slot": slot,
                        "original": choices["full"],
                        "condition": condition,
                        "policy": policy,
                    },
                )
    schedule = list(distinct.values())
    random.Random(SEED).shuffle(schedule)
    # A separate path per variant, including variants of the same search slot.
    for index, item in enumerate(schedule, 1):
        item["slot"] = index
    episodes = len(scenes) * len(schedule)
    if episodes > CAP or sum(p["role"] == "selected" for p in programs) != 60:
        raise ValueError("Unexpected assignment count")
    return {
        "study": ID,
        "scope": "post hoc development experiment",
        "selection_sha256": logs.digest(selection),
        "test_seal": logs.read(root / "test" / "seal.json"),
        "plan_sha256": records.file_hash(PLAN.with_name("README.md")),
        "code_sha256": records.file_hash(Path(__file__)),
        "seed": SEED,
        "panels": {TASK: scenes},
        "programs": programs,
        "schedule": schedule,
        "max_requests": 0,
        "max_episodes": CAP,
        "episodes": episodes,
    }


def frozen():
    if logs.read(PLAN) != derive():
        raise ValueError("Changed development intervention")
    for path in (PLAN, PLAN.with_name("README.md"), Path(__file__).resolve()):
        register.publication(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    args = parser.parse_args()
    if args.action == "freeze":
        if PLAN.exists() or ROOT.exists():
            raise ValueError("Freeze once before collection")
        logs.write(PLAN, derive())
    else:
        frozen()
    data = logs.read(PLAN)
    print(len(data["schedule"]), "distinct policies,", data["episodes"], "assigned episodes")


if __name__ == "__main__":
    main()
