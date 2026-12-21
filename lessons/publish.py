"""Produce a compact sealed journal and transparent tables from the full archives."""

import argparse
import csv
import hashlib
import io
import json
import tempfile
from pathlib import Path

from discovery.design import check
from report.evidence import _PRIVATE
from search import logs

from . import analysis, evidence, journal, plan, probe, selection, study

OUT = plan.HERE / "results"


def compact(root):
    """The small journal contains all calls and seals but no image or trajectory dumps."""
    design = logs.read(plan.LOCK)["design"]
    paths = set().union(*(evidence.required(stage, design) for stage in evidence.PHASES))
    return {
        "registration": logs.digest(logs.read(plan.LOCK)),
        "files": {p: logs.read(root / p) for p in sorted(paths)},
    }


def csv_bytes(rows):
    file = io.StringIO(newline="")
    writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        check(list(row) == list(rows[0]), "stable table columns")
        check(
            all(
                not (isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")))
                for v in row.values()
            ),
            "no spreadsheet expressions",
        )
        writer.writerow(row)
    return file.getvalue().encode()


def json_bytes(item, *, short=False):
    data = {**item, "checksum": logs.digest(item)}
    style = {"separators": (",", ":")} if short else {"indent": 2}
    return (json.dumps(data, allow_nan=False, **style) + "\n").encode()


def outputs(root, measurements):
    check(
        logs.read(journal.RECEIPTS / "choices.json") == selection.document(root),
        "selection fixed before testing",
    )
    summary, tables = analysis.describe(root, measurements)
    data = {"journal.json": json_bytes(compact(root), short=True)}
    data.update({name + ".csv": csv_bytes(rows) for name, rows in tables.items()})
    summary["probe"] = logs.digest(measurements)
    summary["files"] = {name: hashlib.sha256(raw).hexdigest() for name, raw in data.items()}
    data["summary.json"] = json_bytes(summary)
    for name, raw in data.items():
        check(not _PRIVATE.search(raw), "public " + name)
    return data


def write(files, dest):
    check(not dest.exists() and not dest.is_symlink(), "new results directory")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "results"
        folder.mkdir()
        for name, raw in files.items():
            (folder / name).write_bytes(raw)
        folder.rename(dest)


def verify(files, dest):
    check(set(files) == {path.name for path in dest.iterdir()}, "all results files")
    for name, raw in files.items():
        check((dest / name).read_bytes() == raw, "recomputed " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--without-git", action="store_true")
    args = parser.parse_args()
    study.execute(args.root, history=not args.without_git)
    data = outputs(args.root, logs.read(probe.OUT))
    if args.write:
        write(data, args.output)
    verify(data, args.output)
    print({name: len(raw) for name, raw in data.items()})


if __name__ == "__main__":
    main()
