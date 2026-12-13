"""Cross-version comparisons keep incompatible experiments visible and unpaired."""

from . import analysis, records
from .report import interval


def compare(before, after):
    left, a = records.results(before)
    right, b = records.results(after)
    old, new = left["spec"], right["spec"]
    index = {(j["task"], j["method"], j["seed"]): j for j in a["jobs"]}
    rows = []
    for task in sorted(set(a["statistics"]) | set(b["statistics"])):
        x = a["statistics"].get(task, {})
        y = b["statistics"].get(task, {})
        for method in sorted(x.keys() | y.keys()):
            record = {
                "task": task,
                "method": method,
                "before": x.get(method, {}).get("research_rate"),
                "after": y.get(method, {}).get("research_rate"),
            }
            rows.append(record)
            issues = []
            if method not in x or method not in y:
                record["issues"] = ["missing method or task"]
                continue
            if set(old["seeds"]) != set(new["seeds"]):
                issues.append("different search seeds")
            if any(
                old.get(k, default) != new.get(k, default)
                for k, default in (
                    ("slots", None),
                    ("checkpoints", None),
                    ("founders", 2),
                    ("max_tokens", 4096),
                    ("max_prompt_bytes", None),
                    ("elite_size", 5),
                )
            ):
                issues.append("different search settings")
            if any(
                old["tasks"][task][field] != new["tasks"][task][field]
                for field in ("search", "validation", "research")
            ):
                issues.append("different scene panels")
            record["issues"] = issues
            if issues:
                continue
            pairs = [
                (index[task, method, j["seed"]], j)
                for j in b["jobs"]
                if (j["task"], j["method"]) == (task, method)
            ]
            if any(l["resets"] != r["resets"] for l, r in pairs):
                issues.append("different or missing reset evidence")
            if any(l["usage"]["interrupted"] or r["usage"]["interrupted"] for l, r in pairs):
                issues.append("interrupted run")
            if issues:
                continue
            record["same_founders"] = all(l["founders"] == r["founders"] for l, r in pairs)
            record["paired"] = {
                k: analysis.estimate([r[k] - l[k] for l, r in pairs]) for k in analysis.METRICS
            }
    return {
        "before": old["id"],
        "after": new["id"],
        "before_commit": left["git"]["commit"],
        "after_commit": right["git"]["commit"],
        "rows": rows,
    }


def markdown(data):
    lines = [
        f"# {data['after']} compared with {data['before']}",
        "",
        "Development success on the research panel. Differences are new minus old, paired by search seed.",
        "",
        "| Task | Method | Before | After | Difference | Pairing |",
        "|---|---|---:|---:|---:|---|",
    ]
    for row in data["rows"]:
        before, after = (interval(row[k]) if row[k] else "—" for k in ("before", "after"))
        delta = interval(row["paired"]["research_rate"], delta=True) if "paired" in row else "—"
        comment = ", ".join(row["issues"]) or (
            "same founder programs" if row["same_founders"] else "different founder programs"
        )
        lines.append(
            f"| {row['task']} | {row['method']} | {before} | {after} | {delta} | {comment} |"
        )
    lines += [
        "",
        (
            "Brackets show descriptive 95% bootstrap intervals over searches when available. "
            "Matching seeds alone cannot control for changes to model responses or code. "
            "Replays of the same search add no independent evidence."
        ),
    ]
    return "\n".join(lines)
