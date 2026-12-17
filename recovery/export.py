"""Rebuild paired tables and the registered estimates from the audited journal."""

import argparse
import json
import lzma
import tempfile
from collections import Counter
from pathlib import Path

from evaluator import simulator as sim
from experiments import records
from report.diagnostics import _csv, _json
from report.evidence import _PRIVATE
from search import logs, program

from . import changes, metrics, panels
from . import protocol as p
from .observations import Study
from .protocol import require

OUTPUT = p.HERE / "results"


def availability(flags):
    if not flags:
        return "unknown"
    if flags["target"]:
        return "default"
    return "alternate" if flags["square"] else "neither"


def layouts(study):
    """The camera helpers run here on already sealed assessment frames."""
    survey = study.data["survey"]
    readings = {r["seed"]: r for r in survey["measurements"]}
    lookup = {s: i for i, group in enumerate(survey["panels"], 1) for s in group}
    held = dict(zip(study.scenes, study.data["test"]["layouts"], strict=True))
    for stage, seeds in (("survey", study.plan["survey"]), ("test", study.scenes)):
        for i, scene in enumerate(seeds, 1):
            file = study.root / stage / sim.PEG / "starts" / f"{scene}.bin"
            layout = readings.get(scene, {}).get("layout") if stage == "survey" else held[scene]
            sample = panels.frame(file) if layout else {}
            flags = sample.get("available", {})
            if stage == "survey" and layout:
                require(
                    all(readings[scene][k] == v for k, v in sample.items()), "public measurement"
                )
            yield {
                "stage": stage,
                "index": i,
                "scene": scene,
                "panel": lookup.get(scene),
                "layout": layout,
                "reset": sample.get("reset"),
                "sensor": sample.get("sensor"),
                **{k: int(flags[k]) if flags else None for k in panels.FLAGS},
                "availability": availability(flags),
            }


def label(study, slot, arm):
    pair = study.pairs.get(slot)
    return {
        "pair": list(study.pairs).index(slot) + 1 if pair else None,
        "slot": slot,
        "arm": arm,
        "panel": study.data["survey"]["assignments"][slot - 1] + 1,
        "idea": study.plan["instructions"][slot - 1],
    }


def proposals(study, destination):
    """Include every reply, including invalid drafts, as inert text for inspection."""
    rows, sources = [], {}
    priority = {slot: i for i, slot in enumerate(study.plan["priority"], 1)}
    for (slot, arm), row in study.rows.items():
        parent = arm == "parent"
        stage = "parents" if parent else "repairs"
        series = study.series(stage, slot, arm)
        req = logs.read(series.folder / "request.json")
        reply = logs.read(series.folder / "response.json")
        gen = reply["generation"] or {}
        require(
            logs.digest(req) == row["request"] == reply["request"]
            and logs.digest(req["body"]) == row["body"],
            "reply binding",
        )
        src = program.definitions(series.program.read_bytes()).decode() if row["policy"] else None
        name = f"{slot:04}/{arm}"
        pair = study.pairs.get(slot)
        sources[name] = {
            "request": req,
            "generation": reply["generation"],
            "definitions": src,
            "feedback": [t["feedback"] for t in row["trials"]],
        }
        usage = row["usage"] or {}
        rows.append(
            {
                "order": len(rows) + 1,
                "stage": stage,
                **label(study, slot, arm),
                "priority": priority[slot],
                "eligible": int(slot in study.data["parents"]["eligible"]),
                "edit_position": pair["order"].index(arm) + 1 if not parent else None,
                "test_position": pair["test_order"].index(arm) + 1 if pair else None,
                "origin": row["origin"],
                "model": gen.get("model"),
                "finish": gen.get("finish_reason"),
                "bytes": row["bytes"],
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "seconds": usage.get("seconds"),
                "status": row["status"],
                "reason": row["reason"],
                "request": row["request"],
                "body": row["body"],
                "parent": req["parent"],
                "policy": row["policy"],
                "syntax": row["syntax"],
                "changed": " ".join(row["changed"]),
                "gate": study.gates[slot][arm] if not parent else None,
                "source": name,
            }
        )
    (destination.parent / "driver.py.txt").write_text(program.DRIVER)
    raw = json.dumps(sources, separators=(",", ":"), allow_nan=False).encode()
    require(not _PRIVATE.search(raw), "public source file")
    with lzma.open(destination, "xb", preset=3) as stream:
        stream.write(raw)
    return rows


def episode(study, series, pair, trial, readings):
    path, scene, outcome, item = trial
    rec = item or {}
    ep = rec.get("episode", {})
    actions = ep.get("actions", [])
    info = readings[scene]
    if item:
        require(
            info["layout"] == ep["layout_hash"] and info["sensor"] == ep["reset_sensor_hash"],
            "reset identity",
        )
    return {
        "pair": pair,
        "slot": series.slot,
        "arm": series.arm,
        "index": series.scenes.index(scene) + 1,
        "scene": scene,
        "availability": info["availability"],
        "policy": series.policy,
        "outcome": outcome,
        "fault": int(outcome in metrics.ERRORS),
        "exception": rec.get("fault", {}).get("exception"),
        "line": rec.get("fault", {}).get("line"),
        "steps": len(actions) if item else None,
        "arm_steps": changes.arm_steps(actions) if item else None,
        **{k: ep.get("milestones", {}).get(k) for k in changes.FLAGS},
        "diagnosis": rec.get("diagnosis", {}).get("reason"),
        "elapsed_s": ep.get("elapsed_s"),
        "policy_s": ep.get("policy_s"),
        "rounded_channels": rec.get("capture", {}).get("rounded_channels"),
        "raw": path.relative_to(study.root).as_posix() if outcome != "unavailable" else None,
    }


def trials(study, readings):
    challenge, test, comparison = [], [], []
    for role in ("parents", "repairs"):
        for slot, arm in study.order(role):
            series = study.series(role, slot, arm)
            pair = label(study, slot, arm)["pair"]
            for trial in series.trials():
                challenge.append(episode(study, series, pair, trial, readings))
    for i, slot in enumerate(study.pairs, 1):
        series = [study.series("test", slot, arm) for arm in p.OPTIONS]
        for group in zip(*(s.trials() for s in series), strict=True):
            rows = [episode(study, s, i, t, readings) for s, t in zip(series, group, strict=True)]
            test.extend(rows)
            for row, raw in zip(rows[1:], group[1:], strict=True):
                gate = study.gates[slot][row["arm"]]
                comparison.append(changes.comparison(rows[0], row, group[0][-1], raw[-1], gate))
    require(
        (len(challenge), len(test)) == (study.budget["diagnostic"], study.budget["assessment"]),
        "trial counts",
    )
    for stage, rows in (
        ("parents", [r for r in challenge if r["arm"] == "parent"]),
        ("repairs", [r for r in challenge if r["arm"] != "parent"]),
        ("test", test),
    ):
        counts = study.data[stage]["executions"]
        require(
            sum(r["steps"] is not None for r in rows) == counts.get("episodes", 0)
            and sum(r["steps"] or 0 for r in rows) == counts.get("actions", 0)
            and sum(r["outcome"] == "success" for r in rows) == counts.get("native", 0),
            "execution totals",
        )
    return challenge, test, comparison


def tally(key, outcomes):
    return {
        key + "_wins": outcomes.count("success"),
        key + "_faults": sum(o in metrics.ERRORS for o in outcomes),
        key + "_missing": sum(o in metrics.MISSING for o in outcomes),
    }


def paired_rows(study, blocks):
    for b in blocks:
        slot = b["slot"]
        parent = b["test"]["parent"]
        for arm in p.OPTIONS:
            proposal = study.rows[slot, arm]
            gate = b["gate"].get(arm, "original")
            direct = b["test"][arm]
            use = arm if gate == "adopt" else "parent"
            post = b["test"][use]
            yield {
                **label(study, slot, arm),
                "partial": int(b["partial"]),
                "missing_target": int(b["missing_target"]),
                "status": proposal["status"],
                "gate": gate,
                "use": use,
                "positions": len(post),
                "phases_changed": len(proposal["changed"]),
                **changes.ability(parent, direct),
                **tally("challenge", b["diagnostic"][arm]),
                **tally("direct", direct),
                **tally("deployed", post),
                "gained": sum(
                    x != "success" and y == "success" for x, y in zip(parent, post, strict=True)
                ),
                "lost": sum(
                    x == "success" and y != "success" for x, y in zip(parent, post, strict=True)
                ),
                "cleared": sum(
                    x in metrics.ERRORS and y not in (*metrics.ERRORS, *metrics.MISSING)
                    for x, y in zip(parent, post, strict=True)
                ),
                "fault_to_win": sum(
                    x in metrics.ERRORS and y == "success"
                    for x, y in zip(parent, post, strict=True)
                ),
                "new_fault": sum(
                    x not in (*metrics.ERRORS, *metrics.MISSING) and y in metrics.ERRORS
                    for x, y in zip(parent, post, strict=True)
                ),
            }


def effects(result):
    for key in (
        "primary",
        "secondary",
        "ablation",
        "ablation_fault_reduction",
        "direct_success",
        *p.ARMS,
    ):
        item = result["vs_parent"][key] if key in p.ARMS else result[key]
        row = {
            "contrast": key + "_vs_parent" if key in p.ARMS else key,
            **{k: item[k] for k in ("left", "right", "effect_pp", "better", "tied", "worse")},
            "endpoint": "fault" if key in ("secondary", "ablation_fault_reduction") else "success",
            "primary_p": item["two_sided_p"] if key == "primary" else None,
        }
        for field in (
            "student_95_pp",
            "parent_bootstrap_pp",
            "crossed_bootstrap_pp",
            "omit_parent_pp",
            "omit_layout_pp",
            "interruption_bounds_pp",
        ):
            row[field + "_lo"], row[field + "_hi"] = item[field] or [None, None]
        yield row


def cost(rows):
    return {
        "assigned": len(rows),
        "dispatched": sum(r["origin"] == "live" for r in rows),
        "known_replies": sum(
            r["origin"] == "live" and r["output_tokens"] is not None for r in rows
        ),
        "status": dict(Counter(r["status"] for r in rows)),
        "finish": dict(Counter(r["finish"] or "unknown" for r in rows)),
        "changes": dict(Counter(f for r in rows for f in r["changed"].split())),
        **{k: sum(r[k] or 0 for r in rows) for k in ("input_tokens", "output_tokens", "seconds")},
    }


def describe(study, proposed, challenge, test):
    eligible = study.data["parents"]["eligible"]
    originals = [r for r in proposed if r["arm"] == "parent"]
    groups = {}
    for key in ("idea", "panel"):
        groups[key] = {}
        for value in sorted({r[key] for r in originals}):
            subset = [r for r in originals if r[key] == value]
            groups[key][str(value)] = {
                "assigned": len(subset),
                "accepted": sum(r["status"] == "accepted" for r in subset),
                "eligible": sum(r["eligible"] for r in subset),
                "selected": sum(bool(r["pair"]) for r in subset),
            }
    slots_with_wins = {
        r["slot"] for r in challenge if r["arm"] == "parent" and r["outcome"] == "success"
    }
    exceptions = {}
    for value, slots in (("eligible", eligible), ("selected", study.pairs)):
        trials = [r for r in challenge if r["arm"] == "parent" and r["slot"] in slots]
        names = {r["exception"] or "unknown" for r in trials if r["outcome"] == "policy_error"}
        exceptions[value] = {
            "parents": len(slots),
            "with_challenge_win": len(slots_with_wins.intersection(slots)),
            "exception_types": {
                name: len(
                    {
                        r["slot"]
                        for r in trials
                        if r["outcome"] == "policy_error" and (r["exception"] or "unknown") == name
                    }
                )
                for name in sorted(names)
            },
        }
    stages = {
        s: {
            k: v
            for k, v in values.items()
            if k
            in ("timing", "reset_attempts", "lost", "usage", "status", "executions", "dispatch")
        }
        for s, values in study.data.items()
    }
    for stage, rows in (
        ("parents", [r for r in challenge if r["arm"] == "parent"]),
        ("repairs", [r for r in challenge if r["arm"] != "parent"]),
        ("test", test),
    ):
        stages[stage]["outcomes"] = dict(Counter(r["outcome"] for r in rows))
    return {
        "by_arm": {arm: cost([r for r in proposed if r["arm"] == arm]) for arm in p.OPTIONS},
        "screen": groups,
        "exceptions": exceptions,
        "stages": stages,
    }


def derive(study, out):
    starts = list(layouts(study))
    readings = {r["scene"]: r for r in starts}
    require(len(readings) == len(starts), "disjoint panels")
    blocks = study.blocks()
    estimate = metrics.estimate(blocks)
    drafts = proposals(study, out / "sources.json.xz")
    challenge, test, comparison = trials(study, readings)
    pairs = list(paired_rows(study, blocks))
    tables = {
        "layouts": starts,
        "proposals": drafts,
        "diagnostics": challenge,
        "assessment": test,
        "changes": comparison,
        "pairs": pairs,
        "effects": list(effects(estimate)) if blocks else [],
    }
    for key, rows in tables.items():
        if rows:
            _csv(out / (key + ".csv"), rows)
    summary = {
        "study": study.identity["id"],
        "registration": study.identity["registration"],
        "receipts": study.receipts,
        "budget": study.budget,
        "enrollment": describe(study, drafts, challenge, test),
        "registered": estimate,
        "supplement": changes.describe(comparison, pairs),
        "programs": changes.programs(pairs),
        "examples": changes.examples(comparison),
    }
    _json(out / "summary.json", summary)
    _json(
        out / "manifest.json",
        {
            "study": study.identity["id"],
            "rows": {name: len(rows) for name, rows in tables.items()},
            "files": {path.name: records.file_hash(path) for path in sorted(out.iterdir())},
        },
    )
    return summary


def build(study, output=OUTPUT, *, verify=False):
    if not verify and (output.exists() or output.is_symlink()):
        raise FileExistsError("Use a new results directory or verify the existing one")
    if not verify:
        output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=None if verify else output.parent) as tmp:
        dest = Path(tmp) / "computed"
        dest.mkdir()
        summary = derive(study, dest)
        if verify:
            require(
                {f.name for f in output.iterdir()} == {f.name for f in dest.iterdir()},
                "result file list",
            )
            for path in dest.iterdir():
                file = output / path.name
                if path.suffix == ".xz":
                    same = lzma.decompress(path.read_bytes()) == lzma.decompress(file.read_bytes())
                elif path.name == "manifest.json":
                    # Encoders may differ across liblzma releases. Bind the actual byte stream.
                    obj = json.loads(path.read_bytes())
                    obj["files"]["sources.json.xz"] = records.file_hash(output / "sources.json.xz")
                    same = obj == json.loads(file.read_bytes())
                else:
                    same = records.file_hash(path) == records.file_hash(file)
                require(same, "export " + path.name)
        else:
            dest.rename(output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--rehearsal", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    require(
        not args.rehearsal or not args.output.resolve().is_relative_to(OUTPUT.resolve()),
        "rehearsal output",
    )
    study = Study(args.rehearsal or p.ROOT, demo=bool(args.rehearsal))
    summary = build(study, args.output, verify=args.verify)
    estimate = summary["registered"]
    print(json.dumps({key: estimate[key] for key in ("parents", "primary", "secondary")}, indent=2))


if __name__ == "__main__":
    main()
