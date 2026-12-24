"""Change only sample selection for a fixed branch history and projected evidence."""

from discovery import design as d
from discovery import evolution, program, prompts
from discovery.design import check
from lessons import tokens
from retention import repack
from retention.credit import states
from retention.messages import LABEL, changes, excerpt
from search import logs, model

from . import credit, plan

SYSTEM = (
    prompts.SYSTEM.partition("To investigate your hypothesis")[0]
    + """Make this experiment interpretable. Identify one change. Instrument it:
trace(255, r, e, *values) once per act, with up to 4 optional finite scalar
values (abs <= 1024). r=1 when actually executing the changed behavior on
this step, 0 otherwise. e tests the intended PHYSICAL consequence using
available sensor evidence YOU choose. e=1 observed, e=0 checked and absent.
Use -1 for either field if unknown. Check e on LATER observations, separately
from the trigger. A timer or the sent command alone cannot confirm the effect.
Use the same definitions across V. Check even on alternatives when possible.
The last 255 call on a step takes precedence over debug trace(tag,*values)
with tags 1..254 and up to 6 scalars. These signals have no scoring power.
Use previous measurements to question your assumptions, distinguish an edit
that never ran from an ineffective one, and choose what to try next. You may
change the decomposition, sensing, control phases or recovery as needed.

Start the source with ten short single-line Python comments in this format.
# PARENT: single local version ID actually used as the main base, e.g. B.1, or none
# RUN: precise behavior marked by r=1
# EFFECT: independent physical observation marked by e=1 and how you measure it
# BET: 0>1
# HYPOTHESIS:"""
    + prompts.SYSTEM.partition("# HYPOTHESIS:")[2]
    + """
In BET replace 0>1 by your prediction i>j using two different V indices.
Predict which will more often show r=1 followed on a later step by e=1
on new layouts. Write just those digits and >. Use meaningful comparisons."""
)

LEGEND = """A is one earlier version. B is a three-variant revision based on A.
Both are archived model experiments. C and later are your own new experiments.
A letter followed by .v means the specific V setting, including for PARENT.
Comments in older sources can refer to IDs outside this history. You may use
any visible material or start afresh. Report your actual main base. Submit a
NEW experiment. Repeating earlier syntax uses up this opportunity.
All local versions were tested on the SAME six training layouts in order.
Each string or array has one entry per layout. S native success, M miss,
E fault, I interrupted. H is hand motion from commands and joint sensors.
After a negative grip command, while there is no positive command, tool z rises
by >30 mm over at least 3 observations with full gap in [5,75] mm varying
by <=2 mm throughout. Rounded mm readings. A fault gets 0. H does not establish
a grasp or which object moved. Never optimize H. 'change' vs base for H
and success S is + gain, - loss, = both yes, . both no.
'times' is [first close command from 0, first rise ignoring gap from 1, first H
from 1]. 'dif' vs V=0 and 'vs_base' are the first command differing by >1e-5
or unequal length, from 0 (null if equal or unavailable).
Only C and later use the new trace(255,r,e,...) format. R and W report r and e
ever 1. L is e strictly AFTER the first r=1. 0 explicit negatives with no
positive in scope, ? missing, unavailable or invalid. 'at' is the first
positive step for [R,W,L], from 0 before that action. 'checks' counts explicit
R and later e samples. Sparse reports can miss events. A first W before or at R
may challenge your causal story. BET refers to the count of layouts with L=1.
Examples are indexed by layout from 1. 'hand' is [step,x,y,z,gap,next grip sign]
in mm at sampled changes or end. 'readings' is [step,tag,...your numbers]
from an isolated copy matching commands, trailing zeros omitted. Errors refer
to your source starting at line 1. X is an optional idea from a different task.
Use your own sensors and calibration. If you reuse something from X cite X in
TRANSFER. Give a brief, evidence-based update in LEARNED."""

MARK = "\n\nExamples\n"


def card(row, ids, versions):
    def alias(k):
        return ids[k[0]] + k[1:]

    data = {"id": alias(row["name"]), "idea": row["claims"].get("hypothesis", "")[:200]}
    if row["problem"]:
        data["issue"] = row["problem"][:160]
    if "base" in row:
        data["base"] = alias(row["base"])
    if "parent" in row:
        data["suggested"] = alias(row["parent"])
        data.update({k: text[:220] for k, text in row["reports"].items()})
    data["versions"] = []
    for v in row["versions"]:
        r = {
            "id": alias(v["name"]),
            "results": "".join(prompts.code(x["result"]) for x in v["train"]),
            "H": states(v, "hold"),
            "times": [[s[k] for k in ("close", "rise", "hold")] for s in v["signals"]],
        }
        if "base" in row:
            base = versions[row["base"]]
            r["change"] = {
                k: changes(states(base, m), states(v, m))
                for k, m in (("H", "hold"), ("S", "success"))
            }
        if "parent" in row:
            tracks = [s["self"] for s in v["signals"]]
            for k, field in zip("RWL", ("run", "witness", "effect"), strict=True):
                r[k] = "".join(str(s[field]) if s[field] is not None else "?" for s in tracks)
            r["at"] = [[s[k] for k in ("run_at", "witness_at", "effect_at")] for s in tracks]
            r["checks"] = [[s["samples"], s["after_checks"]] for s in tracks]
            r["vs_base"] = v["compare"]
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


def ordinary(pool, cards, focus, n):
    """Fourth pilot's per-version order. Prioritize a contrast in H within each version."""
    table = {}
    for key in sorted(pool):
        if key[0] not in focus:
            continue
        h = cards[key]["H"]
        first = [h.index(x) for x in "10" if x in h]
        order = first + [i for i in range(len(h)) if i not in first]
        table[key] = {str(i + 1): pool[key][i] for i in order[:n]}
    return table


def envelope(text):
    return {
        "model": model.MODEL,
        "thinking": {"type": "disabled"},
        "stream": False,
        "max_tokens": d.MAX_TOKENS,
        "temperature": 0.6,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": text},
        ],
    }


def request(unit, slot, arm, rows, donor):
    check(
        {r["arm"] for r in rows.values()} <= {"anchor", arm} and len(rows) == slot["turn"] + 1,
        "own earlier proposals only",
    )
    ids = credit.aliases(rows)
    versions = {v["name"]: v for _, v in evolution.variants(rows.values())}
    cards = [card(row, ids, versions) for row in rows.values()]
    table = {v["id"]: v for c in cards for v in c["versions"]}
    pool = {ids[k[0]] + k[1:]: [repack.sample(t) for t in v["train"]] for k, v in versions.items()}
    leader, best = evolution.leader(rows.values())
    top = ids[leader["name"]]
    parent = top + "." + str(best["v"])
    latest = next(c for c in reversed(cards) if c["versions"])
    parents = {v["id"]: latest["base"] for v in latest["versions"]}
    recent = latest["id"]
    focus = {top, recent}
    base = latest["base"][0]
    sources = {ids[k]: r["text"] for k, r in rows.items() if r["versions"]}
    sources["X"] = donor["cards"]["B"]["text"]
    other = {
        "id": "X",
        "task": d.TASKS[donor["task"]],
        "claims": {k: x[:160] for k, x in program.notes(sources["X"]).items()},
    }
    header = "\n\n".join(
        [
            prompts.contract(d.TASKS[unit["task"]]),
            LEGEND,
            "Local experiments\n" + prompts.compact(cards),
            "Other task\n" + prompts.compact(other),
        ]
    )
    levels = [
        (set(sources), 0, 2),
        (focus | {base, "X"}, 0, 2),
        (focus | {base}, 0, 2),
        (focus, 0, 2),
        ({top}, 0, 2),
        ({top}, 0, 1),
        *(({top}, k, 1) for k in (16000, 8000, 4000, 1600, 512)),
    ]
    for level, (keep, limit, n) in enumerate(levels):
        shown = sorted(set(sources) & keep)
        cuts = [k for k in shown if limit and len(sources[k]) > limit]
        footer = (
            "".join(
                "\n\nSource "
                + k
                + (" (excerpt)" if k in cuts else "")
                + "\n"
                + excerpt(sources[k], limit)
                for k in shown
            )
            + LABEL
            + parent
        )

        def body(samples, footer=footer):
            payload = {k: dict(sorted(v.items())) for k, v in sorted(samples.items())}
            return envelope(header + MARK + prompts.compact(payload) + footer)

        standard = ordinary(pool, table, focus, n)
        baseline = body(standard)
        if prompts.bytes_used(baseline) > d.MAX_BYTES or tokens.count(baseline) > tokens.LIMIT:
            continue
        ceiling = tokens.count(baseline)

        def fits(examples, ceiling=ceiling, body=body):
            b = body(examples)
            return prompts.bytes_used(b) <= d.MAX_BYTES and tokens.count(b) <= ceiling

        # Use the same frozen family-first rule on each history, including the control.
        # Only one body is sent. The alternative digest is for the offline exposure audit.
        path = plan.name(unit["case"], unit["repeat"])
        pairs = repack.priority(path, slot["turn"], "paired_h", table, parents)
        chosen = repack.choose(pairs, pool, repack.size(standard), fits, family=True)
        tables = {"standard": standard, "paired": chosen or standard}
        bodies = {k: body(v) for k, v in tables.items()}
        return {
            "slot": slot["names"][arm],
            "arm": arm,
            "leader": best["name"],
            "local": parent,
            "aliases": ids,
            "latest": recent,
            "base": latest["base"],
            "level": level,
            "shown": shown,
            "cuts": cuts,
            "common": logs.digest(body({})),
            "fallback": not chosen,
            "sample": {
                k: {
                    "indices": {v: sorted(idx) for v, idx in samples.items()},
                    "size": repack.size(samples),
                    "tokens": tokens.count(bodies[k]),
                    "hash": logs.digest(bodies[k]),
                }
                for k, samples in tables.items()
            },
            "input_estimate": tokens.count(bodies[arm]),
            "body": bodies[arm],
        }
    raise ValueError("No experiment prompt fits the registered budget")


def pair(unit, slot, rows, donor):
    check(donor["task"] != unit["task"], "cross-task source")
    result = {
        slot["names"][arm]: request(unit, slot, arm, credit.local(rows, arm), donor)
        for arm in plan.ARMS
    }
    if slot["turn"] == 1:
        a, b = result.values()
        check(a["common"] == b["common"] and a["sample"] == b["sample"], "shared start")
    return result
