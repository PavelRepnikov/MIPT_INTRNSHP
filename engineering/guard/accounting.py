"""Reconstruct challenge eligibility, priority, proposal selection and test policy sharing."""

from collections import Counter

from . import planning, sourcecheck
from .analysis import MISSING, diagnoses
from .scoring import GAP, PRESENT, WIN, require
from .sourcecheck import DRIVER, EXCEPTIONS, HERE, compressed, policy, read


def assessed(series):
    return [t["outcome"] for t in series if t["outcome"] not in MISSING]


def eligibility(series, raw, flags, nominated):
    if len(assessed(series)) != 8:
        return "incomplete"
    require(nominated in {r["scene"] for r in series}, "historical nomination")
    if not any(r["scene"] == nominated and r["outcome"] == WIN for r in series):
        return "win_not_reproduced"
    length = len(raw.removesuffix(DRIVER).splitlines())
    failed = any(
        r["outcome"] == "policy_error"
        and r["exception"] in EXCEPTIONS
        and r["line"] is not None
        and 1 <= r["line"] <= length
        and flags[r["scene"]] not in PRESENT
        for r in series
    )
    return "eligible" if failed else "no_qualifying_error"


def admission(source, plan, frames, flags, series, demo):
    survey, parents = source["survey"], source["parents"]
    if demo:
        programs = {1: (HERE.parent / "recovery/confirmation/programs/parent.py.txt").read_text()}
        families = {1: "demo"}
    else:
        census = read(HERE / "catalogue.json")["parents"]
        bytes_by_digest = compressed(HERE / "parents.json.xz")
        programs = {r["slot"]: bytes_by_digest[r["policy"]] for r in census}
        families = {r["slot"]: r["family"] for r in census}
        require(
            plan["nominees"] == [r["win"]["scene"] for r in census]
            and all(policy(programs[r["slot"]]) == r["policy"] for r in census),
            "historical sources",
        )
    fresh = set(plan["survey"])
    measurements = survey["measurements"]
    require(
        len(measurements) + survey["lost"]
        == survey["reset_attempts"]
        == len(plan["controls"]) + len(fresh),
        "survey size",
    )
    for row in measurements:
        s = row["seed"]
        require(
            frames[s]["panel"] == "survey"
            and frames[s]["sensor"] == row["sensor"]
            and frames[s]["reset"] == row["reset"]
            and frames[s]["available"] == row["available"]
            and (s in fresh or plan["controls"][str(s)] == row["layout"]),
            "survey match",
        )
    allocation = planning.assign(measurements, plan["nominees"], fresh)
    require(all(v == survey[k] for k, v in allocation.items()), "challenge allocation")
    statuses = Counter()
    eligible = []
    actual = []
    for slot in allocation["order"]:
        rows = series[slot, "parent"]
        raw = programs[slot]
        nom = plan["nominees"][slot - 1]
        status = eligibility(rows, raw, flags, nom)
        statuses[status] += 1
        if status == "eligible":
            eligible.append(slot)
        actual.append(
            {
                "slot": slot,
                "name": "parent",
                "policy": policy(raw) if nom in frames else None,
                "nominated": nom,
                "status": status,
                "outcomes": assessed(rows),
            }
        )
    selected = planning.admission(programs, eligible)
    require(
        actual == parents["screen"]
        and dict(statuses) == parents["status"]
        and eligible == parents["eligible"]
        and selected == parents["selected"]
        and planning.pairs(selected) == parents["schedule"]
        and planning.budget(len(selected), demo=demo) == parents["budget"]
        and parents["positions"] == 8 * len(programs),
        "selection and request order",
    )
    summary = {
        "survey": dict(Counter(flags[s] for s in fresh if s in flags)),
        "historical": dict(Counter(flags[int(s)] for s in plan["controls"] if int(s) in flags)),
        "panels": len(survey["chunks"]),
        "status": dict(statuses),
        "selected": selected,
        "eligible": eligible,
        "families": dict(Counter(families[s] for s in selected)),
        "budget": parents["budget"],
    }
    return programs, families, summary


def deployment(data, parents, proposals):
    decisions = data["repairs"]["decisions"]
    selected = data["parents"]["selected"]
    deployments = {}
    seen = set()
    for slot, result in zip(selected, decisions, strict=True):
        require(slot == result["slot"], "decision address")
        candidates = result["proposals"]
        before = parents[slot, "parent"]
        for rule in planning.RULES:
            for i in range(1, planning.ROUNDS + 1):
                name = f"{rule}{i}"
                seq = proposals[slot, name]
                key = (slot, name)
                seen.add(key)
                require(
                    candidates[name]
                    == {
                        "slot": slot,
                        "name": name,
                        "policy": seq[0]["policy"],
                        "outcomes": assessed(seq),
                        "gate": planning.gate(assessed(before), assessed(seq)),
                    },
                    "proposal and gate",
                )
        choice = planning.choose(assessed(before), candidates)
        require(choice == result["choices"], "candidate tiebreak")
        deployments[slot] = planning.deploy(before[0]["policy"], choice, candidates)
    groups = planning.test_order(selected, deployments)
    require(
        seen == proposals.keys()
        and groups == data["repairs"]["assignments"]
        and data["repairs"]["positions"] == data["parents"]["budget"]["diagnostics"],
        "physical deployment",
    )
    return groups


def reconstruct(lock, plan, data, frames, flags, rows, archive, demo):
    parents, proposals = rows["parents"], rows["repairs"]
    raw, families, screen = admission(data, plan, frames, flags, parents, demo)
    groups = deployment(data, parents, proposals)
    diagnostics = diagnoses(
        screen["selected"], data["repairs"]["decisions"], parents, proposals, flags
    )
    calls = sourcecheck.calls(lock, data["parents"], data["repairs"], raw, archive)
    return groups, families, {"screen": screen, "diagnostics": diagnostics, "calls": calls}


def outcomes(series, policy_digest):
    """Distinguish a lost attempt from the rest of an unsubmitted diagnostic."""
    obs = assessed(series)
    expected = obs.copy()
    if not policy_digest:
        require(not obs, "unavailable source")
    elif len(obs) < 8:
        expected.append(GAP)
    return expected + ["unavailable"] * (8 - len(expected))
