"""Link a stated V=1 experiment to issued commands and measured tool positions."""

import re
from fractions import Fraction

from discovery import collect, sensors
from discovery.design import check
from lessons import feedback
from search import logs

METRICS = (
    "close_step",
    "close_x_mm",
    "close_y_mm",
    "close_z_mm",
    "gap5_mm",
    "min_z_mm",
    "arm_steps",
    "turn_steps",
    "close_runs",
)
HEADER = re.compile(r"#[ \t]*EXPECT[ \t]*:", re.IGNORECASE)
EXPECT = re.compile(
    r"([a-z0-9_]+)[ \t]+(up|down)[ \t]+([0-9]{1,5}(?:\.[0-9]{1,3})?)"
    r"(?:[ \t]*\|[^\n]*)?",
    re.IGNORECASE,
)


def intention(text):
    """Only parse an unambiguous comment before the first Python statement."""
    declarations = []
    for line in text.split("\n"):
        line = line.strip()
        if line and not line.startswith("#"):
            break
        if tag := HEADER.match(line):
            declarations.append(line[tag.end() :].strip())
    if len(declarations) != 1 or not (claim := EXPECT.fullmatch(declarations[0])):
        return None
    metric, direction, number = claim.groups()
    if metric.lower() not in METRICS or not 0 < float(number) <= 10000:
        return None
    return {"metric": metric.lower(), "direction": direction.lower(), "minimum": float(number)}


def sample(actions, hand, outcome):
    """Only seven bounded command channels and rounded hand FK enter the feature vector."""
    if actions is None:
        return None
    summary = feedback.observe(actions)
    n = len(actions)
    check(
        len(hand) == n + 1
        and all(len(p) == 4 and all(type(x) is int and abs(x) < 10000 for x in p) for p in hand),
        "public tool and opening in mm",
    )
    if not n or outcome in sensors.FAULTS:
        return None
    check(outcome in sensors.OUTCOMES, "scored outcome")
    t = summary["close"]
    signals = {
        "close_step": t,
        **{f"close_{axis}_mm": None if t is None else hand[t][i] for i, axis in enumerate("xyz")},
        "gap5_mm": hand[t + 5][3] if t is not None and t + 5 <= n else None,
        "min_z_mm": min(v[2] for v in hand),
        "arm_steps": summary["arm"],
        "turn_steps": summary["turn"],
        "close_runs": sum(
            cmd[6] < 0 and (i == 0 or actions[i - 1][6] >= 0) for i, cmd in enumerate(actions)
        ),
    }
    check(tuple(signals) == METRICS, "registered metric order")
    return signals


def pairs(samples, metric):
    """Index the same layout in both arms. Never impute a missing or censored measure."""
    if len(samples) < 2:
        return []
    return [
        [left.get(metric) if left else None, right.get(metric) if right else None]
        for left, right in zip(*samples[:2], strict=True)
    ]


def verdict(claim, readings):
    values = [b - a for a, b in readings if a is not None and b is not None]
    delta = Fraction(sum(values), len(values)) if values else None
    if delta is None:
        label = "unknown"
    elif not delta:
        label = "flat"
    elif (delta > 0) != (claim["direction"] == "up"):
        label = "opposite"
    elif abs(delta) >= Fraction(str(claim["minimum"])):
        label = "met"
    else:
        label = "short"
    return {
        **claim,
        "pairs_v0_v1": readings,
        "n": len(values),
        "mean_v1_minus_v0": float(round(delta, 5)) if delta is not None else None,
        "verdict": label,
    }


def assess(text, problem, variants):
    """Use only the projected fields. Results and faults are counted separately from intent."""
    actions = [[s[0] for s in v] for v in variants]
    audit = feedback.packet(text, problem, actions)
    claim = intention(text)
    if claim is None:
        audit["expect"] = "missing_or_malformed"
    elif len(variants) < 2:
        audit["expect"] = "no_comparison"
    else:
        data = [[sample(*s) for s in v] for v in variants[:2]]
        audit["expect"] = verdict(claim, pairs(data, claim["metric"]))
    return audit


def project(result):
    if result is None:
        return None, None, "interrupted"
    ep = result["episode"]
    return ep["actions"], result["hand"], ep["outcome"]


def attach(row, book):
    """Book already validated commands and FK. Recheck the raw binding before projection."""
    data = []
    for v in row["versions"]:
        panel = []
        for i, seed in enumerate(book.seeds):
            path = collect.path_for(book.folder, v["policy"], seed)
            raw = logs.read(path)
            check(book.cache[v["policy"], seed][2] == logs.digest(raw), "bound training record")
            entry = project(raw["result"])
            check(entry[2] == v["train"][i]["result"], "same training outcome")
            panel.append(entry)
        data.append(panel)
    row["audit"] = assess(row["text"], row["problem"], data)
