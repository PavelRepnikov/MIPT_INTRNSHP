"""Public paired measurements and model-authored predictions, separate from selection."""

import math
import re
from statistics import mean

from discovery import collect, contrast, sensors
from discovery.design import check
from search import logs

PREDICT = re.compile(
    r"^#[ \t]*PREDICT:[ \t]*(success|fault|steps|tag-[1-9][0-9]{0,2})[ \t]+(up|down)[ \t]*$",
    re.MULTILINE,
)


def forecast(text):
    matches = PREDICT.findall(text)
    if len(matches) != 1:
        return None
    metric, direction = matches[0]
    if metric.startswith("tag-") and int(metric[4:]) > 255:
        return None
    return {"metric": metric, "direction": direction}


def reading(metric, trial, notes=None):
    if metric == "success":
        return int(trial["result"] == "success")
    if metric == "fault":
        return int(trial["result"] in sensors.FAULTS)
    if trial["result"] in sensors.FAULTS:
        return None
    if metric == "steps":
        return trial["steps"]
    if not notes or notes["status"] != "matched":
        return None
    values = [e[2] for e in notes["events"] if e[1] == int(metric[4:])]
    return mean(values) if values else None


def verdict(prediction, measured):
    deltas = [b - a for a, b in measured if a is not None and b is not None]
    delta = mean(deltas) if deltas else None
    if delta is None:
        status = "unknown"
    elif math.isclose(delta, 0, abs_tol=1e-6):
        status = "flat"
    else:
        status = "agrees" if (delta > 0) == (prediction["direction"] == "up") else "opposite"
    return {
        **prediction,
        "paired": len(deltas),
        "missing": len(measured) - len(deltas),
        "higher": sum(x > 1e-6 for x in deltas),
        "lower": sum(x < -1e-6 for x in deltas),
        "mean_change": delta,
        "verdict": status,
    }


def assess(book, versions, prediction):
    examples = []
    for i, seed in enumerate(book.seeds):
        pair = []
        for v in versions[:2]:
            trial = v["train"][i]
            notes = None
            if prediction["metric"].startswith("tag-"):
                packet = logs.read(collect.path_for(book.folder, v["policy"], seed))
                check(book.cache[v["policy"], seed][2] == logs.digest(packet), "forecast evidence")
                notes = (packet["result"] or {}).get("notes")
            pair.append(reading(prediction["metric"], trial, notes))
        examples.append(pair)
    return verdict(prediction, examples)


def attribution(row, offered):
    claim = row["claims"].get("transfer", "")
    cited = [n for n in offered if re.search(r"\b" + re.escape(n) + r"\b", claim)]
    header, _, reason = claim.partition("|")
    name = header.strip()
    result = {"offered": offered, "peer_ids_in_claim": cited, "asked": True}
    if not row["versions"]:
        status = "rejected"
    elif not reason.strip():
        status = "unformatted"
    elif name.lower() == "skip":
        status = "declined"
    elif cited != [name]:
        status = "invalid_source"
    elif len(row["versions"]) < 2:
        status = "no_alternative"
    else:
        a, b = row["versions"][:2]
        status = "paired"
        result.update(
            source=name,
            training=contrast.compare(a["train"], b["train"], row["first_move_diff"][0]),
        )
    return {**result, "status": status}
