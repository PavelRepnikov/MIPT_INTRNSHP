"""Make a compact journal, assignment tables and summary from sealed raw evidence."""

import argparse
import hashlib
from pathlib import Path

from discovery.design import check
from lessons import publish as files
from report.evidence import _PRIVATE
from search import logs

from . import analysis, evidence, plan, study

OUT = plan.HERE / "results"


def compact(root):
    paths = set().union(*(evidence.fixed(phase) for phase in plan.PHASES))
    return {
        "registration": logs.digest(logs.read(plan.LOCK)),
        "files": {path: logs.read(root / path) for path in sorted(paths)},
    }


def outputs(root):
    summary, rows = analysis.describe(root)
    result = {"journal.json": files.json_bytes(compact(root), short=True)}
    for name, data in rows.items():
        result[name + ".csv"] = files.csv_bytes(data)
    summary["files"] = {name: hashlib.sha256(data).hexdigest() for name, data in result.items()}
    result["summary.json"] = files.json_bytes(summary)
    for name, raw in result.items():
        check(not _PRIVATE.search(raw), "public " + name)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--without-git", action="store_true")
    args = parser.parse_args()
    if not args.without_git:
        plan.history("test")
    study.execute(args.root, history=not args.without_git)
    data = outputs(args.root)
    if args.write:
        files.write(data, args.output)
    files.verify(data, args.output)
    print({name: len(raw) for name, raw in data.items()})


if __name__ == "__main__":
    main()
