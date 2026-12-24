"""Replay a search deterministically or advance it within one journal's hard cap."""

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext

from experiments import records
from search import engine, logs
from study import register

from . import collect, evolution, prompts, registry
from . import design as d
from .design import check


def response(root, stage, slot, request, *, online):
    """One deterministic location for each reservation, including after a crash."""
    allowed = {s.name for s in d.schedule()}
    check(slot in d.slots_for(stage, slot.key) and slot.name == request["slot"], "billable slot")
    ledger = root / "requests"
    path = ledger / slot.name
    ask = path / "request.json"
    answer = path / "response.json"
    if online:
        check(root.resolve() == d.ROOT.resolve(), "single live journal")
        paid = {p.parent.name for p in ledger.glob("*/request.json")}
        check(paid <= allowed and len(paid | {slot.name}) <= d.REQUESTS, "request cap")
        check(not answer.exists() or ask.exists(), "orphaned model response")
        path.mkdir(parents=True, exist_ok=True)
        if not ask.exists():
            if (root / "PAUSE").exists():
                raise collect.Paused("Paused before a new model request")
            print(f"DeepSeek {len(paid) + 1}/{d.REQUESTS} · {slot.name}", flush=True)
        # Journals intent first. An unsaved reply becomes a charged, missing
        # response on resume. Provider credentials and error bodies stay local.
        engine._response(path, request, None)
    check(logs.read(ask) == request, "exact prompt replay")
    result = logs.read(answer)
    check(result["request"] == logs.digest(request), "request/response binding")
    generation = result["generation"]
    if generation is not None:
        check(
            set(generation)
            == {"model", "finish_reason", "source", "input_tokens", "output_tokens", "seconds"},
            "public reply fields",
        )
        check(
            type(generation["input_tokens"]) is int
            and generation["input_tokens"] >= 0
            and type(generation["output_tokens"]) is int
            and 0 <= generation["output_tokens"] <= d.MAX_TOKENS,
            "model token usage",
        )
    return generation, logs.digest(result)


def discover(book, rows, *, online):
    fresh = {}
    for slot in d.slots_for(book.stage, book.key):
        request = prompts.request(slot, rows)
        output, binding = response(book.root, book.stage, slot, request, online=online)
        # Independent founders have no exposure to earlier calls. Identical
        # syntax still consumes a slot and is never counted as a new discovery.
        row = evolution.family(slot, output, [rows[n] for n in slot.history()])
        row["response"] = binding
        row["shown"] = request["shown"]
        row["leader"] = request["leader"]
        row["usage"] = (
            None
            if output is None
            else {
                k: output[k]
                for k in ("input_tokens", "output_tokens", "seconds", "model", "finish_reason")
            }
        )
        candidates = evolution.materialize({slot.name: row})
        reports, diffs = book.measure(candidates, probe=row["code"].get("probe", False))
        for v in row["versions"]:
            v["train"] = reports[v["name"]]
        row["first_move_diff"] = diffs
        rows[slot.name] = fresh[slot.name] = row
        if online:
            print(slot.name, prompts.outcomes(row) or "rejected", flush=True)
            book.timer.checkpoint()
    return {"rows": fresh}


def results_only(records):
    return {name: [{"result": r["result"]} for r in views] for name, views in records.items()}


def validation(book, rows):
    candidates = evolution.materialize(rows)
    records, _ = book.measure(candidates)
    trials = results_only(records)
    selected = evolution.elect(book.key, rows, trials)
    return {"outcomes": trials, "selected": selected}


def test(book, rows, selected):
    check(set(selected) == set(d.CHOICES), "all controls")
    sources = evolution.materialize(rows)
    records, _ = book.measure(
        {arm: sources[name] for arm, name in selected.items() if name is not None}
    )
    for arm, name in selected.items():
        if name is None:
            records[arm] = [{"result": "interrupted"} for _ in book.seeds]
    trials = results_only(records)
    return {
        "outcomes": trials,
        "selected": selected,
        "test_scores": {k: evolution.score(v) for k, v in trials.items()},
    }


def once(context, root, stage, key, *, workers=0, online=False):
    plan, prev, prior = context
    panel = "train" if stage in ("prefix", "fork") else stage
    seeds = plan["layouts"][key][panel]
    folder = root / stage / key
    rows = registry.history_for(root, stage, key, prior)
    if workers:
        (root / "frames" / key / ".locks").mkdir(exist_ok=True, parents=True)
        folder.mkdir(parents=True, exist_ok=True)
        clock = records.ActiveTimer(folder)
        executor = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=collect.initialize,
            initargs=(key,),
        )
    else:
        clock = executor = nullcontext()
    with clock as timer, executor as pool:
        book = collect.Book(
            root, stage, key, seeds, prev, registry.excluded_layouts(stage, key, prior), pool, timer
        )
        if stage in ("prefix", "fork"):
            data = discover(book, rows, online=online)
        elif stage == "validation":
            data = validation(book, rows)
        else:
            selection = registry.load(root, "validation", key, prior)["selected"]
            check(selection == prior["validation"]["tasks"][key]["selected"], "frozen choices")
            data = test(book, rows, selection)
    summary = book.summary()
    if stage == "fork":
        for seed, h in prior["prefix"]["tasks"][key]["layouts"].items():
            check(summary["layouts"].get(seed, h) == h, "training repeats across branches")
    if "rows" in data:
        turns = list(data["rows"].values())
        usage = [r["usage"] for r in turns if r["usage"]]
        summary.update(
            requests=len(turns),
            replies=len(usage),
            input_tokens=sum(x["input_tokens"] for x in usage),
            output_tokens=sum(x["output_tokens"] for x in usage),
            model_seconds=round(sum(x["seconds"] for x in usage), 6),
            accepted=sum(bool(r["versions"]) for r in turns),
            trials={r["name"]: prompts.outcomes(r) for r in turns},
        )
    for field in ("selected", "test_scores"):
        if field in data:
            summary[field] = data[field]
    path = folder / "decisions.json"
    if workers and not path.exists():
        logs.write(path, data)
    check(logs.read(path) == data, "all reconstructed decisions")
    timing = logs.read(folder / "timing.json")
    check(timing["running"] is False and timing["active_s"] >= 0, "finished timer")
    return {**summary, "decision_digest": logs.digest(data), "timing": timing}


def ledger(root, through, *, exact):
    expected = {
        s.name
        for k in d.TASKS
        for stage in d.STAGES[: d.STAGES.index(through) + 1]
        for s in d.slots_for(stage, k)
    }
    for kind in ("request", "response"):
        paid = {p.parent.name for p in (root / "requests").glob(f"*/{kind}.json")}
        check(
            expected <= paid <= {s.name for s in d.schedule()} and (not exact or expected == paid),
            "exact billed journal",
        )


def collect_stage(stage, root=d.ROOT, *, workers=0, online=False, history=True):
    path = d.RECEIPTS[stage]
    live = bool(workers)
    if live:
        check(
            1 <= workers <= collect.MAX_WORKERS and root.resolve() == d.ROOT.resolve() and history,
            "collection",
        )
        check(
            online == (stage in ("prefix", "fork")), "explicit DeepSeek activation for search only"
        )
        check(
            not any(d.RECEIPTS[s].exists() for s in d.STAGES[d.STAGES.index(stage) :]),
            "unpublished stage",
        )
    else:
        check(not online, "audit is offline")
    context = registry.context(stage, live=live, history=history)
    if live:
        root.mkdir(parents=True, exist_ok=True)
    check(root.is_dir(), "existing journal")
    with logs.locked(root) if live else nullcontext():
        tasks = {}
        for key in d.TASKS:
            dest = root / stage / key / "seal.json"
            if live and not dest.exists():
                first = once(context, root, stage, key, workers=workers, online=online)
                verified = once(context, root, stage, key)
                check(first == verified, "independent offline decision replay")
                logs.write(dest, verified)
            else:
                verified = once(context, root, stage, key)
                check(verified == logs.read(dest), "task seal")
            tasks[key] = verified
            print(
                "Checked",
                stage,
                key,
                verified["assigned"],
                "assigned",
                verified["distinct"],
                "distinct",
                verified["commands"],
                "commands",
                flush=True,
            )
        ledger(root, stage, exact=live)
        sealed = {"id": d.ID, "stage": stage, "previous": context[1], "tasks": tasks}
        if live:
            check(
                not path.exists() and registry.context(stage, live=True)[1] == context[1],
                "unchanged study",
            )
            logs.write(path, sealed)
        else:
            check(sealed == logs.read(path), "published stage")
            if history:
                parent = (
                    d.LOCK if stage == "prefix" else d.RECEIPTS[d.STAGES[d.STAGES.index(stage) - 1]]
                )
                register.git(
                    "merge-base",
                    "--is-ancestor",
                    register.publication(parent),
                    register.publication(path) + "^",
                )
        print(stage, logs.digest(sealed), flush=True)
        return sealed
