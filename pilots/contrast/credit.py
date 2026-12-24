"""Separate histories with identical training rank, budgets and selection criteria."""

from types import SimpleNamespace

from discovery import collect, evolution, program
from discovery.design import check
from evaluator import sandbox
from intent import markers
from search import logs

from . import plan, signals


def anchors(cases, unit):
    case = cases[unit["case"]]
    check(case["task"] == unit["task"], "archive task")
    rows = {}
    for turn, name in ((-1, "A"), (0, "B")):
        slot = SimpleNamespace(name=name, key=unit["task"], arm="anchor", turn=turn)
        card = case["cards"][name]
        row = evolution.family(slot, {"finish_reason": "stop", "source": card["text"]}, [])
        check(row["text"] == card["text"], "archived source")
        versions = []
        for v in card["variants"]:
            option = row["versions"][v["v"]]
            check(option["policy"] == v["policy"], "archived bytes")
            versions.append(option)
        row["versions"] = versions
        rows[name] = row
    rows["B"]["base"] = rows["A"]["versions"][0]["name"]
    return rows


def local(rows, arm):
    check(arm in plan.ARMS, "known branch")
    return {k: v for k, v in sorted(rows.items()) if v["arm"] in ("anchor", arm)}


def aliases(rows):
    return {k: chr(66 + row["turn"]) for k, row in rows.items()}


def propose(slot, request, answer, history):
    names = aliases(history)
    public = [{**r, "name": names[k]} for k, r in history.items()]
    row = evolution.family(slot, answer["generation"], public)
    reports = signals.declarations(row["text"])
    actual = {
        f"{names[r['name']]}.{v['v']}": v["name"] for r, v in evolution.variants(history.values())
    }
    check(request["leader"] in actual.values(), "parent in own history")
    row.update(
        parent=request["leader"],
        base=actual.get(reports["parent"], request["leader"]),
        declared=actual.get(reports["parent"]),
        response=logs.digest(answer),
        reports=reports,
    )
    for v in row["versions"]:
        v["policy"] = sandbox.identifier(signals.bind(row["text"], v["v"]))
    return row


def materialize(rows):
    result = {}
    for row, v in evolution.variants(rows.values()):
        binder = program.bind if row["arm"] == "anchor" else signals.bind
        source = binder(row["text"], v["v"])
        check(sandbox.identifier(source) == v["policy"], "policy identity")
        result[v["name"]] = source
    return result


def inspect(book, v, model):
    records = []
    for seed, public in zip(book.seeds, v["train"], strict=True):
        pkt = logs.read(collect.path_for(book.folder, v["policy"], seed))
        check(logs.digest(pkt) == book.cache[v["policy"], seed][2], "training record")
        item = pkt["result"]
        data, outcome = markers.observe(item)
        check(outcome == public["result"], "public projection")
        # A and B predate this reporting protocol. They cannot provide these signals.
        records.append({**data, "self": signals.read(item) if model else None})
    return records


def train(book, row, history=None):
    scores, diff = book.measure(materialize({row["name"]: row}), probe=True)
    for j, v in enumerate(row["versions"]):
        v["train"] = scores[v["name"]]
        v["signals"] = inspect(book, v, model=row["arm"] != "anchor")
        v["difference"] = diff[j - 1] if j else []
        if history is not None:
            base = next(
                b for _, b in evolution.variants(history.values()) if b["name"] == row["base"]
            )
            v["compare"] = [
                collect.first_difference(
                    book.cache[base["policy"], s][1], book.cache[v["policy"], s][1]
                )
                for s in book.seeds
            ]


def elect(rows, validation):
    """Pick only new entries. The fixed reference has no influence on either selection."""
    ranks = {}
    for row, v in evolution.variants(rows.values()):
        if row["arm"] == "anchor":
            continue
        s = evolution.score(validation[v["name"]])
        check(s["n"] == plan.SIZES["validation"], "validation starts")
        ranks[v["name"]] = (s["success"], -s["fault"], *evolution.rank(row, v))
    check(set(ranks) == set(validation), "eligible new programs only")
    picks = {}
    for arm in plan.ARMS:
        pool = [v["name"] for r, v in evolution.variants(rows.values()) if r["arm"] == arm]
        picks[arm] = max(pool, key=ranks.get, default=None)
    return {"new": picks, "initial": dict.fromkeys(plan.ARMS, "B.0")}


def evaluate(book, rows, choices=None):
    variants = materialize(dict(sorted(rows.items())))
    if choices is not None:
        selected = set(choices["new"].values()) | {"B.0"}
        selected.discard(None)
        variants = {k: variants[k] for k in sorted(selected)}
    else:
        variants = {k: v for k, v in variants.items() if k[0] not in "AB"}
    results, _ = book.measure(variants, probe=True)
    return results
