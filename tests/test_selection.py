"""Controller export recomputes validation selection without access to the simulator."""

import csv
from pathlib import Path

import pytest

from evaluator import sandbox
from evaluator import simulator as sim
from experiments import selection

PUBLISHED = Path(selection.__file__).parent / "results"
TABLES = sorted(PUBLISHED.glob("peg-*-runs.csv"))
JOB = f"{sim.PEG}/804/clearance"


@pytest.mark.parametrize("table", TABLES, ids=lambda p: p.stem)
def test_all_published_selections_reconstruct(table):
    with table.open() as stream:
        jobs = list(csv.DictReader(stream))
    assert jobs
    for job in jobs:
        key = f"{job['task']}/{job['seed']}/{job['method']}"
        assert sandbox.identifier(selection.from_tables(table, key)) == job["policy"]


def test_export_preserves_existing_files(tmp_path):
    table = PUBLISHED / "peg-forward-runs.csv"
    output = tmp_path / "new/controller.py"
    assert selection.export(table, JOB, output) == sandbox.identifier(output.read_bytes())
    original = output.read_bytes()
    with pytest.raises(FileExistsError):
        selection.export(table, JOB, output)
    assert output.read_bytes() == original
    with pytest.raises(ValueError, match="output"):
        selection.export(table, JOB, tmp_path / "data")
    with pytest.raises(ValueError, match="exactly one"):
        selection.from_tables(table, "../bad")


@pytest.mark.parametrize(
    ("file", "column", "value", "error"),
    [
        ("runs", "program", "1", "selection differs"),
        ("lineage", "grip_fraction", "0.20", "source differs"),
        ("runs", "policy", "altered", "source differs"),
        ("checkpoints", "checkpoint", "1", "validation checkpoints"),
        ("checkpoints", "episodes", "3", "validation checkpoints"),
    ],
)
def test_reject_inconsistent_selection(tmp_path, file, column, value, error):
    for name in ("runs", "lineage", "checkpoints"):
        rows = selection._rows(PUBLISHED / f"peg-forward-{name}.csv", JOB)
        if name == file:
            for row in rows:
                row[column] = value
        with (tmp_path / f"copy-{name}.csv").open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    with pytest.raises(ValueError, match=error):
        selection.from_tables(tmp_path / "copy-runs.csv", JOB)
