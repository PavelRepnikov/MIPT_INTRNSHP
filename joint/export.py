"""Generate the public CSV tables, model ideas, diagnosis and chosen source from raw evidence."""

import argparse
import json
import tempfile
from pathlib import Path

from evaluator import sandbox
from report.diagnostics import _csv
from search import logs

from . import design as d
from . import diagnose, finalists, ideas, policy, runner, summary
from .policy import Recipe, require

OUT = d.HERE / "results"


def transcript(root, stages):
    """Only the physical explanations and typed proposals are needed in the reader."""
    items = []
    for stage in ("propose", "refine"):
        data = stages[stage]["data"]
        groups = data["founders"] if stage == "propose" else [data["suggestions"]]
        for j, group in enumerate(groups, 1):
            for i, proposal in enumerate(group):
                tag = proposal["tag"]
                message = logs.read(root / stage / "calls" / f"{tag}.json")
                record = stages[stage]["calls"][tag]
                require(logs.digest(message) == record["digest"], "prompt evidence")
                answer = message["answer"]
                text = ""
                if proposal["status"] == "parsed":
                    reply = answer["source"].strip()
                    if reply.startswith("```json\n") and reply.endswith("```"):
                        reply = reply[8:-3].strip()
                    text = json.loads(reply)["idea"]
                items.append(
                    {
                        **proposal,
                        "stage": stage,
                        "group": j if stage == "propose" else None,
                        "focus": (ideas.FOCI if stage == "propose" else ideas.REFINE)[i],
                        "idea": text,
                        "input_tokens": record.get("input_tokens"),
                        "output_tokens": record.get("output_tokens"),
                    }
                )
    return items


def write(folder, plan, stages, items, mechanics, attempts, screening):
    tables, methods = summary.tables(plan, stages)
    tables["mechanics"] = mechanics
    tables["group_trials"] = attempts
    tables["screening"] = screening
    groups = tables["group_mechanics"] = finalists.summarize(attempts)
    for r, decision in zip(groups, tables["finalists"], strict=True):
        require(
            all(r[k] == decision[k] for k in ("group", "method", "slot", "wins"))
            and r["layouts"] == decision["starts"],
            "same validation winners",
        )
    recipe = stages["refine"]["data"]["choice"]["recipe"]
    source = policy.controller(Recipe(**recipe))
    result = stages["assessment"]["data"]
    require(
        sandbox.identifier(source) == result["policies"]["selected"]["policy"], "exported program"
    )
    for name, rows in tables.items():
        _csv(folder / f"{name}.csv", rows)
    with (folder / "controller.py.txt").open("xb") as file:
        file.write(source)
    logs.write(folder / "strategies.json", {"proposals": items})
    metadata = {
        "study": d.ID,
        "receipts": {name: logs.digest(r) for name, r in stages.items()},
        "methods": methods,
        "group_mechanics": groups,
        "choice": stages["refine"]["data"]["choice"],
        "diagnostics": diagnose.summarize(mechanics, recipe),
        "interaction": result["contrasts"]["grasp_by_refit"],
    }
    logs.write(folder / "summary.json", metadata)
    return metadata


def build(root, folder, history=True):
    for stage in d.STAGES:
        receipt = runner.verify_stage(root, stage, history)
        print(f"Checked {stage} · {receipt['executions']} executions", flush=True)
    plan, stages = summary.load()
    policies = stages["assessment"]["data"]["policies"]
    mechanics = list(diagnose.diagnose(root, plan["assessment"], policies))
    attempts = list(
        finalists.attempts(
            root, plan, stages["search"]["data"]["groups"], stages["assessment"]["data"]
        )
    )
    screening = list(finalists.screening(root, plan, stages["search"]["data"]["groups"]))
    return write(folder, plan, stages, transcript(root, stages), mechanics, attempts, screening)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    require(args.verify or not args.out.exists(), "empty export destination")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        folder = Path(tmp) / "results"
        folder.mkdir()
        info = build(args.root, folder, not args.no_history)
        if args.verify:
            require(
                {p.name: p.read_bytes() for p in folder.iterdir()}
                == {p.name: p.read_bytes() for p in args.out.iterdir()},
                "published exports",
            )
        else:
            folder.rename(args.out)
    print("Selected", info["choice"]["policy"])


if __name__ == "__main__":
    main()
