"""Audit cutoff waste, preview one instruction and size a possible future study offline."""

import argparse
import json
import re
from collections import Counter
from statistics import median

import numpy as np
from scipy.stats import binom

from search import model, population

from . import protocol, recount
from .recount import digest, locked, require

GUIDANCE = (
    "The reply limit is 4,096 tokens. Aim for at most 3,000 tokens for all four functions "
    "together. Keep comments brief and finish all four definitions."
)
PAIRS = 408
PATH = protocol.HERE / "drafting.json"


def request(idea, *, compact):
    """Return a serialized-body candidate. No message is sent."""
    body = model.request(
        recount.TASK,
        4096,
        instruction=idea,
        repair=True,
        camera_clearance=True,
        placement_entry=True,
        prompt_profile=population.JAW_PROFILE,
    )
    if compact:
        body["messages"][-1]["content"] += "\n\n" + GUIDANCE
    return body


def detection(n, p0, p1, joint):
    """Exact probability of a positive two-sided paired sign test under iid Bernoulli pairs."""
    require(
        n >= 1 and 0 <= p0 <= p1 <= 1 and max(0, p0 + p1 - 1) <= joint <= p0,
        "pair probabilities",
    )
    # Compute each probability first so the all-improvements boundary gives exactly 1.
    discordance = (p0 - joint) + (p1 - joint)
    if discordance == 0:
        return 0.0
    k = np.arange(n + 1)
    # Reject toward improvement strictly above the 97.5th percentile.
    cutoff = binom.ppf(0.975, k, 0.5)
    conditional = binom.sf(cutoff, k, (p1 - joint) / discordance)
    probability = float(binom.pmf(k, n, discordance) @ conditional)
    require(0 <= probability <= 1 + 1e-12, "detection probability")
    return min(probability, 1.0)


def power(p0, gain):
    p1 = p0 + gain
    scenarios = {"low": max(0, p0 + p1 - 1), "independent": p0 * p1, "high": p0}
    return {
        label: {"joint_usable": joint, "probability": round(detection(PAIRS, p0, p1, joint), 10)}
        for label, joint in scenarios.items()
    }


def phase(text):
    """Look for headers only. A matching line need not belong to a usable program."""
    headers = re.findall(r"^def\s+(perceive|grasp|transport|place)\(", text, re.MULTILINE)
    return headers[-1] if headers else "none"


def audit(flat, *, journals=False):
    lock = locked(protocol.LOCK)
    complete = [s for s in flat["slots"] if s["operation"] == "initialize"]
    paid = [s for s in complete if s["origin"] == "live"]
    cut = [s for s in paid if s["finish"] == "length"]
    require(all(int(r["output"]) == 4096 for r in cut), "token limit")
    profiles = []
    matched = set()
    for idea in population.PEG_IDEAS:
        body = request(idea, compact=False)
        preview = request(idea, compact=True)
        before, after = [len(json.dumps(b).encode()) for b in (body, preview)]
        require(after <= lock["max_body_bytes"], "preview size")
        codes = {
            digest({"slot": i, "operation": "initialize", "parent": None, "body": body})
            for i in range(1, 11)
        }
        group = [s for s in paid if s["request"] in codes]
        require(group and all(int(s["request_bytes"]) == before for s in group), "request size")
        require(not codes & matched, "distinct prompts")
        matched.update(codes)
        profiles.append(
            {
                "idea": idea,
                "original_hash": digest(body),
                "preview_hash": digest(preview),
                "old_bytes": before,
                "new_bytes": after,
                "count": len(group),
                "median_output": median(int(r["output"]) for r in group),
                "cutoffs": sum(s["finish"] == "length" for s in group),
                "eligible": sum(s["status"] == "evaluated" for s in group),
            }
        )
    require(all(s["request"] in matched for s in complete), "reconstructed initial requests")
    p0 = sum(s["status"] == "evaluated" for s in paid) / len(paid)
    results = {
        "preview": GUIDANCE,
        "profiles": profiles,
        "paid": len(paid),
        "charged": len(complete),
        "eligible_fraction": p0,
        "paid_cutoffs": len(cut),
        "charged_cutoffs": sum(s["finish"] == "length" for s in complete),
        "cutoff_status": dict(Counter(r["status"] for r in cut)),
        "paid_output_at_cutoff": sum(int(s["output"]) for s in cut),
        "planning_pairs": PAIRS,
        "detection": {str(gain): power(p0, gain) for gain in (0, 0.05, 0.08, 0.10)},
    }
    if journals:
        headings = Counter()
        for row in cut:
            folder = protocol.ROOT / "search" / row["job"] / "slots" / f"{int(row['slot']):04}"
            rec = locked(folder / "response.json")
            require(
                rec["request"] == row["request"] and digest(rec["generation"]) == row["generation"],
                "saved response",
            )
            headings[phase(rec["generation"]["source"])] += 1
        results["last_header"] = dict(headings)
    return results


def verify(flat, *, journals=False):
    saved = json.loads(PATH.read_text())
    if not journals:
        require(sum(saved.pop("last_header").values()) == saved["paid_cutoffs"], "cutoff headers")
    require(saved == audit(flat, journals=journals), "drafting study calculations")
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--journals", action="store_true")
    args = parser.parse_args()
    flat, _, _ = recount.load(protocol.HERE / "results")
    if args.write:
        data = audit(flat, journals=True)
        with PATH.open("x") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.write("\n")
    else:
        data = verify(flat, journals=args.journals)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
