"""Extract costs from local, completed experiments without publishing their journals."""

import argparse
import json
from pathlib import Path

from experiments import records
from search import logs

from .edits import audit


def costs(runs):
    rows = {}
    for name in ("attachment", "insertion", "housing", "forward", "short"):
        manifest, result = records.results(runs / "experiments" / f"peg-{name}")
        u = result["usage"]
        calls = sum(u[k + "_calls"] for k in ("search", "validation", "research"))
        if (
            manifest["spec"]["id"] != f"peg-{name}"
            or manifest["spec"]["mode"] != "local"
            or calls != manifest["plan"]["budget"]["episodes"]
            or u["interrupted"]
            or u["live_calls"]
        ):
            raise ValueError(f"Expected a complete local run for peg-{name}")
        rows[name] = {
            "episodes": calls,
            "commands": u["steps"],
            "active_s": result["active_s"],
            "ik_calls": u["ik_calls"],
        }
    fixed = ["factorial", "edits"]
    if (runs / "peg-edits-continuation").is_dir():
        panel = audit(runs, verify=True)
        rows["edits"] = {
            "episodes": panel["charged"],
            "commands": panel["commands"],
            "active_s": panel["seconds_to_marker_plus_continuation"],
            "ik_calls": None,
        }
        fixed = ["factorial", "edits-verification"]
    for name in fixed:
        measured = logs.read(runs / f"peg-{name}" / "results.json")
        cells = list(measured["results"]["cells"].values())
        rows[name] = {
            "episodes": sum(c["episodes"] for c in cells),
            "commands": sum(c["actions"] for c in cells),
            "active_s": measured["session_s"],
            "ik_calls": None,
        }
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    print(json.dumps(costs(parser.parse_args().runs), indent=2))
