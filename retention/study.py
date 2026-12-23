"""Replay each shared history, charge a single paired budget and seal decisions in order."""

import os
from contextlib import nullcontext
from types import SimpleNamespace

from discovery import collect, evolution, lab
from discovery.design import check
from discovery.repeats import record
from lessons.study import Ledger, census
from search import engine, logs

from . import archive, credit, messages, plan


def reply(gate, book, req, live):
    path = book.root / "requests" / req["slot"]
    gate.guard(path, live)
    if live:
        path.mkdir(exist_ok=True, parents=True)
        engine._response(path, req, None)
        book.timer.checkpoint()
    check(logs.read(path / "request.json") == req, "exact reconstruction of shared evidence")
    answer = logs.read(path / "response.json")
    check(answer["request"] == logs.digest(req), "billed response binding")
    return answer


def search(gate, book, unit, cases, live):
    rows = credit.anchors(cases, unit)
    for row in rows.values():
        credit.train(book, row)
    for pair in unit["pairs"]:
        requests = messages.pair(unit, pair, rows, cases[unit["donor"]])
        # Commit BOTH answers to disk before running, scoring, or inspecting either one.
        answers = {n: reply(gate, book, requests[n], live) for n in pair["send"]}
        extra = {}
        for name in sorted(answers):
            req = requests[name]
            slot = SimpleNamespace(name=name, key=unit["task"], turn=pair["turn"], arm=req["arm"])
            row = evolution.family(slot, answers[name]["generation"], list(rows.values()))
            row.update(
                parent=req["leader"],
                response=logs.digest(answers[name]),
                reports=credit.declarations(row["text"]),
            )
            extra[name] = row
        for row in extra.values():
            credit.train(book, row)
        rows.update(extra)
    return rows


def outcomes(test, choices):
    """Fixed denominator, including failed programs and no admissible descendant."""
    n = plan.SIZES["test"]
    check(all(len(x) == n for x in test.values()), "complete test panels")

    def flags(name):
        return [t["result"] == "success" for t in test[name]] if name else [False] * n

    result = {}
    for rule, picks in choices.items():
        before, after = (flags(picks[a]) for a in plan.ARMS)
        delta = [int(y) - int(x) for x, y in zip(before, after, strict=True)]
        result[rule] = {
            "recent": sum(before),
            "hold": sum(after),
            "gain": delta.count(1),
            "loss": delta.count(-1),
            "n": n,
        }
    return result


def group(report):
    result = {
        k: sum(r["new"][k] for r in report.values())
        for k in ("recent", "hold", "gain", "loss", "n")
    }
    check(
        result["n"] == 1280
        and result["hold"] - result["recent"] == result["gain"] - result["loss"],
        "paired primary score",
    )
    return result


def process(gate, cases, unit, path, phase, previous, excluded, rows, choices, workers):
    folder = gate.root / path
    task = unit["task"]
    seeds = unit["panels"][phase]
    stamp = folder / phase / task / "seal.json"
    active = workers if not stamp.exists() else 0
    if active and (gate.root / "PAUSE").exists():
        raise collect.Paused("Paused between units")
    if active:
        print(phase, path, task, flush=True)
    with lab.stage_book(folder, phase, task, seeds, previous, excluded, active) as book:
        if phase == "fork":
            data = {"rows": search(gate, book, unit, cases, bool(active))}
        elif phase == "validation":
            scores = credit.evaluate(book, rows)
            data = {"scores": scores, "choices": credit.elect(rows, scores)}
        else:
            scores = credit.evaluate(book, rows, choices)
            data = {"scores": scores, "outcomes": outcomes(scores, choices)}
        summary = book.summary()
    timing = logs.read(stamp.parent / "timing.json")
    check(not timing["running"] and timing["active_s"] >= 0, "finished session")
    excluded.update(summary["layouts"].values())
    seal = {
        "unit": path,
        "phase": phase,
        "previous": previous,
        "timing": timing,
        "summary": summary,
        "data": data,
    }
    record(stamp, seal, active)
    return seal


def run(root, lock, workers, through):
    design = lock["design"]
    cases = {c["case"]: c for c in logs.read(archive.FILE)["cases"]}
    gate = Ledger(root, design)
    gate.count()
    previous = logs.digest(lock)
    record(root / "manifest.json", {"registration": previous, "design": design}, workers)
    history, choices, report = {}, {}, {}
    excluded = set()
    result = {}
    for phase in plan.PHASES:
        active = workers if phase == through else 0
        seals = {}
        for path in design["order"]:
            unit = design["units"][path]
            seal = process(
                gate,
                cases,
                unit,
                path,
                phase,
                previous,
                excluded,
                history.get(path),
                choices.get(path),
                active,
            )
            seals[path] = logs.digest(seal)
            if phase == "fork":
                history[path] = seal["data"]["rows"]
            elif phase == "validation":
                choices[path] = seal["data"]["choices"]
            else:
                report[path] = seal["data"]["outcomes"]
        receipt = {
            "phase": phase,
            "previous": previous,
            "seals": seals,
            "layouts": logs.digest(sorted(excluded)),
        }
        if phase == "fork":
            receipt["usage"] = census(gate, plan.CAP)
        record(root / f"{phase}.json", receipt, active)
        previous = logs.digest(receipt)
        result[phase] = previous
        if phase == "validation":
            decision = {"validation": previous, "choices": choices}
            record(root / "choices.json", decision, active)
            previous = logs.digest(decision)
        elif phase == "test":
            primary = group(report)
            record(
                root / "result.json",
                {"test": previous, "by_unit": report, "primary": primary},
                active,
            )
            result["primary"] = primary
        else:
            result["usage"] = receipt["usage"]
        if phase == through:
            break
    return result


def earlier(root, through, history):
    completed = plan.PHASES[: plan.PHASES.index(through)]
    if completed and history:
        plan.history(completed[-1])
    for phase in completed:
        for path in plan.documents(phase):
            check(logs.read(root / path.name) == logs.read(path), "previously published decisions")


def untouched(root, through):
    for later in plan.PHASES[plan.PHASES.index(through) + 1 :]:
        check(
            not any((root / f.name).exists() or f.exists() for f in plan.documents(later))
            and not any(root.glob(f"case-*/repeat-*/{later}")),
            "future stage not opened",
        )


def execute(root=plan.ROOT, *, live=False, limit=None, through="test", history=True):
    check(through in plan.PHASES, "requested stage")
    if live:
        check(root == plan.ROOT and not root.is_symlink() and history, "canonical collection path")
        check(limit == (plan.CAP if through == "fork" else None), "generation budget only at fork")
        check(not any(p.exists() for p in plan.documents(through)), "stage already published")
        check(os.sched_getaffinity(0) == set(plan.CPUS), "registered CPU set")
    else:
        check(limit is None, "offline audit")
    lock = plan.verify(history=history, runtime=live)
    if live:
        root.mkdir(exist_ok=True, parents=True)
    with logs.locked(root) if live else nullcontext():
        if live and not (root / "manifest.json").exists():
            check({p.name for p in root.iterdir()} <= {".lock", "manifest.tmp"}, "new study root")
        earlier(root, through, history)
        if live:
            untouched(root, through)
        result = run(root, lock, plan.WORKERS if live else 0, through)
        if not live:
            for path in plan.documents(through):
                if path.exists():
                    check(
                        logs.read(path) == logs.read(root / path.name),
                        "same published " + path.stem,
                    )
        return result


def seal(through):
    root = plan.ROOT
    with logs.locked(root):
        report = execute(root, through=through)
        untouched(root, through)
        plan.RECEIPTS.mkdir(exist_ok=True)
        for path in plan.documents(through):
            record(path, logs.read(root / path.name), True)
        return report
