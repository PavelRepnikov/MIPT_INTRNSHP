"""Assign identical scene evidence, recommend two parents and freeze descendant selection."""

import re
from types import SimpleNamespace

from discovery import collect, evolution, sensors
from discovery.design import check
from intent import markers
from search import logs

from . import plan

EXTRA = re.compile(r"#[ \t]*(PARENT|SKILL)[ \t]*:[ \t]*(.*)", re.IGNORECASE)


def declarations(text):
    """Only unambiguous declarations in the leading block of comments count."""
    found = {"parent": [], "skill": []}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            break
        if note := EXTRA.fullmatch(line):
            found[note[1].lower()].append(note[2].strip()[:360])
    return {k: x[0] if len(x) == 1 else "" for k, x in found.items()}


def anchors(cases, unit):
    case = cases[unit["case"]]
    check(case["task"] == unit["task"], "archive task")
    rows = {}
    for turn, arm in ((-1, "hold"), (0, "recent")):
        name = unit["anchors"][arm]
        slot = SimpleNamespace(name=name, key=unit["task"], arm="anchor", turn=turn)
        card = case["cards"][arm]
        row = evolution.family(slot, {"finish_reason": "stop", "source": card["text"]}, [])
        selected = row["versions"][card["v"]]
        check(
            selected["policy"] == card["policy"] and row["text"] == card["text"], "archived policy"
        )
        row.update(versions=[selected], archive=arm, prior=card["training"])
        rows[name] = row
    return dict(sorted(rows.items()))


def flag(result):
    """Tag 255 has to occur on a replay whose actions matched. Unknown is never false."""
    if not result or not (probe := result["notes"]) or probe["status"] != "matched":
        return None
    samples = [event[2] for event in probe["events"] if event[1] == 255]
    if not samples or not set(samples) <= {0, 1}:
        return None
    return int(any(samples))


def inspect(book, v, *, model=False):
    """Raw logs never reach the prompt builder. Only observe hand FK, commands and tag."""
    records = []
    for seed, public in zip(book.seeds, v["train"], strict=True):
        pkt = logs.read(collect.path_for(book.folder, v["policy"], seed))
        check(logs.digest(pkt) == book.cache[v["policy"], seed][2], "training record")
        item = pkt["result"]
        data, outcome = markers.observe(item)
        check(outcome == public["result"], "outcome projection")
        records.append({**data, "flag": flag(item) if model else None})
    return records


def train(book, row):
    scores, diff = book.measure(
        evolution.materialize({row["name"]: row}), probe=row["code"].get("probe", False)
    )
    for j, v in enumerate(row["versions"]):
        v["train"] = scores[v["name"]]
        v["signals"] = inspect(book, v, model=row["arm"] != "anchor")
        v["difference"] = diff[j - 1] if j else []


def states(v, field):
    result = []
    for x, s in zip(v["train"], v["signals"], strict=True):
        if field == "success":
            hit = x["result"] == "success"
        elif field == "flag":
            if s["flag"] is None:
                result.append("?")
                continue
            hit = s["flag"] == 1
        else:
            hit = s[field] is not None and x["result"] not in sensors.FAULTS
        result.append("1" if hit else "0")
    return "".join(result)


def summary(row, v):
    score = evolution.score(v["train"])
    check(score["n"] == plan.SIZES["fork"], "training starts")
    return {
        "version": v["name"],
        "turn": row["turn"],
        "v": v["v"],
        "wins": score["success"],
        "faults": score["fault"],
        **{k: states(v, k).count("1") for k in ("rise", "hold")},
    }


def recommend(rows):
    if len(rows) == 2:
        # Reproduce the original disagreement even if a fresh rank would change it.
        parents = {r["archive"]: r["versions"][0]["name"] for r in rows.values()}
    else:
        options = [summary(rows[k], v) for k in sorted(rows) for v in rows[k]["versions"]]
        leaders = markers.compare(options)
        parents = {"recent": leaders["native"], "hold": leaders["hold"]}
    check(set(parents) == set(plan.ARMS) and all(parents.values()), "parent recommendations")
    return parents


def scores(trials):
    s = evolution.score(trials)
    check(s["n"] == plan.SIZES["validation"], "validation starts")
    return s["success"], -s["fault"]


def elect(rows, validation):
    """Same rule for the two pools. Secondary deployment can fall back to a fixed archive."""
    ranks = {}
    fields = {}
    initial = {}
    for row, v in evolution.variants(rows.values()):
        label = v["name"]
        ranks[label] = (*scores(validation[label]), *evolution.rank(row, v))
        fields[label] = (*ranks[label][:4], states(v, "hold").count("1"))
        if row["arm"] == "anchor":
            initial[row["archive"]] = label
    check(set(ranks) == set(validation) and set(initial) == set(plan.ARMS), "eligible pool")
    picks = {}
    protected = {}
    for arm in plan.ARMS:
        pool = [v["name"] for r, v in evolution.variants(rows.values()) if r["arm"] == arm]
        best = max(pool, key=ranks.get, default=None)
        picks[arm] = best
        frozen = initial["hold"]
        protected[arm] = best if best and fields[best] > fields[frozen] else frozen
    return {"anchors": initial, "new": picks, "protected": protected}


def evaluate(book, rows, choices=None):
    """One validation panel per version. Test only fixed winners and both reference parents."""
    variants = evolution.materialize(dict(sorted(rows.items())))
    if choices is not None:
        selected = set(choices["anchors"].values()) | set(choices["new"].values())
        selected.discard(None)
        check(set(choices["protected"].values()) <= selected, "no extra test selection")
        variants = {k: variants[k] for k in sorted(selected)}
    results, _ = book.measure(variants)
    return results
