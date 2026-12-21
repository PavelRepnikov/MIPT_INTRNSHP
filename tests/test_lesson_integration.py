"""Exercise ordinary, shared and missing selections in an entirely synthetic study."""

import shutil

from benchmarks import deepseek
from discovery import collect, fields, sensors
from lessons import check, journal, plan, probe, publish, selection, study, ties, tokens
from search import logs, model
from tests.test_discovery_loop import generated


def synthetic_submit(self, missing):
    if not self.pool:
        return
    for (policy, seed), (binding, text) in missing.items():
        v = int(text.splitlines()[0][-1:])
        win = self.stage in ("test", "validation") and v == 1 and seed == self.seeds[0]
        dest = collect.path_for(self.folder, policy, seed)
        dest.parent.mkdir(parents=True, exist_ok=True)
        logs.write(
            dest,
            {
                "binding": binding,
                "result": {
                    "simulator": {},
                    "hand": [[0, 0, 0, 0], [v, 1, 1, 1]],
                    "notes": None,
                    "capture": {"rounded_channels": 0},
                    "episode": {
                        "seed": seed,
                        "layout_hash": str(seed),
                        "actions": [[v / 10] * 7],
                        "outcome": "success" if win else "truncated",
                        "policy_s": 0.0,
                        "elapsed_s": 0.01,
                        "milestones": {"lifted": 1} if win else {},
                    },
                },
            },
        )


def mixed(tmp_path, monkeypatch):
    root, receipts = tmp_path / "raw", tmp_path / "receipts"
    receipts.mkdir()
    lock = {"design": plan.design()}
    registration = tmp_path / "registration.json"
    logs.write(registration, lock)
    iterator = iter(lock["design"]["ledger"])

    def offline(body):
        slot = next(iterator)
        if slot.startswith("search/repeat-01/requests/peg-prefix-0") or slot.endswith(
            "assembly-prefix-02"
        ):
            return generated(f"def act(obs):\n    label = {slot[-1]}\n    return [0]*7\n")
        if slot == "search/repeat-01/requests/peg-lesson-04":
            return generated(
                "# TRANSFER: kits-prefix-03 | fixture\n# PREDICT: success up\n"
                "def act(obs):\n    return [1 if V==1 else 0]*7\n"
            )
        return None

    monkeypatch.setattr(plan, "LOCK", registration)
    monkeypatch.setattr(plan, "ROOT", root)
    monkeypatch.setattr(journal, "RECEIPTS", receipts)
    monkeypatch.setattr(plan, "verify", lambda **kw: lock)
    monkeypatch.setattr(deepseek, "token", lambda: "fixture")
    monkeypatch.setattr(model, "propose", offline)
    monkeypatch.setattr(tokens, "size", lambda text: len(text.split()))
    monkeypatch.setattr(collect.Book, "_submit", synthetic_submit)
    monkeypatch.setattr(collect, "reset", lambda *_: None)
    monkeypatch.setattr(collect, "inspect", lambda packet, *_: sensors.public(packet["result"]))
    monkeypatch.setattr(fields, "attach", lambda *_: None)
    study.execute(root, workers=1, limit=60)
    for phase in plan.PHASES:
        base = root if phase == "memory" else root / "search"
        shutil.copyfile(base / f"{phase}.json", receipts / f"{phase}.json")
    choices = selection.document(root)
    logs.write(receipts / "choices.json", choices)
    readings = {**probe.context(root), "results": []}
    for job, text in probe.jobs(root):
        sites = probe.mark(text)[1]
        readings["results"].append(
            {
                "job": job,
                "sites": sites,
                "steps": 1,
                "status": "matched",
                "events": [[0, 255, 3, 0, 0, 0, 0, 0]],
                "seconds": 0.1,
            }
        )
    logs.write(tmp_path / "probe.json", readings)
    publish.write(publish.outputs(root, readings), tmp_path / "results")
    return root


def test_recount_with_nonzero_difference_and_partial_trace(tmp_path, monkeypatch):
    root = mixed(tmp_path, monkeypatch)
    selected = ties.select(root)
    measurement = ties.observe(root, selected)
    assert selected["cases"] and len(measurement["cases"]) == len(selected["cases"])
    report = check.verify(tmp_path)
    assert report["arms"]["lesson"]["wins"] == 1 and report["arms"]["report"]["wins"] == 0
    assert report["paired"]["mean"]["positive"] == 1
    assert report["paired"]["mean"]["mean_pp"] == round(100 / (128 * 6), 6)
    summary = check.read(tmp_path / "results/summary.json")
    assert summary["accounting"]["test"]["distinct"] == 5 * 128
    assert summary["uptake"]["all"]["tested"] == 1
    assert summary["uptake"]["all"]["forecasts"]["verdict"] == {"flat": 1}
    assert summary["uptake"]["all"]["train"]["changed"] == 6
    assert summary["uptake"]["all"]["validation"]["gains"] == 1
