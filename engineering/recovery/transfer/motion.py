"""Count identical motions among qualified validation changes and frozen deployments."""

import json

from search import logs
from study import register

from ..protocol import require
from . import check
from . import design as d
from .observations import Study


def traces(series):
    values = []
    for _, scene, outcome, packet in series.trials():
        if outcome in check.GAPS:
            values.append(None)
            continue
        episode = packet["episode"]
        require(
            packet["policy"] == series.policy
            and episode["seed"] == scene
            and episode["outcome"] == outcome
            and len(episode["state_hashes"]) == len(episode["actions"]) + 1,
            "motion record",
        )
        values.append(logs.digest([episode["actions"], episode["state_hashes"]]))
    return values


def compare(parent, programs):
    before = traces(parent)
    signatures = {}
    for s in [parent, *programs]:
        if s.policy in signatures:
            continue
        require(s.scenes == parent.scenes, "same motion panel")
        after = before if s is parent else traces(s)
        paired = [
            (a, b, x, y)
            for a, b, x, y in zip(before, after, parent.outcomes, s.outcomes, strict=True)
            if a and b
        ]
        signatures[s.policy] = {
            "name": s.arm,
            "panel_digest": None if None in after else logs.digest(after),
            "pairs": len(paired),
            "identical": sum(a == b for a, b, x, y in paired),
            "retained": sum(x == y == check.WIN for a, b, x, y in paired),
            "same_win_motion": sum(x == y == check.WIN and a == b for a, b, x, y in paired),
        }
    digests = [v["panel_digest"] for k, v in signatures.items() if k != parent.policy]
    return {
        "original": parent.policy,
        "distinct_changes": len(digests),
        "complete_changes": sum(v is not None for v in digests),
        "distinct_complete_motions": len(set(digests) - {None}),
        "policies": signatures,
    }


def audit(study):
    result = {stage: {} for stage in d.STAGES}
    for slot, info in study.pairs.items():
        parent = study.series("screen", slot, "policy000")
        changes = []
        for row in info["rows"]:
            if row["name"]:
                s = study.series("screen", slot, row["name"])
                if check.accept(parent.outcomes, s.outcomes) == "adopt":
                    changes.append(s)
        result["screen"][info["study"]] = compare(parent, changes)
        baseline = study.series("test", slot, study.deployment(slot, "recipient"))
        changes = [study.series("test", slot, study.deployment(slot, k)) for k in d.ARMS]
        result["test"][info["study"]] = compare(baseline, changes)
    return result


if __name__ == "__main__":
    register.publication(d.RECEIPTS[-1])
    print(json.dumps(audit(Study()), indent=2))
