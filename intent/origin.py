"""Exploratory counts of literal source mentions. Naming an experiment does not prove reuse."""

import json
import re
from collections import defaultdict

from discovery import sensors
from discovery.design import check
from search import logs

from . import check as independent
from . import messages, plan

IDENTIFIER = re.compile(r"(?<![\w-])kits-(?:prefix|local)-\d{2}(?![\w-])", re.IGNORECASE)


def cards(report):
    result = {}
    for line in report.splitlines():
        if line.startswith("{"):
            row = json.loads(line)
            name = row["id"]
            check(IDENTIFIER.fullmatch(name) and name not in result, "source identifier")
            result[name] = {
                "on": row["on"],
                "off": row["off"],
                "witness": row["witness"],
                "limit": row["limit"],
                "variants": row["claims"]["variants"],
            }
    check(len(result) == 3, "three fixed source entries")
    return result


def mentions(text, available):
    return sorted({s.lower() for s in IDENTIFIER.findall(text)} & set(available))


def citations(out, trials):
    files = logs.read(out / "journal.json")["files"]
    reports = [item["views"]["text"]["report"] for item in logs.read(plan.SOURCE)["repeats"]]
    source = cards(reports[0])
    check(all(cards(s) == source for s in reports), "same named contrasts in all views")
    samples = defaultdict(list)
    for t in trials:
        if t["stage"] == "fork":
            samples[t["repeat"], t["version"].split(".")[0]].append(t)
    programs = independent.table(out / "programs.csv")
    rows = []
    for p in programs:
        if p["arm"] == "prefix":
            continue
        i = int(p["repeat"])
        name = p["id"]
        root = f"search/repeat-{i:02d}"
        item = files[f"{root}/fork/{p['task']}/seal.json"]["data"]["rows"][name]
        request = files[f"{root}/requests/{name}/request.json"]
        sent = request["body"]["messages"][-1]["content"]
        check(
            messages.KITS + reports[i - 1] + "End of Kits records." in sent, "visible Kits report"
        )
        cited = mentions(item["claims"].get("transfer", ""), source)
        selected = samples[p["repeat"], name]
        check(len(selected) == int(p["versions"]) * plan.SPEC.train, "all matching starts")
        usable = [x for x in selected if x["outcome"] not in sensors.FAULTS and int(x["steps"])]
        rows.append(
            {
                **{k: p[k] for k in ("repeat", "task", "arm", "turn", "id", "outcome")},
                "source_ids": " ".join(cited),
                "versions": int(p["versions"]),
                "assigned": len(selected),
                "measurable": len(usable),
                "closed": sum(x["close_step"] != "" for x in usable),
                "multiple_close_runs": sum(int(x["close_runs"]) > 1 for x in usable),
                "wins": sum(x["outcome"] == "success" for x in selected),
            }
        )
    check(len(rows) == 48, "all continuations")
    return rows
