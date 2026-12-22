"""Collect, seal or reconstruct the feedback comparison using the existing discovery runner."""

from contextlib import nullcontext
from functools import partial

from discovery import collect, lab, repeats
from discovery.design import check
from lessons import journal, selection
from lessons.study import Ledger, census
from search import logs

from . import measure, messages, plan


def propose(slot, rows, book, manifest, live, *, gate, source, spending):
    """Only one local history is available to the request builder. Compute both audits."""
    local = {name: rows[name] for name in slot.history()}
    if live:
        check(spending, "no live generations during selection or testing")
    gate.guard(book.root / "requests" / slot.name, live)
    row = lab.proposal(
        slot, local, book, manifest, live, request=partial(messages.request, source=source)
    )
    measure.attach(row, book)
    return row


def conduct(folder, spec, description, active, *, through, gate, reports, spending):
    i = description["repeat"]
    slots = {s.name: (stage, s) for stage, s in lab.schedule(spec)}
    ordered = [slots[n] for n in description["order"][i - 1]]
    source = messages.source_view(i, reports)
    check(logs.digest(source) == description["source_reports"][i - 1]["digest"], "Kits view")
    return lab.conduct(
        folder,
        spec,
        description,
        active,
        through=through,
        order=ordered,
        propose=partial(propose, gate=gate, source=source, spending=spending),
    )


def choices(root):
    path = root / "search" / "validation.json"
    values = []
    for i in range(1, plan.COUNT + 1):
        base = journal.folder(root, i)
        for task in plan.SPEC.tasks:
            data = journal.stage(base, "validation", task)["data"]
            rows = journal.proposals(base, task)
            scores = data["validation"]
            check(data["selected"] == lab.choose(plan.SPEC, rows, scores), "replicate election")
            for arm, choice in data["selected"].items():
                values.append(
                    {"repeat": i, "task": task, **selection.explain(rows, scores, arm, choice)}
                )
    return {"validation": logs.digest(logs.read(path)), "choices": values}


def publications(root, phase):
    proof = [logs.read(root / "search" / (phase + ".json"))]
    if phase == "validation":
        proof.append(choices(root))
    elif phase == "test":
        proof.append(logs.read(root / "result.json"))
    return zip(plan.documents(phase), proof, strict=True)


def require_prior(root, through, *, history):
    n = plan.PHASES.index(through)
    if n and history:
        plan.history(plan.PHASES[n - 1])
    for phase in plan.PHASES[:n]:
        for path, data in publications(root, phase):
            check(logs.read(path) == data, "same earlier decisions: " + path.stem)


def run(root, lock, workers, through):
    design = lock["design"]
    gate = Ledger(root, design)
    start = logs.digest(lock)
    repeats.record(root / "manifest.json", {"registration": start, **design}, workers)
    folder = root / "search"
    if workers:
        folder.mkdir(exist_ok=True)
    spec = {
        **design["search"],
        "registration": start,
        "order": design["order"],
        "source_reports": design["source_reports"],
    }
    repeats.record(folder / "manifest.json", spec, workers)
    launcher = partial(
        conduct, gate=gate, reports=logs.read(plan.SOURCE), spending=through == "fork"
    )
    status = repeats.execute(folder, plan.SPEC, spec, workers, launcher, through=through)
    report = {"stage": through, "usage": census(gate, plan.CAP), "receipt": logs.digest(status)}
    if through == "test":
        report["paired"] = status["paired"]
        repeats.record(root / "result.json", report, workers)
    return report


def execute(root=plan.ROOT, *, workers=0, limit=None, through="test", history=True):
    """Advance exactly one stage. Only fork accepts a live request budget."""
    check(through in plan.PHASES, "known stage")
    live = bool(workers)
    if live:
        check(
            root == plan.ROOT
            and not root.is_symlink()
            and history
            and 1 <= workers <= collect.MAX_WORKERS,
            "canonical collection path",
        )
        check(limit == (plan.CAP if through == "fork" else None), "generation budget only at fork")
        check(not any(p.exists() for p in plan.documents(through)), "stage already published")
    else:
        check(limit is None, "no billing in audit")
    lock = plan.verify(history=history, runtime=live)
    if live:
        root.mkdir(exist_ok=True, parents=True)
    with logs.locked(root) if live else nullcontext():
        if live and not (root / "manifest.json").exists():
            check({p.name for p in root.iterdir()} <= {".lock", "manifest.tmp"}, "new study root")
        require_prior(root, through, history=history)
        if live:
            for later in plan.PHASES[plan.PHASES.index(through) + 1 :]:
                check(
                    not any((root / "search").glob(f"repeat-*/{later}")), "future stage not opened"
                )
        result = run(root, lock, workers, through)
        if not live:
            for path, value in publications(root, through):
                if path.exists():
                    check(value == logs.read(path), "unchanged published " + path.stem)
        return result


def seal(root, through):
    check(root == plan.ROOT, "registered publication path")
    with logs.locked(root):
        report = execute(root, through=through)
        for later in plan.PHASES[plan.PHASES.index(through) + 1 :]:
            check(not any((root / "search").glob(f"repeat-*/{later}")), "seal before " + later)
        plan.RECEIPTS.mkdir(exist_ok=True)
        for path, data in publications(root, through):
            repeats.record(path, data, True)
        return report
