"""Offline cost and coverage of feedback on the preceding local proposal. No model I/O."""

import argparse
from statistics import median

from discovery import design, lab, prompts
from discovery.design import check
from search import logs

from . import check as independent
from . import feedback, generate, journal, plan, publish, tokens

OUT = plan.HERE / "preview.csv"


def supplement(slot, request, lookup):
    """Only provide measurements for a previous proposal already shown in this branch."""
    if slot.turn <= 2:
        check(not request["shown"], "independent initial proposal")
        return None
    previous = slot.history()[-1]
    check(request["shown"] and request["shown"][0] == previous, "visible preceding local proposal")
    audit = lookup(previous)
    extra = f"Previous local proposal, turn {slot.turn - 1}. " + feedback.render(audit)
    body = request["body"]
    system, user = body["messages"]
    text = user["content"]
    check(text.endswith("\n\n" + generate.FORMAT), "unchanged format reminder")
    content = text.removesuffix(generate.FORMAT) + extra + "\n\n" + generate.FORMAT
    return previous, audit, {**body, "messages": [system, {**user, "content": content}]}


def collect():
    independent.verify()
    files = logs.read(publish.OUT / "journal.json")["files"]
    audit = logs.read(feedback.OUT)
    check(audit["fork"] == logs.digest(logs.read(journal.RECEIPTS / "fork.json")), "same search")
    packets = {(p["repeat"], p["id"]): p["packet"] for p in audit["programs"]}
    rows = []
    for repeat in journal.REPEATS:
        for _, slot in lab.schedule(plan.SPEC):
            request = files[f"search/repeat-{repeat:02}/requests/{slot.name}/request.json"]
            revision = supplement(slot, request, lambda name, i=repeat: packets[i, name])
            if revision is None:
                continue
            previous, packet, body = revision
            before = tokens.count(request["body"])
            check(before == request["input_estimate"], "original input")
            after, size = tokens.count(body), prompts.bytes_used(body)
            commands = packet.get("commands")
            rows.append(
                {
                    "repeat": repeat,
                    "task": slot.key,
                    "request": slot.name,
                    "previous": previous,
                    "reserved": " ".join(
                        sorted({site["symbol"] for site in packet.get("reserved_names", [])})
                    ),
                    "zero_arm_trials": sum(x["zero_arm"] for x in commands) if commands else None,
                    "original_tokens": before,
                    "extra_tokens": after - before,
                    "preview_tokens": after,
                    "preview_bytes": size,
                    "fits": after <= tokens.LIMIT and size <= design.MAX_BYTES,
                    "preview_sha256": logs.digest(body),
                }
            )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows = collect()
    raw = publish.csv_bytes(rows)
    if args.write:
        with OUT.open("xb") as file:
            file.write(raw)
    check(OUT.read_bytes() == raw, "same hypothetical inputs")
    delta = [x["extra_tokens"] for x in rows]
    print("Fits", sum(r["fits"] for r in rows), "of", len(rows), "historical decisions")
    print("Extra tokens min, median, max, sum", min(delta), median(delta), max(delta), sum(delta))
    print(
        "Largest input and request",
        max(x["preview_tokens"] for x in rows),
        max(x["preview_bytes"] for x in rows),
    )
    for task in plan.SPEC.tasks:
        panel = [r for r in rows if r["task"] == task]
        print(
            task,
            len(panel),
            "preceded by reserved name",
            sum(bool(x["reserved"]) for x in panel),
            "or finger-only episode",
            sum(bool(x["zero_arm_trials"]) for x in panel),
        )


if __name__ == "__main__":
    main()
