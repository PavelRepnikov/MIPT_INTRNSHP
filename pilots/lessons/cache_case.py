"""Trace measurements for the model's training-time change to visual refresh frequency."""

from discovery.design import check
from discovery.sensors import FAULTS


def rows(files, trials, timing=None):
    """Descriptive case chosen after training. No validation or test outcome enters it."""
    path = "search/repeat-03/fork/assembly/seal.json"
    programs = files[path]["data"]["rows"]
    cpu = {item["record"]: item for item in (timing or {}).get("cases", [])}
    for turn in (4, 5, 6):
        name = f"assembly-report-{turn:02d}"
        item = programs[name]
        for version in item["versions"]:
            key = version["name"]
            panel = sorted(
                (
                    t
                    for t in trials
                    if int(t["repeat"]) == 3 and t["version"] == key and t["stage"] == "fork"
                ),
                key=lambda t: int(t["index"]),
            )
            check([int(t["index"]) for t in panel] == list(range(6)), "training order")
            index = item.get("execution", {}).get("layout")
            sampled = panel[index] if index is not None else None
            stats = item.get("fields", {}).get(str(version["v"]), {})
            status = item.get("diagnostics", {}).get(key, {}).get("fields_status")
            check(not stats or status == "matched", "confirmed visual measurements")
            if status == "matched":
                check(sampled and int(sampled["steps"]) > 0, "observed trial")
            recorded = cpu.get(sampled["record"]) if sampled else None
            yield {
                "program": name,
                "turn": turn,
                "version": version["v"],
                "index": index,
                "faults": sum(r["outcome"] in FAULTS for r in panel),
                "losses": sum(r["worker_error"] == "CandidateExited" for r in panel),
                "wins": sum(r["outcome"] == "success" for r in panel),
                "steps": int(sampled["steps"]) if sampled else None,
                "wall": float(sampled["policy_seconds"])
                if sampled and sampled["policy_seconds"]
                else None,
                "cpu": recorded["ticks"][-1] / recorded["ticks_per_s"] if recorded else None,
                "cpu_status": recorded["status"] if recorded else None,
                "cpu_matched": recorded["matched"] if recorded else None,
                **{
                    k: stats.get(k, {}).get("called_steps", 0) if status == "matched" else None
                    for k in ("insert", "cap")
                },
            }
