"""Examine repeated source rejections and the first closing command, never used for search."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from discovery import collect
from discovery.design import check
from search import logs

from . import _bindings, journal, plan

OUT = plan.HERE / "diagnostics.json"


def locations(text, *, helpers=False):
    """The host sees a bounded list of positions, and never executes model source."""
    try:
        job = subprocess.run(
            [sys.executable, "-IBS", _bindings.__file__, *(["--helpers"] if helpers else [])],
            env={},
            input=text.encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=4,
            check=False,
        )
    except subprocess.TimeoutExpired:
        if helpers:
            raise
        return []
    if job.returncode:
        check(not helpers, "could not inspect an admitted module")
        return []
    return json.loads(job.stdout)


def explain(text, problem):
    """A possible future diagnostic. Keep the existing parser and its decision unchanged."""
    if not problem.endswith(" is provided by the worker and cannot be rebound"):
        return []
    symbol = problem.split()[0]
    points = []
    for site in locations(text):
        if site["symbol"] != symbol:
            continue
        where = f"Line {site['line']} (UTF-8 byte {site['column']})"
        if site["kind"] == "parameter":
            message = f"{where}: parameter {symbol} hides the supplied {symbol}. This name is reserved in every function signature. Use a distinct local name or read the supplied name directly."
        else:
            message = f"{where}: {site['kind']} binds {symbol}. This name is supplied by the worker. Use a distinct local name."
        points.append({**site, "message": message})
    return points


def first_close(result):
    if not result:
        return None
    for t, command in enumerate(result["episode"]["actions"]):
        if command[-1] < 0:
            return {"step": t, "hand_mm": result["hand"][t]}
    return None


def matched(pair):
    left, right = pair
    a, b = [r["episode"]["actions"] if r else None for r in pair]
    delta = collect.first_difference(a, b)
    closes = [first_close(r) for r in (left, right)]
    identical = None
    if all(closes):
        first, second = closes
        n = first["step"] + 1
        identical = first["step"] == second["step"] and a[:n] == b[:n]
    return {
        "closes": closes,
        "same_commands_through_close": identical,
        "first_difference": delta,
        "different_command": delta is not None and delta < min(len(a), len(b)),
    }


def readout(root):
    receipt = journal.receipt(root, "fork")
    invalid, paired, declined, helpers = [], [], [], []
    for i in journal.REPEATS:
        base = journal.folder(root, i)
        starts = logs.read(base / "manifest.json")["panels"]
        for task in plan.SPEC.tasks:
            for name, row in journal.proposals(base, task).items():
                key = {"repeat": i, "task": task, "name": name}
                if row["problem"]:
                    req = logs.read(base / "requests" / name / "request.json")
                    body = req["body"]["messages"][-1]["content"]
                    invalid.append(
                        {
                            **key,
                            "problem": row["problem"],
                            "already_shown": row["problem"] in body,
                            "bindings": explain(row["text"], row["problem"]),
                        }
                    )
                if row["versions"]:
                    for site in locations(row["text"], helpers=True):
                        helpers.append({**key, **site})
                reuse = row.get("reuse", {})
                if reuse.get("status") not in {"paired", "declined"} or len(row["versions"]) < 2:
                    continue
                observations = []
                for idx, seed in enumerate(starts[task]["train"]):
                    trials = [
                        logs.read(journal.episode_path(base, "fork", task, v["policy"], seed))
                        for v in row["versions"][:2]
                    ]
                    observation = matched([x["result"] for x in trials])
                    check(
                        observation["first_difference"] == row["first_move_diff"][0][idx],
                        "switch time",
                    )
                    observations.append(
                        {"index": idx, "records": [logs.digest(r) for r in trials], **observation}
                    )
                if reuse["status"] == "paired":
                    paired.append({**key, "source": reuse["source"], "pairs": observations})
                else:
                    declined.append(
                        {**key, "mentions": reuse["peer_ids_in_claim"], "pairs": observations}
                    )
    return {
        "fork": receipt,
        "rejections": invalid,
        "paired": paired,
        "declined": declined,
        "unread_helpers": helpers,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = readout(args.root)
    if args.write:
        check(not OUT.exists(), "new diagnostic file")
        logs.write(OUT, data)
    check(logs.read(OUT) == data, "same training episodes and source sites")
    print(
        "Rejected",
        len(data["rejections"]),
        "localized",
        sum(bool(r["bindings"]) for r in data["rejections"]),
    )
    for x in data["paired"]:
        print(
            x["repeat"],
            x["name"],
            "equal commands through first close",
            sum(r["same_commands_through_close"] is True for r in x["pairs"]),
            "of",
            sum(r["same_commands_through_close"] is not None for r in x["pairs"]),
        )


if __name__ == "__main__":
    main()
