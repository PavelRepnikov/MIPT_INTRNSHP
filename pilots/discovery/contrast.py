"""Ask the model for its own controlled transfer experiment in a new lab run."""

import re
from collections import Counter

from . import design as d
from . import donors, execution, prompts, sensors

ARMS = ("transfer", "contrast")
TEST = """Run a controlled test of transfer, if a report from another task is relevant.
You choose the source experiment and decide what to borrow or adapt from it.
V=0 is your best local design without this particular idea. For V=1 change only
the proposed mechanism, keeping the rest identical. V=2 is your own alternative.
In EXPECT predict a measurable effect of V=1 relative to V=0. In TRANSFER use
exactly one ID from the offered list, followed by a vertical bar and what
changed. Use this format even when adapting an idea to a different robot.
# TRANSFER: source-ID | what changed in V=1
If none is useful, design your own alternatives and explain the decision.
# TRANSFER: skip | reason
Your own earlier experiment cannot be the donor. Negative findings are useful.
Earlier paired tests count whole-task gains and losses of V=1 against V=0.
'changed' counts starts with a differing command when both programs acted.
'length_only' counts starts with a different end after identical commands."""


def offers(slot, rows):
    cards = prompts.donor_cards(slot, rows)
    return [card["source_experiment"] for card in cards.get("reports", {}).values()]


def request(slot, rows, *, helper_note="", include=""):
    """Use only the current peer menu and the same branch's earlier training comparisons."""
    menu = offers(slot, rows) if slot.test_reuse else []
    suffix = "\n\n" + donors.EXPLANATION if slot.past and slot.peers() else ""
    if menu:
        history = []
        for name in slot.history():
            row = rows[name].get("reuse")
            if row and row.get("training"):
                history.append({"id": name, "source": row["source"], **row["training"]})
        suffix += "\n\n" + TEST + "\nOffered IDs: " + ", ".join(menu)
        if history:
            suffix += "\nRecent paired tests\n" + prompts.compact(history[-3:])
    for small in (False, True):
        if slot.show_diagnostics:
            req = execution.request(slot, rows, compact_only=small)
        else:
            req = prompts.request(slot, rows, minimal=small)
        message = req["body"]["messages"][-1]
        message["content"] += suffix
        if helper_note and menu:
            message["content"] += "\n" + helper_note
        if include and not req["abridged"]:
            message["content"] += "\n" + include
        if prompts.bytes_used(req["body"]) <= d.MAX_BYTES:
            return req
    raise ValueError("Transfer test exceeds prompt limit")


def compare(reference, adapted, diff=None):
    """Distinguish a changed command from a shorter trace, even on a failed rollout."""
    if diff is not None:
        d.check(len(diff) == len(reference), "difference coverage")
    counts = Counter()
    for i, (a, b) in enumerate(zip(reference, adapted, strict=True)):
        before, after = a["result"], b["result"]
        d.check(before in sensors.OUTCOMES and after in sensors.OUTCOMES, "paired outcomes")
        x, y = before == "success", after == "success"
        if x == y:
            counts["both" if x else "neither"] += 1
        else:
            counts["gains" if y else "losses"] += 1
        counts["faults_0"] += before in sensors.FAULTS
        counts["faults_1"] += after in sensors.FAULTS
        if diff is not None:
            step = diff[i]
            n = min(a["steps"], b["steps"])
            if "interrupted" in (before, after):
                counts["unavailable"] += 1
            elif step is None:
                d.check(a["steps"] == b["steps"], "equal motion lengths")
                counts["same"] += 1
            else:
                d.check(0 <= step <= n and (step < n or a["steps"] != b["steps"]), "first change")
                counts["changed" if step < n else "length_only"] += 1
    fields = ["gains", "losses", "both", "neither", "faults_0", "faults_1"]
    if diff is not None:
        fields += ["changed", "length_only", "same", "unavailable"]
    return {"n": len(reference), **{field: counts[field] for field in fields}}


def inspect(slot, rows, row, *, abridged=False):
    """A peer citation and an effect on behavior are separate observations."""
    menu = offers(slot, rows)
    claim = row["claims"].get("transfer", "")
    cited = [n for n in menu if re.search(r"\b" + re.escape(n) + r"\b", claim)]
    header, _, reason = claim.partition("|")
    source = header.strip()
    result = {"offered": menu, "peer_ids_in_claim": cited, "asked": slot.test_reuse and bool(menu)}
    result["full_example"] = (
        prompts.donor_cards(slot, rows)["one_source"]["id"] if menu and not abridged else None
    )
    if not menu:
        status = "no_donor"
    elif not slot.test_reuse:
        status = "optional"
    elif not row["versions"]:
        status = "rejected"
    elif not reason.strip():
        status = "unformatted"
    elif source.lower() == "skip":
        status = "declined"
    elif source not in menu or cited != [source]:
        status = "invalid_source"
    elif len(row["versions"]) < 2:
        status = "no_alternative"
    else:
        status = "paired"
        a, b = row["versions"][:2]
        result.update(
            source=source,
            training=compare(a["train"], b["train"], row["first_move_diff"][0]),
        )
    return {**result, "status": status}


def evaluate(local, outcomes):
    """Validation is added to the final report only. Never modify a training history."""
    records = {}
    for name, row in local.items():
        if "reuse" not in row:
            continue
        records[name] = dict(row["reuse"])
        if records[name]["status"] == "paired":
            records[name]["validation"] = compare(outcomes[name + ".0"], outcomes[name + ".1"])
    return records
