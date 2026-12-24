"""Verify the refit results from individual trials and build a local paired video reader."""

import argparse
import ast
import difflib
import hashlib
import json
import re
from pathlib import Path

import imageio_ffmpeg

from evaluator import sandbox
from search import evaluation, logs

from . import check_main, evidence, refit_cases, refit_eval, refit_plan, standalone

TEMPLATE = Path(__file__).with_name("refit.html")


def load_trial(row):
    trial = dict(row)
    for k in ("native", "fault", "entry", "lost", "lift"):
        if row[k] not in ("True", "False"):
            raise ValueError(f"Bad indicator {k}")
        trial[k] = row[k] == "True"
    for k in ("scene", "steps"):
        trial[k] = int(row[k])
    if (
        trial["native"] != (row["outcome"] == "success")
        or trial["fault"] != (row["outcome"] in evaluation.ERRORS)
        or trial["lost"] != (row["outcome"] == "interrupted")
        or trial["steps"] < 0
        or trial["steps"] > 100
        or (trial["lost"] and (trial["steps"] or row["actions_sha256"]))
        or (not trial["lost"] and not re.fullmatch(r"[a-f0-9]{64}", row["actions_sha256"]))
    ):
        raise ValueError("Inconsistent outcome indicators")
    return trial


def reconstruct(root):
    plan = logs.read(root / "plan.json")
    results = root / "results"
    summary = json.loads((results / "summary.json").read_text())
    cases = [load_trial(r) for r in check_main.rows(results / "trials.csv")]
    rows = refit_eval.compare(plan, cases)
    estimates, parents = refit_eval.summarize(rows)
    usage = summary["usage"]
    if (
        summary["study"] != plan["study"]
        or summary["contrasts"] != estimates
        or usage["episodes"] != plan["episodes"]
        or usage["episodes"] != len(cases)
        or usage["requests"]
        or usage["policies"] != len(plan["schedule"])
        or usage["counts"].get("lost_attempts", 0) != sum(r["lost"] for r in cases)
        or usage["counts"]["episodes"] != sum(not r["lost"] for r in cases)
        or usage["counts"]["native"] != sum(r["native"] for r in cases)
        or usage["counts"]["actions"] != sum(r["steps"] for r in cases)
    ):
        raise ValueError("Ablation contrasts or budget changed")
    for filename, records in (("programs", rows), ("parents", parents)):
        expected = [{k: str(v) for k, v in row.items()} for row in records]
        if check_main.rows(results / f"{filename}.csv") != expected:
            raise ValueError(f"Different table {filename}")
    return plan, summary, cases, parents


def _check_file(folder, entry, policy, scene, trial):
    name = refit_cases.clip_name(policy, scene)
    expected_source = name.replace(".mp4", ".py.txt")
    if (
        entry["policy"] != policy
        or entry["scene"] != scene
        or entry["file"] != name
        or entry["source"] != expected_source
        or entry["outcome"] != trial["outcome"]
        or entry["frames"] != trial["steps"] + 1
        or Path(name).name != name
        or not policy.startswith("candidate:")
    ):
        raise ValueError("Wrong video for the assigned variant")
    source = (folder / expected_source).read_bytes()
    video = folder / name
    if (
        sandbox.identifier(source) != policy
        or evidence._PRIVATE.search(source)
        or hashlib.sha256(video.read_bytes()).hexdigest() != entry["sha256"]
        or imageio_ffmpeg.count_frames_and_secs(str(video))
        != (entry["frames"], entry["frames"] / 20)
    ):
        raise ValueError("Different clip or source")
    return source


def placement(source):
    return ast.get_source_segment(source.decode("utf-8"), refit_plan.place(source)).splitlines()


def assemble(root):
    plan, summary, cases, parents = reconstruct(root)
    folder = root / "videos"
    media = logs.read(folder / "index.json")
    if (
        media["study"] != plan["study"]
        or media["plan"] != logs.digest(plan)
        or media["seal"] != summary["usage"]["seal"]
    ):
        raise ValueError("Different ablation journal")
    values = {(r["policy"], r["scene"]): r for r in cases}
    checked = {}
    for pair, recorded in zip(refit_cases.pairs(plan, cases), media["pairs"], strict=True):
        if any(pair[k] != recorded[k] for k in pair if k != "examples"):
            raise ValueError("Unmatched case selection")
        for example, actual in zip(pair["examples"], recorded["examples"], strict=True):
            scene = example["scene"]
            if any(example[k] != actual[k] for k in example):
                raise ValueError("Different example order or criterion")
            if set(actual["videos"]) != set(pair["policies"]) or set(
                actual["common_actions"]
            ) != set(pair["policies"]):
                raise ValueError("Missing or unexpected comparison")
            full = values[pair["policies"]["full"], scene]
            for kind, policy in pair["policies"].items():
                trial = values[policy, scene]
                common = actual["common_actions"][kind]
                if not 0 <= common <= min(full["steps"], trial["steps"]) or (
                    full["actions_sha256"] == trial["actions_sha256"]
                ) != (common == full["steps"] == trial["steps"]):
                    raise ValueError("Impossible common command count")
                name = refit_cases.clip_name(policy, scene)
                if name != actual["videos"][kind]:
                    raise ValueError("Unplanned case rendering")
                if name not in checked:
                    checked[name] = _check_file(folder, media["videos"][name], policy, scene, trial)
        if not recorded["examples"]:
            continue
        paths = recorded["examples"][0]["videos"]
        before = checked[paths["parent"]]
        after = checked[paths["full"]]
        for kind, src in refit_plan.variants(after).items():
            if src != checked[paths[kind]]:
                raise ValueError("Masked program differs from the declared intervention")
        if refit_plan.other_functions(before) != refit_plan.other_functions(after):
            raise ValueError("Parent and child differ outside placement")
        recorded["patch"] = list(
            difflib.unified_diff(
                placement(before),
                placement(after),
                fromfile="Parent placement",
                tofile="Selected placement",
                lineterm="",
            )
        )
    if set(checked) != set(media["videos"]) or set(checked) != {
        f.name for f in folder.glob("*.mp4")
    }:
        raise ValueError("Unexpected video")
    return {
        "summary": summary,
        "parents": parents,
        "pairs": media["pairs"],
        "videos": media["videos"],
        "layouts": len(plan["panels"][refit_plan.TASK]),
    }


def page(data):
    return standalone.page(TEMPLATE.read_text(), data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=refit_plan.PLAN.parent)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = assemble(args.root)
    html = page(data)
    path = args.root / "index.html"
    if args.verify:
        if path.read_text() != html:
            raise ValueError("Viewer content changed")
    else:
        with path.open("x") as stream:
            stream.write(html)
    print(len(data["pairs"]), "pairs and", len(data["videos"]), "videos", path)


if __name__ == "__main__":
    main()
