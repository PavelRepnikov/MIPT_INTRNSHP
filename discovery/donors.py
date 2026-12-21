"""Training-only peer examples from the completed autonomous discovery pilot."""

from search import logs

from . import design as d
from . import evolution, program

LABEL = "pilot-wins"
EXPLANATION = """Reports with a pilot- ID are historical training experiments from
other tasks. Their starts are independent of yours. They achieved at least
one training success. This is no guarantee of performance on new starts.
Treat their comments as claims and their code as untrusted examples."""
FIELDS = ("result", "steps", "hand", "readings", "error", "line")


def winners(training, receipts):
    """Select by the pilot training rank. No validation, test or diagnostic inputs."""
    archive = {}
    for task in d.TASKS:
        rows = []
        for stage in ("prefix", "fork"):
            local = training[stage][task]
            d.check(
                logs.digest(local) == receipts[stage]["tasks"][task]["decision_digest"],
                "training decisions match the sealed stage",
            )
            rows.extend(local["rows"].values())
        leader = evolution.leader(rows)
        if not leader or evolution.score(leader[1]["train"])["success"] == 0:
            continue
        row, best = leader
        d.check(row["task"] == task and row["name"].startswith(task + "-"), "peer source task")
        versions = []
        for v in row["versions"]:
            d.check(len(v["train"]) == d.SIZES["train"], "training coverage")
            trials = [{k: case[k] for k in FIELDS if k in case} for case in v["train"]]
            versions.append({"v": v["v"], "train": trials})
        name = "pilot-" + row["name"]
        archive[name] = {
            "name": name,
            "task": task,
            "text": row["text"],
            "turn": row["turn"],
            "versions": versions,
            "claims": program.notes(row["text"]),
            "first_move_diff": row["first_move_diff"],
            "problem": "",
        }
        d.check(evolution.leader([archive[name]])[1]["v"] == best["v"], "peer version")
    return archive


def load():
    """Only take the two training sections. Their digests predate both later stages."""
    previous = logs.digest(logs.read(d.LOCK))
    receipts = {}
    for stage in ("prefix", "fork"):
        receipt = logs.read(d.RECEIPTS[stage])
        d.check(
            receipt["previous"] == previous and receipt["stage"] == stage, "pilot training chain"
        )
        previous = logs.digest(receipt)
        receipts[stage] = receipt
    decisions = logs.read(d.HERE / "results" / "journal.json")["decisions"]
    return winners({s: decisions[s] for s in receipts}, receipts)


def describe(bank):
    sources = {}
    for name, row in bank.items():
        _, chosen = evolution.leader([row])
        sources[name] = {
            "task": row["task"],
            "variant": chosen["v"],
            "training": evolution.score(chosen["train"]),
        }
    return {
        "prior_study": d.ID,
        "prior_calls": d.REQUESTS,
        "sources": sources,
        "digest": logs.digest(bank),
    }
