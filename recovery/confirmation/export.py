"""Export one record per fixed program and scene, including motion prefix digests."""

import argparse
import tempfile
from pathlib import Path

from experiments import records
from report.diagnostics import _json
from search import logs

from ..protocol import require
from ..transfer.export import table
from . import check
from . import design as d
from .observations import Study

OUTPUT = d.HERE / "results"


def observation(role, policy, index, seed, outcome, packet, prior):
    ep = (packet or {}).get("episode", {})
    fault = (packet or {}).get("fault") or {}
    n = len(ep["actions"]) if packet else None
    motion = prefix = None
    if packet:
        require(len(ep["state_hashes"]) == n + 1, "full recorded states")
        motion = logs.digest([ep["actions"], ep["state_hashes"]])
        if prior is not None:
            prefix = logs.digest([ep["actions"][:prior], ep["state_hashes"][: prior + 1]])
    return {
        "role": role,
        "policy": policy,
        "index": index,
        "scene": seed,
        "outcome": outcome,
        "steps": n,
        "exception": fault.get("exception"),
        "line": fault.get("line"),
        "layout": ep.get("layout_hash"),
        "reset": ep.get("reset_sensor_hash"),
        "motion": motion,
        "prefix": prefix,
        "record": logs.digest(packet) if packet else None,
    }


def observations(panels):
    """Parent first in this table. The randomized execution order stays in the receipt."""
    lengths = {}
    scenes = panels["parent"].scenes
    for role in d.ROLES:
        series = panels[role]
        require(series.scenes == scenes, "matched scene sequence")
        for i, (_, seed, value, packet) in enumerate(series.trials(), 1):
            if role == "parent":
                lengths[seed] = len(packet["episode"]["actions"]) if packet else None
            yield observation(role, series.policy, i, seed, value, packet, lengths[seed])


def build(study, output=OUTPUT, *, verify=False):
    if not verify and (output.exists() or output.is_symlink()):
        raise FileExistsError("Use a new confirmation directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        table(folder / "episodes.csv.xz", observations(study.panels))
        result = check.derive(folder)
        _json(folder / "summary.json", result)
        if verify:

            def files(path):
                return {f.name: records.file_hash(f) for f in path.iterdir()}

            require(files(folder) == files(output), "case results")
        else:
            folder.rename(output)
    require(check.verify(output) == result, "case verification")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = build(Study(), verify=args.verify)
    print("Observed complete repair", result["primary"])
