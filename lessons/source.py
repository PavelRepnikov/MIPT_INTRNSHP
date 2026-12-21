"""Reconstruct only the Kits common and local training experience."""

from discovery import design as d
from discovery import donors, prompts
from discovery.design import check
from search import logs


def eligible(journal, receipts):
    """Check sealed training ancestry, including the peer-free prompts that produced each row."""
    history = {}
    for stage, arm in (("prefix", "prefix"), ("fork", "local")):
        data = journal["decisions"][stage]["kits"]
        check(
            logs.digest(data) == receipts[stage]["tasks"]["kits"]["decision_digest"],
            "sealed Kits training decisions",
        )
        for slot in d.slots_for(stage, "kits"):
            if slot.arm != arm:
                continue
            row = data["rows"][slot.name]
            call = journal["calls"][slot.name]
            request = prompts.request(slot, history)
            check(
                row["task"] == "kits"
                and row["arm"] == arm
                and row["name"] == slot.name
                and not slot.peers()
                and call["request"] == request
                and call["response"]["request"] == logs.digest(request)
                and logs.digest(call["response"]) == row["response"],
                "source was generated without peer information",
            )
            history[slot.name] = row
    return history


def pair(row):
    """Use one V0 comparison per family with a clean native success/miss discordance."""
    versions = row["versions"]
    if len(versions) < 2:
        return None
    n = d.SIZES["train"]
    check(
        all(len(v["train"]) == n and v["v"] == i for i, v in enumerate(versions)),
        "original version order and scene count",
    )
    outcomes = prompts.outcomes(row)
    candidates = []
    for other, differences in enumerate(row["first_move_diff"], 1):
        changed = []
        wins = {0: [], other: []}
        missed = []
        for i, step in enumerate(differences):
            if step is None or step >= min(versions[v]["train"][i]["steps"] for v in wins):
                continue
            a, b = outcomes[0][i], outcomes[other][i]
            if {a, b} - {"S", "M"}:
                continue
            changed.append(i)
            if a != b:
                wins[0 if a == "S" else other].append(i)
            elif a == "M":
                missed.append(i)
        on, off = sorted(wins, key=lambda v: (-len(wins[v]), v))
        if not wins[on]:
            continue
        limits = wins[off] or missed
        if not limits:
            continue
        order = (
            bool(wins[off]),
            len(wins[on]) + len(wins[off]),
            len(changed),
            -other,
        )
        candidates.append((order, on, off, wins[on][0], limits[0], bool(wins[off])))
    if not candidates:
        return None
    _, on, off, witness, limit, reversal = max(candidates)
    return {
        "id": row["name"],
        "on": on,
        "off": off,
        "witness": witness,
        "limit": limit,
        "limit_kind": "reversal" if reversal else "both_missed",
        "outcomes": {str(v): outcomes[v] for v in (on, off)},
        "first_difference": row["first_move_diff"][max(on, off) - 1],
        "claims": {k: row["claims"].get(k, "") for k in ("variants", "signals")},
        "samples": {
            str(i): {
                str(v): {k: t[k] for k in donors.FIELDS if k in t}
                for v in (on, off)
                for t in (versions[v]["train"][i],)
            }
            for i in (witness, limit)
        },
        "source": row["text"],
    }


def load():
    previous = logs.digest(logs.read(d.LOCK))
    receipts = {}
    for stage in ("prefix", "fork"):
        receipt = logs.read(d.RECEIPTS[stage])
        check(receipt["previous"] == previous and receipt["stage"] == stage, "source chain")
        previous = logs.digest(receipt)
        receipts[stage] = receipt
    rows = eligible(logs.read(d.HERE / "results" / "journal.json"), receipts)
    return [selected for row in rows.values() if (selected := pair(row))]


def facts(p):
    """These identical facts are visible in both arms. Never show donor code to a target."""
    return {k: v for k, v in p.items() if k != "source"}


def describe(pairs):
    return {
        "prior_study": d.ID,
        "pairs_sha256": logs.digest(pairs),
        "pairs": [
            {k: v for k, v in facts(p).items() if k not in ("claims", "samples")} for p in pairs
        ],
    }
