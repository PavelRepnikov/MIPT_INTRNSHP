"""Cross-check the portable implementation against synthetic journals and full-size panels."""

import json
from pathlib import Path

import numpy as np
import pytest

from evaluator import simulator as sim
from quartet import check, decisions, export, metrics, protocol, recount, runner, tiebreak
from search import model
from study import register, rehearsal, workflow


def test_rejected_entries_survive_export_and_corruption_is_detected(tmp_path, monkeypatch):
    def rejected(*args):
        return {
            "source": "",
            "model": model.MODEL,
            "seconds": 0.0,
            "finish_reason": "length",
            "input_tokens": 8,
            "output_tokens": 4096,
        }

    monkeypatch.setattr(rehearsal, "fixture", rejected)
    monkeypatch.setattr(register, "machine", dict)
    monkeypatch.setattr(model, "propose", lambda _: pytest.fail("Unexpected model request"))
    root = tmp_path / "rehearsal"
    for stage in workflow.STAGES:
        runner.run(stage, demo_root=root)
    out = tmp_path / "tables"
    stats = export.export(out, demo_root=root)
    export.export(out, demo_root=root, verify=True)
    assert stats["usage"]["unattempted"] == 368
    assert check.check(out, demo=True)["primary_pp"] == 0
    with pytest.raises(FileExistsError):
        export.export(out, demo_root=root)
    data, report, _ = recount.load(out)
    data["episodes"][0]["scene"] = 999
    with pytest.raises(ValueError, match="proposal panel"):
        recount.reconstruct(check.rehearsal(), data, report)
    path = out / "choices.csv"
    path.write_text(path.read_text().replace("fresh", "wrist"))
    with pytest.raises(ValueError, match="choices.csv"):
        check.check(out, demo=True)
    with pytest.raises(ValueError, match="Different table"):
        export.export(out, demo_root=root, verify=True)


def fixture(plan):
    rng = np.random.default_rng(349)
    scenes = plan["panels"][sim.PEG]["test"]
    n = len(scenes)
    runs, choices, groups, extra = [], [], [], []
    test = {}
    for i in range(12):
        rule = [int(j < i % 5) for j in range(4)]
        other = rule[::-1]
        scores = rng.integers(-1, 4, size=8).tolist()
        chosen = decisions.weights(scores, rule, other)
        keys = []
        search = []
        for j, score in enumerate(scores):
            key = f"{i}-{j}"
            keys.append(key)
            arm = protocol.ARMS[j % 2]
            rep = i * 4 + j // 2 + 1
            if j % 2 == 0:
                choices.append(
                    {
                        "choice": protocol.ARMS[rule[j // 2]],
                        "other_view": protocol.ARMS[other[j // 2]],
                    }
                )
            policy = key if score >= 0 else None
            value = int(rng.integers(3)) if policy else -1
            search.append(value)
            outcomes = (
                rng.choice(
                    ["truncated", "success", "interrupted"], size=n, p=[0.97, 0.02, 0.01]
                ).tolist()
                if policy
                else ["empty"] * n
            )
            test[key] = {"trials": [{"outcome": x} for x in outcomes]}
            runs.append(
                {
                    "job": key,
                    "group": i + 1,
                    "rep": rep,
                    "arm": arm,
                    "policy": policy,
                    "score": score,
                    "wins": outcomes.count("success"),
                    "interrupted": outcomes.count("interrupted"),
                    "selected_search_wins": value,
                    "input": 100 + j,
                    "output": 60 + i,
                    "unknown": 0,
                    "attempts": j,
                }
            )
        groups.append({"group": i + 1, "jobs": keys, "scores": scores, "methods": chosen})
        extra.append(
            {
                "group": i + 1,
                "jobs": keys,
                "validation": scores,
                "search": search,
                "uniform": chosen["rule"]["deployed"],
                "tiebreak": tiebreak.tie(scores, search, rule),
            }
        )
    return {"groups": groups}, {"groups": extra}, test, runs, choices


def test_portable_calculator_recomputes_all_frozen_statistics(tmp_path):
    plan = protocol.schedule()
    receipt, tie, test, runs, choices = fixture(plan)
    outcomes = np.array([[r["outcome"] for r in p["trials"]] for p in test.values()])
    win = outcomes == "success"
    result = metrics.summarize(
        receipt["groups"], win.reshape(12, 8, 86), (outcomes == "interrupted").reshape(12, 8, 86)
    )
    result["tiebreak"] = tiebreak.analyze(tie, test)
    flat = {"runs": runs, "choices": choices}
    flat.update(export.group_data({"selection": receipt}, runs, result, tie))
    result["cost_per_quartet"] = export.costs(runs, flat["weights"])
    for k, item in flat.items():
        path = tmp_path / f"{k}.csv"
        export._csv(path, item)
        with path.open(newline="") as stream:
            flat[k] = list(recount.csv.DictReader(stream))

    def verify():
        return check.compare(
            plan, flat, json.loads(json.dumps(result)), flat["runs"], win, receipt, tie["groups"]
        )

    assert verify() == pytest.approx(result["contrasts"]["primary"]["effect_pp"])
    result["contrasts"]["primary"]["crossed_95_pp"][0] += 0.01
    with pytest.raises(ValueError, match="crossed"):
        verify()
    flat["weights"][0]["entered"] = "20"
    with pytest.raises(ValueError, match="weight row"):
        verify()


def test_portable_imports_are_independent():
    import ast

    allowed = {
        "argparse",
        "collections",
        "csv",
        "json",
        "hashlib",
        "pathlib",
        "random",
        "itertools",
        "numpy",
        "scipy",
        "math",
        "fractions",
        "recount",
    }
    for module in (check, recount):
        tree = ast.parse(Path(module.__file__).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name in allowed for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.module in allowed or (
                    node.level == 1 and node.names[0].name == "recount"
                )
