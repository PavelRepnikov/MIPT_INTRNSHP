"""Reapply the preceding pilot's CPU diagnostic to the sealed assembly training sample."""

import argparse
from pathlib import Path

from discovery import runtime as observer
from discovery.design import check
from evaluator import sandbox
from experiments import records
from lessons import journal, replay, runtime, tables
from search import logs
from study import register

from . import evidence, markers, plan

SCOPE = plan.HERE / "RUNTIME_RU.md"
OUT = plan.HERE / "runtime.json"


def frozen():
    return plan.RECEIPTS / "runtime.json"


def choose(root):
    stamp = evidence.chain(root, "fork")
    rows = [
        item
        for i in evidence.REPEATS
        for stage in ("prefix", "fork")
        for item in tables.assignments(root, i, "assembly", stage)
    ]
    return {
        "fork": stamp,
        "plan": records.file_hash(SCOPE),
        "code": records.file_hash(Path(__file__)),
        "observer": records.file_hash(Path(observer.__file__)),
        "sampling": records.file_hash(Path(runtime.__file__)),
        "cpu_limit": sandbox.CPU_SECONDS,
        "attempts": len(rows),
        "lost": sum(row["worker_error"] == "CandidateExited" for row in rows),
        "jobs": list(runtime.choose(rows)),
    }


def freeze(root, data):
    path = frozen()
    check(
        not path.exists()
        and not path.is_symlink()
        and not (plan.RECEIPTS / "validation.json").exists()
        and not any((journal.folder(root, i) / "validation").exists() for i in evidence.REPEATS),
        "timing sample before validation",
    )
    plan.history("fork")
    register.publication(SCOPE)
    register.publication(Path(__file__).resolve())
    logs.write(path, data)


def order():
    markers.order()
    check(
        register.publication(frozen()) == register.publication(markers.saved()),
        "timing sample and auxiliary choices published together",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--without-git", action="store_true")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--work", type=Path)
    action.add_argument("--freeze", action="store_true")
    action.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.without_git and not args.verify:
        parser.error("--without-git only applies to --verify")
    data = choose(args.root)
    if args.freeze:
        freeze(args.root, data)
    check(data == logs.read(frozen()), "unchanged CPU sample")
    print("Selected", len(data["jobs"]), "cases from", data["attempts"], "training assignments")
    if args.freeze:
        return
    if not args.without_git:
        order()
    identity = {"training": logs.digest(data), "test": evidence.chain(args.root, "test")}
    cases = list(runtime.jobs(args.root, data))
    if args.work:
        register.publication(plan.RECEIPTS / "test.json")
        check(not args.output.exists() and not args.output.is_symlink(), "new timing report")
        logs.write(args.output, runtime.measure(args.root, args.work, cases, identity))
    result = logs.read(args.output)
    replay.timer_ok(result["timing"])
    check(
        all(result[key] == value for key, value in identity.items()), "same test and timing sample"
    )
    check(result["summary"] == runtime.compare(cases, result["cases"]), "all CPU observations")
    print(result["summary"])


if __name__ == "__main__":
    main()
