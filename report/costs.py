"""Extract costs from local, completed experiments without publishing their journals."""

import argparse
import json
from pathlib import Path

from experiments import records
from search import logs

from . import opening
from .build import DATA
from .edits import audit
from .repeat import compare


def costs(runs):
    rows = {}
    for name in (
        "attachment",
        "insertion",
        "housing",
        "forward",
        "short",
        "adaptive-forward",
        "adaptive-short",
    ):
        manifest, result = records.results(runs / "experiments" / f"peg-{name}")
        u = result["usage"]
        calls = sum(u[k + "_calls"] for k in ("search", "validation", "research"))
        if (
            manifest["spec"]["id"] != f"peg-{name}"
            or manifest["spec"]["mode"] != "local"
            or calls != manifest["plan"]["budget"]["episodes"]
            or u["interrupted"]
            or result.get("partial_time")
            or u["live_calls"]
        ):
            raise ValueError(f"Expected a complete local run for peg-{name}")
        rows[name] = {
            "episodes": calls,
            "commands": u["steps"],
            "active_s": result["active_s"],
            "ik_calls": u["ik_calls"],
        }
    interrupted = runs / "interrupted" / "peg-adaptive-forward"
    if interrupted.exists():
        incident = logs.read(DATA / "peg-adaptive-interruption.json")
        if compare(runs) != logs.read(DATA / "peg-adaptive-recovery.json"):
            raise ValueError("The original forward verification changed")
        manifest, result = records.results(interrupted)
        usage = result["usage"]
        rows["adaptive-interrupted"] = {
            "episodes": manifest["plan"]["budget"]["episodes"],
            "commands": usage["steps"],
            "active_s": incident["seconds_to_last_marker"] + result["active_s"],
            "ik_calls": usage["ik_calls"],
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
    if (runs / "peg-reobserve-verification").is_dir():
        full = opening.check_full(runs / "peg-reobserve-verification")
        rows["reobserve"] = opening.compare(runs, full)
        fixed.append("reobserve-verification")
    else:
        opening.check_full(runs / "peg-reobserve")
        fixed.append("reobserve")
    opening.check_full(runs / "peg-square", square=True)
    fixed.append("square")
    for name in fixed:
        root = runs / f"peg-{name}"
        measured = logs.read(root / "results.json")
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
