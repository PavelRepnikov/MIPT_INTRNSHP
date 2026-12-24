"""Small linked view of each phase intervention, with new starts kept separate."""

from ..protocol import require
from . import check
from . import design as d


def measures(row):
    return [int(row[k]) for k in check.METRICS] + [int(row["incomplete"])]


def payload(directory=d.HERE / "results"):
    summary = check.verify(directory)
    pairs = {}
    meta = check.read(d.RECEIPTS[0])["data"]["decisions"]
    for row in meta:
        entry = {"site": row["site"], "arms": {}, "fresh": {}}
        pairs[str(row["slot"])] = entry
        for arm in check.ARMS:
            proposal = row["arms"][arm]
            entry["arms"][arm] = {
                "changed": proposal["full"],
                "used": proposal["selected"],
                "passing": proposal["passing"],
                "challenges": {},
            }
    for row in check.records(directory / "screen.csv"):
        plan = pairs[row["slot"]]["arms"][row["arm"]]
        plan["challenges"][row["mask"]] = row["outcomes"].split()
    for row in check.records(directory / "pairs.csv"):
        if row["reference"] == "parent":
            pairs[row["slot"]]["fresh"][row["deployment"]] = measures(row)
    for pair in pairs.values():
        require(set(pair["fresh"]) == set(check.LABELS), "displayed rules")
        for arm in pair["arms"].values():
            require(
                list(map(int, arm["challenges"])) == d.masks(arm["changed"]),
                "displayed interventions",
            )
    totals = {"parent": [None, *measures(summary["fresh"]["parent"]["parent"]["all"])]}
    for arm in check.ARMS:
        for rule in check.RULES:
            name = f"{arm}_{rule}"
            tally = summary["fresh"][name]["parent"]["all"]
            totals[name] = [summary["screen"][arm]["adoptions"][rule], *measures(tally)]
    return {"pairs": pairs, "total": totals}
