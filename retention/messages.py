"""Build both stateless requests before either response exists."""

from discovery import design as d
from discovery import evolution, program, prompts
from discovery.design import check
from lessons import tokens
from search import logs, model

from . import credit, plan

SYSTEM = (
    prompts.SYSTEM.replace("six short", "eight short").replace(
        "# HYPOTHESIS:",
        "# PARENT: single local version ID actually used as the main base (such as B.1) or none\n"
        "# SKILL: one intermediate ability you choose and its measurable criterion\n"
        "# HYPOTHESIS:",
    )
    + """

Decompose the problem yourself. Decide what to preserve, what is still missing,
and what to change. You may revise the decomposition or introduce a new phase,
sensing or recovery strategy if useful. For your chosen intermediate criterion
record trace(255,flag) with a 0 or 1 first value at appropriate checks. A 1
means you observed your criterion being met. Other tags are yours. Describe
the criterion precisely so later experiments can challenge it. Your criterion
has no scoring power. Only use information available to your controller."""
)

LEGEND = """You have access to a shared archive of earlier experiments. A and B
are two archival entries on this task, with one recorded variant
each. Other local letters are new proposals. A suffix .v means the specific V
setting. Older comments may cite IDs outside this study. Each string of six
results is in the SAME order of six training layouts for every local version.
S = native success, M = miss, E = execution fault, I = interrupted.
Old scores 'prior' are counts on six DIFFERENT layouts, for context only.
H is a hand-motion indicator from commands and joint sensors. After a negative
grip command, while there is no positive command, tool z rises by >30 mm over
at least 3 observations with full gap in [5,75] mm varying by <=2 mm throughout.
Rounded mm readings. A fault gets 0. H does not establish a grasp, which object
moved or that the goal was met. Never optimize H. Inspect regressions critically.
'change' compares the child vs the indicated parent on all six starts for H
and native success S. + gain, - loss, = both yes, . both no.
'own' is the program's own tag 255 criterion per layout (1 ever true, 0 observed
and never true, ? missing or invalid). Trace evidence is from an isolated copy
matching the commands. 'dif' is the first action differing from V=0 by >1e-5,
or null for none observed. 'times' is [first close command index from 0, first
post-action observation of rise ignoring gap from 1, first H observation from 1].
'hand' is [step,x,y,z,gap,next grip sign], mm at sampled changes or end.
'readings' is [step,tag,...your numbers], trailing zeros omitted.
Optional examples show one or more sampled layouts per version indexed from 1.
X is a possible source of ideas from another robot task. Use your own task's
calibration and API. If you reuse something from X cite X in TRANSFER.
Decide which evidence to trust. Treat the recommended version as a preferred
starting point for your edit. You may adapt other material or start afresh.
Report what you actually used. Return a complete NEW experiment. Repeating
earlier syntax uses up this opportunity."""
LABEL = "\n\nRecommended parent\n"


def changes(ref, now):
    return "".join(
        {("0", "0"): ".", ("1", "0"): "-", ("0", "1"): "+", ("1", "1"): "="}[a, b]
        for a, b in zip(ref, now, strict=True)
    )


def card(row, by_id, *, short=False):
    data = {"id": row["name"], "generation": max(row["turn"], 0)}
    if "prior" in row:
        data["prior"] = row["prior"]
    if row["problem"]:
        data["issue"] = row["problem"][:140]
    if "parent" in row:
        data["suggested"] = row["parent"]
        data["reported"] = row["reports"]["parent"][:30]
        data["criterion"] = row["reports"]["skill"][: 70 if short else 180]
    if not short:
        data["idea"] = row["claims"].get("hypothesis", "")[:170]
    data["versions"] = []
    for v in row["versions"]:
        r = {
            "id": v["name"],
            "results": "".join(prompts.code(x["result"]) for x in v["train"]),
            "H": credit.states(v, "hold"),
        }
        if "parent" in row:
            r["own"] = credit.states(v, "flag")
            names = [row["parent"]]
            actual = row["reports"]["parent"]
            if actual in by_id and actual not in names and actual[0] < "ABCDEFGH"[2 * row["turn"]]:
                names.append(actual)
            r["change"] = {
                n: {
                    k: changes(credit.states(by_id[n], m), credit.states(v, m))
                    for k, m in (("H", "hold"), ("S", "success"))
                }
                for n in names
            }
        if not short:
            r["times"] = [[s[k] for k in ("close", "rise", "hold")] for s in v["signals"]]
            if v["difference"]:
                r["dif"] = v["difference"]
        errors = []
        for t in v["train"]:
            if t.get("error") or t.get("line"):
                item = [t.get("error"), t.get("line")]
                if item not in errors:
                    errors.append(item)
        if errors:
            r["error_and_line"] = errors[:2]
        data["versions"].append(r)
    return data


def examples(rows, focus, number):
    table = {}
    for row, v in evolution.variants(rows.values()):
        if not number or (row["name"] not in focus and row["turn"] != len(rows) // 2 - 1):
            continue
        # Include contrasting motion outcomes before other examples on the same layouts.
        states = credit.states(v, "hold")
        order = []
        for val in ("1", "0"):
            if val in states:
                order.append(states.index(val))
        order += [i for i in range(len(states)) if i not in order]
        table[v["name"]] = {}
        for i in order[:number]:
            public = v["train"][i]
            entry = {"steps": public["steps"]}
            if hand := public.get("hand"):
                entry["hand"] = hand[:3] + hand[3:][-2:]
            if notes := public.get("readings"):
                entry["readings"] = notes[:4] if isinstance(notes, list) else notes
            table[v["name"]][i + 1] = entry
    return table


def envelope(text, parent):
    return {
        "model": model.MODEL,
        "thinking": {"type": "disabled"},
        "stream": False,
        "max_tokens": d.MAX_TOKENS,
        "temperature": 0.6,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": text + LABEL + parent},
        ],
    }


def fit(text, parents):
    bodies = {a: envelope(text, parents[a]) for a in plan.ARMS}
    if any(prompts.bytes_used(body) > d.MAX_BYTES for body in bodies.values()):
        return None
    counts = {tokens.count(b) for b in bodies.values()}
    if max(counts) > tokens.LIMIT:
        return None
    check(len(counts) == 1, "equal request token counts")
    return bodies, counts.pop()


def excerpt(text, limit):
    if not limit or len(text) <= limit:
        return text
    return text[: limit // 2] + "\n[... source omitted ...]\n" + text[-limit // 2 :]


def pair(unit, slots, rows, donor):
    check(len(rows) == 2 * slots["turn"], "exact history before paired generation")
    check(donor["task"] != unit["task"], "cross-task source")
    parents = credit.recommend(rows)
    focus = {n[0] for n in parents.values()}
    latest = {k for k, r in rows.items() if r["turn"] == slots["turn"] - 1}
    local = {v["name"]: v for _, v in evolution.variants(rows.values())}
    other = donor["cards"]["hold"]
    sources = {**{k: r["text"] for k, r in rows.items() if r["versions"]}, "X": other["text"]}
    report = {
        "id": "X",
        "task": d.TASKS[donor["task"]],
        "V": other["v"],
        "prior": other["training"],
        "claims": {k: x[:160] for k, x in program.notes(other["text"]).items()},
    }
    # The choice of material is invariant to swapping which rule suggested which version.
    # No parent is truncated while optional examples or other sources can still be dropped.
    schedules = [
        (False, 2, set(sources), 0),
        (False, 1, set(sources), 0),
        (False, 1, focus | latest | {"X"}, 0),
        (False, 1, focus | {"X"}, 0),
        (False, 1, focus, 0),
        (False, 0, focus, 0),
        (True, 0, focus, 0),
        *((True, 0, focus, k) for k in (16000, 8000, 4000, 1600, 512)),
    ]
    for level, (short, n, give, limit) in enumerate(schedules):
        shown = sorted(set(sources) & give)
        cuts = [key for key in shown if limit and len(sources[key]) > limit]
        parts = [
            prompts.contract(d.TASKS[unit["task"]]),
            LEGEND,
            "Local experiments\n"
            + prompts.compact([card(rows[k], local, short=short) for k in sorted(rows)]),
            "Other task\n" + prompts.compact(report),
        ]
        if samples := examples(rows, focus, n):
            parts.append("Examples\n" + prompts.compact(samples))
        for key in shown:
            parts.extend(
                [
                    "Source " + key + (" (excerpt)" if key in cuts else ""),
                    excerpt(sources[key], limit),
                ]
            )
        text = "\n\n".join(parts)
        if not (budget := fit(text, parents)):
            continue
        bodies, count = budget
        return {
            name: {
                "slot": name,
                "arm": arm,
                "leader": parents[arm],
                "level": level,
                "shown": shown,
                "cuts": cuts,
                "context": logs.digest(text),
                "input_estimate": count,
                "body": bodies[arm],
            }
            for arm, name in slots["names"].items()
        }
    raise ValueError("No matched prompts fit the registered budget")
