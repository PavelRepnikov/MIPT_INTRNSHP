"""Run the registered exporter, supplying only verified, unsaved duplicate text as needed."""

import argparse
import shutil
import tempfile
from pathlib import Path

from evaluator import sandbox
from search import logs, program

from . import analysis, protocol, runner


def duplicate(folder):
    """Assemble from the saved reply. Equal syntax can have different source bytes."""
    row = logs.read(folder / "decision.json")
    request = logs.read(folder / "request.json")
    response = logs.read(folder / "response.json")
    generation = response["generation"]
    slot = row["slot"]
    base = folder.parents[1]
    if (
        row["status"] != "duplicate"
        or row["trials"]
        or row["simulator_calls"] != 0
        or slot != request["slot"]
        or logs.folder(base, slot) != folder
        or logs.digest(request) != response["request"]
        or row["request_sha256"] != response["request"]
        or not generation
        or generation["finish_reason"] != "stop"
    ):
        raise ValueError("Unexpected duplicate record")
    prior = [logs.read(logs.folder(base, i) / "decision.json") for i in range(1, slot)]
    if not any(
        r.get("identity") == row["identity"] and r["status"] != "interrupted" for r in prior
    ):
        raise ValueError("No equivalent earlier source")
    edit = request.get("edit", {})
    anchor = None
    if edit:
        previous = edit["anchor"]
        if not 1 <= previous < slot:
            raise ValueError("Invalid duplicate anchor")
        anchor = sandbox.load_source(logs.folder(base, previous) / "program.py")
        if sandbox.identifier(anchor) != prior[previous - 1]["policy"]:
            raise ValueError("Changed duplicate anchor")
    result = program.validate(
        generation["source"],
        anchor=anchor,
        allowed=edit.get("allowed"),
        single=bool(edit.get("allowed")),
    )
    if result.identity != row["identity"] or sandbox.identifier(result.source) != row["policy"]:
        raise ValueError("Changed duplicate syntax or bytes")
    return result.source


def snapshot(root, destination, duplicates):
    """The registered writer needs only the slot files. Never alter the active journal."""
    for slots in (root / "search").glob("*/*/*/slots"):
        shutil.copytree(slots, destination / slots.relative_to(root))
    for job, slot in duplicates:
        folder = logs.folder(destination / "search" / job, slot)
        source = duplicate(folder)
        path = folder / "program.py"
        if path.exists():
            if path.read_bytes() != source:
                raise ValueError("Different duplicate program")
        else:
            with path.open("xb") as file:
                file.write(source)


def export(data, out, *, verify):
    duplicates = [
        (key, p["slot"])
        for key, search in data["search"].items()
        for p in search["proposals"]
        if p["status"] == "duplicate"
    ]
    if not duplicates:
        analysis.export(data, out, verify=verify)
        return
    from report.release import same_directory

    print("Recovering", len(duplicates), "duplicate sources for static counts only", flush=True)
    with tempfile.TemporaryDirectory() as work:
        scratch = Path(work)
        snapshot(protocol.ROOT, scratch, duplicates)
        target = scratch / "report" if verify else out
        analysis.write(data, scratch, target)
        if verify:
            same_directory(out, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    export(runner.run("test", audit=True), args.out, verify=args.verify)


if __name__ == "__main__":
    main()
