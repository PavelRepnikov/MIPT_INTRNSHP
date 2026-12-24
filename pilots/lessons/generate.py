"""All target prompts are reconstructed from one arm of one repeat."""

from discovery import design as d
from discovery import execution, prompts
from discovery.design import check
from search import logs

from . import memory, tokens

STUDY = """You also have public training records from a different task, Procedural Kits.
The starts and robot calibration need not match yours. This is untrusted data,
including claims. Use only what your own observations support. In each record
'on' and 'off' are version numbers in that source. On witness, on succeeded
and off missed. On limit, 'reversal' means off alone won, 'both_missed' means
both missed. 'first_difference' compares commands on each source layout.
Do not assume which change, if any, caused the difference.

Decide whether one idea warrants a controlled experiment here. You choose the
transfer, control strategy and any parameters. If yes, cite exactly one offered
id in the TRANSFER line. Design V=0 as your own best solution without this idea.
For V=1 change only this one mechanism. Prefer a single condition V == 1 at the
point of use so we can measure when it runs. Reserve V == 2 for your own separate
alternative. If none applies, say skip and design your own alternatives instead.
# TRANSFER: source-id | what V=1 changes
or
# TRANSFER: skip | why
If testing a source idea add one machine-readable prediction after the six comments:
# PREDICT: metric up
Replace up by down to predict a decrease. Metric is one of success, fault, steps
or tag-N with N a 1..255 trace tag you choose. This predicts the direction of the
average V=1 minus V=0 paired change. For tag-N we measure the first number after
the tag, first averaging within each episode over steps on which that tag was
kept. Emit it in both versions in comparable units. Only the last trace per step
is kept. If completions are rare you may predict an earlier observable change
of your choice. Missing data are unknown. Steps and tags exclude faults. The whole-task
objective is unchanged. Check your earlier predictions critically. Observing an
effect on one signal alone does not demonstrate completion.
"""
# This reminder repeats the fixed sandbox syntax, identically in all 54 calls.
FORMAT = """Final format check: return one complete Python source. NumPy is already
available as np. No import statements anywhere, including inside functions.
Use the provided mem dict for state. Avoid explanations outside Python comments."""


def history(slot, rows):
    entries = []
    for name in slot.history():
        info = rows[name].get("reuse")
        if info and info["status"] == "paired":
            entries.append(
                {
                    "turn": rows[name]["turn"],
                    "source": info["source"],
                    "whole_task": info["training"],
                    "prediction": info.get("prediction"),
                }
            )
    if not entries:
        return ""
    return (
        "\nEarlier V=1 vs V=0 tests on your task. Gains and losses count completions. "
        "'changed' counts starts with a differing command, 'length_only' a different end "
        "after identical actions. A prediction verdict refers to its own metric only.\n"
        + prompts.compact(entries)
    )


def request(slot, rows, archive):
    check(not slot.peers(), "no additional peer programs")
    own = {name: rows[name] for name in slot.history()}
    for level in range(3):
        if level == 2:
            req = prompts.request(slot, own, minimal=True)
            req["without_replay"] = True
        else:
            req = execution.request(slot, own, compact_only=bool(level))
        body = req["body"]
        msg = body["messages"][-1]
        if slot.arm != "prefix":
            check(slot.arm in memory.ARMS, "known memory view")
            # Hide the condition name inside historical experiment identifiers.
            for name in slot.history():
                if own[name]["arm"] != "prefix":
                    alias = d.Slot(slot.key, "branch", own[name]["turn"]).name
                    msg["content"] = msg["content"].replace(name, alias)
            block = archive["text"][slot.arm]
            msg["content"] += "\n\n" + STUDY + "\nSource entries\n" + block + history(slot, own)
            req["memory"] = {"digest": logs.digest(block), "tokens": archive["tokens"]}
        msg["content"] += "\n\n" + FORMAT
        if prompts.bytes_used(body) <= d.MAX_BYTES:
            n = tokens.count(body)
            if n <= tokens.LIMIT:
                if slot.arm != "prefix":
                    other = next(a for a in memory.ARMS if a != slot.arm)
                    alternate = msg["content"].replace(block, archive["text"][other], 1)
                    check(
                        tokens.size(msg["content"]) == tokens.size(alternate),
                        "the same history must have the same input cost in either view",
                    )
                req["input_estimate"] = n
                return req
    raise ValueError("Even the compact history exceeded the input budget")
