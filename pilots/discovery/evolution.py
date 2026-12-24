"""Selection uses native completions and execution failures. All stages are model decisions."""

from evaluator import sandbox
from search.program import functions

from . import design as d
from . import program, sensors


def zeros():
    return {"success": 0, "fault": 0, "n": 0}


def score(trials):
    result = zeros()
    for data in trials:
        status = data["result"]
        d.check(status in sensors.OUTCOMES, "outcome")
        result["success"] += int(status == "success")
        result["fault"] += int(status in sensors.FAULTS)
        result["n"] += 1
    return result


def family(slot, generation, history):
    row = {
        "name": slot.name,
        "task": slot.key,
        "arm": slot.arm,
        "turn": slot.turn,
        "text": "",
        "claims": {},
        "problem": "",
        "code": {},
        "versions": [],
    }
    if generation is None:
        row["problem"] = "Reserved request has no durable reply."
        return row
    text = functions(generation["source"])
    row["claims"] = program.notes(text)
    row["text"] = text
    if generation["finish_reason"] != "stop":
        row["problem"] = "Incomplete reply. Return a shorter complete source."
        return row
    try:
        info = program.inspect(text)
    except ValueError as exc:
        row["problem"] = str(exc)[:180]
        return row
    row["code"] = info
    for earlier in history:
        if earlier["code"].get("identity") == info["identity"]:
            row["problem"] = "Equivalent Python syntax to " + earlier["name"]
            return row
    for v in range(info["variants"]):
        source = program.bind(text, v)
        row["versions"].append(
            {"name": f"{slot.name}.{v}", "v": v, "policy": sandbox.identifier(source), "train": []}
        )
    return row


def variants(history):
    for row in history:
        for version in row["versions"]:
            yield row, version


def rank(row, version):
    data = score(version["train"])
    return (data["success"], -data["fault"], row["turn"], -version["v"])


def leader(history):
    return max(variants(history), key=lambda p: rank(*p), default=None)


def pool(key, arm):
    """IDs eligible for each frozen selection. Never use another arm's post-fork trials."""
    d.check(key in d.TASKS and arm in d.CHOICES, "comparison choice")
    choice = arm.removesuffix("_v0")
    return [
        s.name
        for s in d.schedule()
        if s.key == key
        and (s.arm == "prefix" or s.arm == choice)
        and (choice != "initial" or s.turn <= d.FOUNDERS)
    ]


def elect(key, rows, validation):
    selections = {}
    for arm in d.CHOICES:
        allowed = [rows[name] for name in pool(key, arm)]
        candidates = []
        for row, v in variants(allowed):
            if arm.endswith("_v0") and v["v"] != 0:
                continue
            data = score(validation[v["name"]])
            d.check(data["n"] == d.SIZES["validation"], "complete validation panel")
            d.check(len(v["train"]) == d.SIZES["train"], "complete training panel")
            order = (data["success"], -data["fault"], *rank(row, v))
            candidates.append((order, v["name"]))
        selections[arm] = max(candidates)[1] if candidates else None
    return selections


def materialize(rows):
    result = {}
    for row, v in variants(rows.values()):
        source = program.bind(row["text"], v["v"])
        d.check(sandbox.identifier(source) == v["policy"], "policy identity")
        result[v["name"]] = source
    return result
