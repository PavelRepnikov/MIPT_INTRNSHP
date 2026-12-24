"""Distinguish trace sites in source, tags kept by the logger and sampled measurements."""

import json
import subprocess
import sys
from collections import Counter, defaultdict
from functools import lru_cache

from . import _mark
from .design import check


@lru_cache(maxsize=64)
def sites(text):
    """Literal tags only. No attribution of dynamic calls or calls through aliases."""
    try:
        job = subprocess.run(
            [sys.executable, "-IBS", _mark.__file__, "--sites"],
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=4,
            env={},
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None
    if job.returncode:
        return None
    return tuple((line, tag) for line, tag in json.loads(job.stdout))


def snippets(text):
    """A bounded map to the agent's own code. A site may never have executed."""
    index = sites(text)
    if index is None:
        return "unavailable"
    lines = text.splitlines()
    return [[n, tag, lines[n - 1].strip()[:100]] for n, tag in index[:16]]


def kept(notes):
    """Return one count per tag for accepted readings, including an observed empty set."""
    if not notes or notes["status"] != "matched":
        return None
    return dict(sorted(Counter(row[1] for row in notes["events"]).items()))


def coverage(record, trials):
    """Count each tag once per family, even when it occurs at several source locations."""
    by_family = defaultdict(list)
    for t in trials:
        if t["stage"] in ("prefix", "fork"):
            by_family[t["version"].split(".")[0]].append(t)
    for stage in ("prefix", "fork"):
        for key, data in record["decisions"][stage].items():
            for name, row in data["rows"].items():
                if not row["versions"] or not row["code"].get("probe"):
                    continue
                direct = sites(row["text"])
                check(direct is not None, "trace site analysis")
                lines = defaultdict(list)
                for n, tag in direct:
                    lines[tag].append(n)
                observed, sampled, appearances = Counter(), Counter(), Counter()
                matched = 0
                assigned = by_family[name]
                check(
                    len(assigned) == sum(len(v["train"]) for v in row["versions"]),
                    "all training assignments for tag counts",
                )
                for item in assigned:
                    index = int(item["index"])
                    v = int(item["version"].split(".")[-1])
                    sample = row["versions"][v]["train"][index].get("readings")
                    if item["probe"] != "matched":
                        check(
                            not item["trace_counts"] and not isinstance(sample, list), "no readings"
                        )
                        continue
                    counts = {int(k): x for k, x in json.loads(item["trace_counts"]).items()}
                    check(
                        sum(counts.values()) == int(item["readings"]),
                        "one retained count per reading",
                    )
                    displayed = Counter(e[1] for e in sample)
                    check(displayed <= Counter(counts), "samples come from the retained readings")
                    observed.update(counts)
                    sampled.update(displayed)
                    appearances.update(counts.keys())
                    matched += 1
                for tag in sorted((set(lines) - {None}) | observed.keys()):
                    yield {
                        "task": key,
                        "id": name,
                        "tag": tag,
                        "literal_lines": " ".join(map(str, lines[tag])),
                        "other_direct_lines": " ".join(map(str, lines[None])),
                        "trials": len(assigned),
                        "matched": matched,
                        "trials_with_tag": appearances[tag] if matched else None,
                        "kept_steps": observed[tag] if matched else None,
                        "sampled_steps": sampled[tag] if matched else None,
                    }
