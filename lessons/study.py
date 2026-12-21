"""A single resumable budget shared by the source editors and all target searches."""

from contextlib import nullcontext
from functools import partial

from discovery import collect, lab, prompts, repeats
from discovery.design import MAX_BYTES, check
from search import engine, logs

from . import contrast, generate, memory, plan, source, tokens


class Ledger:
    """A global order also prevents a missing earlier receipt from authorizing a second spend."""

    def __init__(self, root, design):
        self.root = root
        self.slots = tuple(design["ledger"])
        check(
            len(set(self.slots)) == len(self.slots) == design["request_cap"] == plan.CAP,
            "global allocation",
        )

    def count(self):
        known = {
            p.parent.relative_to(self.root).as_posix()
            for p in self.root.glob("*/repeat-*/requests/*/request.json")
        }
        check(known == set(self.slots[: len(known)]), "exact prefix of the global call order")
        return len(known)

    def guard(self, path, active):
        slot = path.relative_to(self.root).as_posix()
        check(slot in self.slots, "known call")
        if not active:
            return
        if (self.root / "PAUSE").exists():
            raise collect.Paused("Paused at the study boundary")
        if (path / "request.json").exists():
            return
        check(not (path / "response.json").exists(), "no unbound reply")
        reserved = self.count()
        check(reserved < plan.CAP and self.slots[reserved] == slot, "successive reservations")
        if reserved:
            check(
                (self.root / self.slots[reserved - 1] / "response.json").exists(),
                "previous decision complete",
            )
        print(f"Budget {reserved + 1}/{plan.CAP} · {slot}", flush=True)


def edit(root, pairs, gate, live):
    """Propose and review before any target search starts. Never pass one repeat to another."""
    records = []
    calls = []
    for index in range(1, plan.COUNT + 1):
        parent = root / "memory" / repeats.label(index) / "requests"
        report = {}
        for role in memory.EDITORS:
            req = memory.request(role, pairs, report.get("extract"))
            req["input_estimate"] = tokens.count(req["body"])
            check(req["input_estimate"] <= tokens.LIMIT, "editor input cap")
            path = parent / role
            gate.guard(path, live)
            if live:
                path.mkdir(exist_ok=True, parents=True)
                engine._response(path, req, None)
            check(logs.read(path / "request.json") == req, "recorded editor prompt")
            answer = logs.read(path / "response.json")
            check(answer["request"] == logs.digest(req), "editor reply binding")
            gen = answer["generation"]
            report[role] = memory.parse(gen, pairs)
            calls.append(
                {
                    "repeat": index,
                    "role": role,
                    "reply": logs.digest(answer),
                    "usage": {k: v for k, v in gen.items() if k != "source"} if gen else None,
                }
            )
        report["views"] = memory.render(pairs, report["review"])
        records.append(report)
    return {
        "previous": logs.digest(logs.read(root / "manifest.json")),
        "calls": calls,
        "repeats": records,
    }


def propose(slot, rows, book, manifest, live, *, archive, gate):
    """Limit the researcher to its own history even while rebuilding a complete trial ledger."""
    local = {n: rows[n] for n in slot.history()}
    gate.guard(book.root / "requests" / slot.name, live)
    row = lab.proposal(
        slot, local, book, manifest, live, request=partial(generate.request, archive=archive)
    )
    if slot.arm != "prefix":
        reuse = contrast.attribution(row, [p["id"] for p in archive["entries"]])
        row["reuse"] = reuse
        if reuse["status"] == "paired":
            pred = contrast.forecast(row["text"])
            if pred:
                reuse["prediction"] = contrast.assess(book, row["versions"], pred)
    return row


def conduct(folder, spec, description, active, *, through, gate, prepared, orders):
    index = description["repeat"] - 1
    archive = prepared["repeats"][index]["views"]
    slots = {s.name: (stage, s) for stage, s in lab.schedule(spec)}
    ordered = [slots[name] for name in orders[index]]
    return lab.conduct(
        folder,
        spec,
        description,
        active,
        through=through,
        order=ordered,
        propose=partial(propose, archive=archive, gate=gate),
    )


def census(gate, count):
    """Recount provider usage for the entire budget, including empty and rejected replies."""
    check(gate.count() == count, "all expected model slots reserved")
    usage = {
        "reservations": count,
        "replies": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "input_mismatches": 0,
    }
    for path in gate.slots[:count]:
        folder = gate.root / path
        req = logs.read(folder / "request.json")
        response = logs.read(folder / "response.json")
        check(response["request"] == logs.digest(req), "billed request")
        check(
            req["input_estimate"] <= tokens.LIMIT and prompts.bytes_used(req["body"]) <= MAX_BYTES,
            "actual request budget",
        )
        gen = response["generation"]
        if gen:
            usage["replies"] += 1
            usage["input_tokens"] += gen["input_tokens"]
            usage["output_tokens"] += gen["output_tokens"]
            usage["input_mismatches"] += gen["input_tokens"] != req["input_estimate"]
    return usage


def run(root, lock, workers, through):
    """Rebuild the chain from original evidence. No provider access with zero workers."""
    check(through in plan.PHASES, "requested stage")
    design = lock["design"]
    gate = Ledger(root, design)
    start = logs.digest(lock)
    repeats.record(root / "manifest.json", {"registration": start, **design}, workers)
    marker = root / "memory.json"
    if not marker.exists():
        check(not (root / "search").exists(), "finish source phase first")
    prepared = edit(root, source.load(), gate, bool(workers and not marker.exists()))
    repeats.record(marker, prepared, workers)
    if through == "memory":
        return {
            "stage": through,
            "memory": logs.digest(prepared),
            "entries": [r["views"]["entries"] for r in prepared["repeats"]],
        }
    manifest = {
        **design["search"],
        "registration": start,
        "memory": logs.digest(prepared),
        "order": design["order"],
    }
    folder = root / "search"
    if workers:
        folder.mkdir(exist_ok=True)
    repeats.record(folder / "manifest.json", manifest, workers)
    launcher = partial(conduct, gate=gate, prepared=prepared, orders=design["order"])
    result = repeats.execute(folder, plan.SPEC, manifest, workers, launcher, through=through)
    report = {
        "stage": through,
        "memory": logs.digest(prepared),
        "usage": census(gate, plan.CAP),
        "receipt": logs.digest(result),
    }
    if through == "test":
        report["paired"] = result["paired"]
        repeats.record(root / "result.json", report, workers)
    return report


def execute(root=plan.ROOT, *, workers=0, limit=None, through="test", history=True):
    live = bool(workers)
    if live:
        check(
            root == plan.ROOT
            and not root.is_symlink()
            and 1 <= workers <= collect.MAX_WORKERS
            and limit == plan.CAP
            and history,
            "one registered study with an exact 60-call cap",
        )
    lock = plan.verify(history=history, runtime=live)
    if live:
        root.mkdir(parents=True, exist_ok=True)
    with logs.locked(root) if live else nullcontext():
        if live and not (root / "manifest.json").exists():
            check({p.name for p in root.iterdir()} <= {".lock", "manifest.tmp"}, "new study root")
        if live and through not in ("test", "memory"):
            check(not (root / "result.json").exists(), "completed experiment")
        return run(root, lock, workers, through)
