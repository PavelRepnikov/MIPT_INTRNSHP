"""Trace each training start to actual model requests containing its outcome or public record."""

import argparse
import json
from collections import Counter

from search import logs

from . import check, prompts, results
from . import design as d

OUTPUT = results.DATA / "feedback.csv"


def blocks(content):
    """The three kinds of record are compact, one-line JSON in the original prompt."""
    for part in content.split("\n\n"):
        heading, _, payload = part.partition("\n")
        if heading == "Your task history":
            for entry in json.loads(payload):
                yield entry["id"], entry["V"], None
        elif heading.startswith("Independent reports from other tasks."):
            archive = json.loads(payload)
            for report in archive["reports"].values():
                yield report["source_experiment"], report["training"], None
            if "one_source" in archive:
                entry = archive["one_source"]
                yield entry["id"], entry["outcomes_V"], entry["layout_to_trials_V"]
        elif heading in ("Most recent attempt", "Training leader"):
            entry = json.loads(payload)
            yield entry["id"], entry["outcomes_V"], entry["layout_to_trials_V"]


def deliveries(journal):
    """An outcome matrix shows all starts. Only listed examples carry hand and trace samples."""
    rows = {k: v for task in d.TASKS for k, v in results.all_rows(journal, task).items()}
    targets = {}
    for slot in d.schedule():
        record = journal["calls"][slot.name]
        request = record["request"]
        d.check(request == prompts.request(slot, rows), "original request and training history")
        d.check(
            record["response"]["request"] == logs.digest(request)
            and record["response"]["generation"],
            "received a generation for this request",
        )
        matrices = set()
        samples = {}
        for name, outcomes, details in blocks(request["body"]["messages"][-1]["content"]):
            row = rows[name]
            d.check(outcomes == prompts.outcomes(row), "same version and layout order")
            if details is None:
                d.check(name not in matrices, "single outcome table")
                matrices.add(name)
                continue
            d.check(name in matrices and name not in samples, "examples accompany a table")
            for i, trials in details.items():
                expected = [v["train"][int(i)] for v in row["versions"]]
                d.check(expected == trials, "exact public record")
            samples[name] = {int(i) for i in details}
        own = {name for name in matrices if rows[name]["task"] == slot.key}
        peers = matrices - own
        expected = set(slot.history()) if slot.turn > d.FOUNDERS else set()
        d.check(own == expected, "complete own history after the founders")
        d.check(
            all(name in slot.peers().get(rows[name]["task"], []) for name in peers), "peer archive"
        )
        d.check(set(samples) & own == set(request["shown"]), "own examples")
        for source in matrices:
            recipients = targets.setdefault(source, {})
            recipients[slot.name] = (source in peers, samples.get(source, set()))
    output = []
    for slot in d.schedule():
        row = rows[slot.name]
        for version in row["versions"]:
            for index, trial in enumerate(version["train"]):
                exposed = {"own": [], "own_details": [], "peer": [], "peer_details": []}
                for receiver, (peer, selected) in targets.get(slot.name, {}).items():
                    group = "peer" if peer else "own"
                    exposed[group].append(receiver)
                    if index in selected:
                        exposed[group + "_details"].append(receiver)
                output.append(
                    {
                        "task": slot.key,
                        "arm": slot.arm,
                        "turn": slot.turn,
                        "version": version["name"],
                        "index": index,
                        "outcome": trial["result"],
                        "hand_samples": len(trial.get("hand", [])),
                        "log_samples": len(trial.get("readings", [])),
                        **{k: " ".join(v) for k, v in exposed.items()},
                    }
                )
    return output


def summary(rows):
    counts = Counter()
    for r in rows:
        counts["trials"] += 1
        counts["outcome"] += bool(r["own"] or r["peer"])
        counts["details"] += bool(r["own_details"] or r["peer_details"])
        for k in ("own", "peer", "own_details", "peer_details"):
            counts[k] += bool(r[k])
            counts[k + "_appearances"] += len(r[k].split())
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    check.verify()
    rows = deliveries(logs.read(results.DATA / "journal.json"))
    content = results.tabular(rows)
    if not args.verify:
        with OUTPUT.open("xb") as file:
            file.write(content)
    d.check(OUTPUT.read_bytes() == content, "delivery table")
    print("All", summary(rows))
    print("Successful", summary([r for r in rows if r["outcome"] == "success"]))


if __name__ == "__main__":
    main()
