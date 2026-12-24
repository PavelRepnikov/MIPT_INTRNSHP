"""The registered search. The only feedback is insertion, fault and episode length."""

from dataclasses import asdict

from evaluator import sandbox

from . import evolution as ev
from . import ideas, policy
from .policy import INCUMBENT, Recipe, controller, require


def propose(plan, ledger):
    proposals = []
    for group in plan["groups"]:
        seed = group["seed"]
        proposals.append(
            [suggest(ledger, f"g{seed}-{i}", ideas.request(i)) for i in range(len(ideas.FOCI))]
        )
    return {"founders": proposals}


def suggest(ledger, tag, body):
    answer = ledger.ask(tag, body)
    choice, status = ideas.decode(answer)
    if choice is None:
        choice = ev.blind(f"missing/{tag}")
    return {"tag": tag, "status": status, "recipe": asdict(choice)}


def score(source, outcomes, *, detail=False):
    """The optimization interface deliberately has no physical diagnostic fields."""
    row = {
        "policy": sandbox.identifier(source),
        "starts": len(outcomes),
        "wins": sum(o["win"] for o in outcomes),
        "errors": sum(o["error"] for o in outcomes),
        "win_steps": sum(o["steps"] for o in outcomes if o["win"]),
    }
    if detail:
        row["outcomes"] = "".join("W" if o["win"] else "E" if o["error"] else "-" for o in outcomes)
    return row


def evaluate(ledger, panel, scenes, proposals):
    programs = {k: controller(Recipe(**p["recipe"])) for k, p in proposals.items()}
    outcomes = ledger.batch(panel, scenes, programs)
    return {k: {**p, **score(programs[k], outcomes[k])} for k, p in proposals.items()}


def search(plan, proposals, ledger):
    groups = []
    for group, replies in zip(plan["groups"], proposals["founders"], strict=True):
        seed = group["seed"]
        generated = [Recipe(**row["recipe"]) for row in replies]
        founders = {
            "joint": generated,
            "staged": generated,
            "blind": [ev.blind(f"blind/{seed}/{i}") for i in range(3)],
        }
        paths = {m: [] for m in ev.METHODS}
        for _ in range(ev.SLOTS):
            pending = {m: ev.plan_slot(m, seed, founders[m], paths[m]) for m in ev.METHODS}
            rows = evaluate(ledger, "screen", group["screen"], pending)
            for m, row in rows.items():
                paths[m].append(row)
        top = {m: ev.elite(rows, ev.FINALISTS) for m, rows in paths.items()}
        require(all(len(items) == ev.FINALISTS for items in top.values()), "distinct finalists")
        checked = evaluate(
            ledger,
            "validate",
            group["validate"],
            {f"{m}/{i}": r for m, entries in top.items() for i, r in enumerate(entries)},
        )
        result = {}
        for m in ev.METHODS:
            finalists = [checked[f"{m}/{i}"] for i in range(ev.FINALISTS)]
            result[m] = {
                "screen": paths[m],
                "validate": finalists,
                "choice": min(finalists, key=ev.rank),
            }
        groups.append({"seed": seed, "methods": result})
    return {"groups": groups}


def refine(plan, searches, ledger):
    """An explicitly separate, higher budget controller for deployment."""
    initial = [INCUMBENT] + [
        Recipe(**g["methods"]["joint"]["choice"]["recipe"]) for g in searches["groups"]
    ]
    history = []
    for i, c in enumerate(initial):
        history.append(ev.record(c, history, None, "incumbent" if i == 0 else f"group_{i}"))
    pool = evaluate(ledger, "tune", plan["tune"], dict(enumerate(history)))
    history = list(pool.values())
    feedback = list(history)
    suggestions = [
        suggest(ledger, f"refine-{i}", ideas.request(i, feedback)) for i in range(len(ideas.REFINE))
    ]

    def trial(recipe, parent, origin):
        pending = ev.record(recipe, history, parent, origin)
        history.append(evaluate(ledger, "tune", plan["tune"], {0: pending})[0])

    for item in suggestions:
        base = len(history)
        trial(Recipe(**item["recipe"]), None, item["tag"])
        for j in range(5):
            best = min(history[base:], key=ev.rank)
            used = {Recipe(**r["recipe"]) for r in history}
            proposal = ev.mutate(Recipe(**best["recipe"]), f"{item['tag']}/{j}", used, fine=j >= 3)
            trial(proposal, best["slot"], "nearby")
    for j in range(ev.POLISH):
        # Keep exploring near the strongest prior robot even if model proposals
        # happen to beat it on the small tuning panel.
        candidates = history[:1] if j % 4 == 0 else None
        parent, child = ev.local(
            f"polish/{j}", history, candidates=candidates, fine=j >= ev.POLISH // 2
        )
        trial(child, parent, "polish")
    challengers = ev.elite([r for r in history if r["policy"] != history[0]["policy"]], 9)
    require(len(challengers) == 9, "challengers")
    final = evaluate(
        ledger, "confirm", plan["confirm"], dict(enumerate([history[0], *challengers]))
    )
    confirmation = list(final.values())
    return {
        "suggestions": suggestions,
        "tune": history,
        "confirm": confirmation,
        "choice": min(confirmation[1:], key=ev.rank),
    }


def assess(plan, searches, refined, ledger):
    recipe = Recipe(**refined["choice"]["recipe"])
    programs = {**policy.references(), **policy.variants(recipe)}
    require(sandbox.identifier(programs["selected"]) == refined["choice"]["policy"], "choice")
    finalists = {
        f"{g['seed']}/{m}": controller(Recipe(**result["choice"]["recipe"]))
        for g in searches["groups"]
        for m, result in g["methods"].items()
    }
    scenes = plan["assessment"]
    n = plan["overlap"]
    first = ledger.batch("test", scenes[:n], {**programs, **finalists})
    rest = ledger.batch("test", scenes[n:], programs)
    return {
        "policies": {
            k: score(source, first[k] + rest[k], detail=True) for k, source in programs.items()
        },
        "groups": {k: score(source, first[k], detail=True) for k, source in finalists.items()},
    }


def run(stage, plan, previous, ledger):
    if stage == "propose":
        return propose(plan, ledger)
    if stage == "search":
        return search(plan, previous["propose"], ledger)
    if stage == "refine":
        return refine(plan, previous["search"], ledger)
    require(stage == "assessment", "stage")
    return assess(plan, previous["search"], previous["refine"], ledger)
