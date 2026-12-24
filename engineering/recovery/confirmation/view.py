"""Match the fixed-case videos to the exact source, start, trajectory and decision."""

import csv
import lzma

from search import logs

from ..protocol import require
from . import approach, check, example, release, sensors, trajectories
from . import design as d


def motion(parent, trial):
    if check.GAP in (parent["outcome"], trial["outcome"]):
        return "missing"
    if trial["motion"] == parent["motion"]:
        return "identical"
    if trial["prefix"] == parent["motion"] and 0 < int(parent["steps"]) < int(trial["steps"]):
        return "continued"
    return "different"


def panel(records, summary, clips):
    series = {key: [] for key in d.ROLES}
    for row in records:
        series[row["role"]].append(row)
    require(
        all(
            summary["programs"][key] == check.compare(series["parent"], values)
            for key, values in series.items()
        ),
        "displayed case results",
    )
    selected = example.pick(
        {key: [trial["outcome"] for trial in values] for key, values in series.items()}
    )
    require(
        selected == [{k: clip[k] for k in ("index", "reasons")} for clip in clips],
        "case selection",
    )
    videos = {}
    for clip in clips:
        i = clip["index"] - 1
        for key in d.ROLES:
            row = series[key][i]
            ref = clip["programs"][key]
            require(
                clip["scene"] == int(row["scene"])
                and ref["steps"] == int(row["steps"])
                and all(ref[k] == row[k] for k in ("record", "outcome", "policy")),
                "case recording",
            )
        videos[str(i + 1)] = {"reasons": clip["reasons"], "file": clip["grid"]["file"]}
    episodes = []
    for index, before in enumerate(series["parent"], 1):
        scene = int(before["scene"])
        start = {}
        for role, values in series.items():
            item = values[index - 1]
            require(int(item["index"]) == index and int(item["scene"]) == scene, "case position")
            start[role] = [
                item["outcome"],
                int(item["steps"]) if item["steps"] else None,
                item["exception"],
                item["line"],
                motion(before, item),
            ]
        episodes.append([scene, start])
    return {"results": summary["programs"], "videos": videos, "episodes": episodes}


def attach_estimates(panel, rows):
    values = []
    for i, ((scene, _), row) in enumerate(zip(panel["episodes"], rows, strict=True), 1):
        require((int(row["index"]), int(row["scene"])) == (i, scene), "case camera start")
        values.append(
            [
                sensors.GROUPS[int(row["target"]), int(row["square"])],
                float(row["separation_mm"]) if row["separation_mm"] else None,
            ]
        )
    panel["estimates"] = values


def attach_approach(panel, readings):
    selected = {
        str(i): {}
        for i, (_, outcomes) in enumerate(panel["episodes"], 1)
        if outcomes["parent"][0] in check.FAULTS | {check.WIN}
    }
    for row in readings:
        index, role = row["index"], row["role"]
        require(index in selected and role not in selected[index], "case distance start")
        scene, trials = panel["episodes"][int(index) - 1]
        require(
            int(row["scene"]) == scene
            and row["before"] == trials["parent"][0]
            and row["outcome"] == trials[role][0]
            and int(row["steps"]) == trials[role][1]
            and row["estimates"] == panel["estimates"][int(index) - 1][0],
            "case distance record",
        )
        selected[index][role] = [
            int(row["entered"]) if row["entered"] else None,
            int(row["nearest_step"]),
            *[float(row[k]) for k in ("nearest_mm", "depth_mm", "lateral_mm", "vertical_mm")],
        ]
    require(all(set(group) == set(d.ROLES) for group in selected.values()), "all distance records")
    panel["approach"] = selected


def payload(root=d.HERE):
    release.recordings(root)
    clips = logs.read(root / "videos" / "index.json")["clips"]
    result = {}
    groups = sensors.verify(root / "sensors")
    for name, folder, reader, opener, filename in (
        ("discovery", "example", example.verify, open, "episodes.csv"),
        ("replication", "results", check.verify, lzma.open, "episodes.csv.xz"),
    ):
        path = root / folder
        summary = reader(path)
        matches = [r for r in clips if r["panel"] == name]
        with opener(path / filename, "rt", newline="") as stream:
            result[name] = panel(csv.DictReader(stream), summary, matches)
        with (root / "sensors" / (name + ".csv")).open(newline="") as stream:
            attach_estimates(result[name], csv.DictReader(stream))
        result[name]["groups"] = groups[name]
    approach.verify(root, root / "approach")
    with (root / "approach/episodes.csv").open(newline="") as stream:
        attach_approach(result["replication"], csv.DictReader(stream))
    result["replication"]["changes"] = trajectories.verify(root)
    function = {}
    for role in ("parent", "subset"):
        text = (root / "programs" / (role + ".py.txt")).read_text()
        block, sep, _ = text.partition("\ndef grasp(")
        require(sep and block.startswith("def perceive("), "case perception function")
        function[role] = block.rstrip()
    return {**result, "perception": function}
