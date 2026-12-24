"""Audit the portable replication. With --full, restore or compare the raw journals too."""

import argparse
import hashlib
import json
import lzma
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

from report import release, standalone
from search import program
from wrist import audit_replays
from wrist.check import read

from . import (
    calibrate,
    check,
    diagnose,
    drafting,
    motion,
    movies,
    overlap,
    prompt_audit,
    protocol,
    recount,
    regroup,
    view,
)
from .recount import require


def documents(root):
    html = (root / "index.html").read_text()
    markup = release.Navigation()
    markup.feed(html)
    markup.close()
    for link in markup.links:
        url = urlsplit(link)
        if url.scheme or url.netloc:
            raise ValueError(f"Unexpected external asset {link}")
        if url.path:
            path = (root / unquote(url.path)).resolve()
            require(path.is_relative_to(root.resolve()) and path.is_file(), link)
        if url.fragment:
            require(url.fragment in markup.ids, link)
    raw = html.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    payload = json.loads(raw)
    require(
        not payload["demo"]
        and html == standalone.page((root / "viewer.html").read_text(), payload),
        "embedded evidence and script",
    )
    return payload


def viewer(root, flat, stats):
    data = documents(root)
    for k in (
        "methods",
        "contrasts",
        "tiebreak",
        "cost_per_quartet",
        "usage",
        "edited",
        "different_choices",
        "different_execution_summaries",
    ):
        require(data[k] == stats[k], "viewer " + k)
    require(
        data["panels"]
        == recount.locked(root / "registration.json")["plan"]["panels"][recount.TASK],
        "viewer panels",
    )
    require(len(data["groups"]) == len(flat["groups"]), "viewer group count")
    jobs = {}
    for g, r in zip(data["groups"], flat["groups"], strict=True):
        require(g["id"] == int(r["group"]) and g["rule"] == r["assignment"], "viewer assignment")
        for j in g["jobs"]:
            require(j["key"] not in jobs and len(j["slots"]) == 10, "viewer jobs")
            require(len(j["test"]) == stats["layouts"], "viewer trials")
            jobs[j["key"]] = j
    require(set(jobs) == {r["job"] for r in flat["runs"]}, "viewer job coverage")
    for policy, code in data["sources"].items():
        require(
            policy == "candidate:" + hashlib.sha256((code + program.DRIVER).encode()).hexdigest(),
            "assembled source",
        )
    for run in flat["runs"]:
        j = jobs[run["job"]]
        for k in ("rep", "seed", "slot", "checkpoint", "score", "wins", "first", "route", "arm"):
            require(run[k] == ("" if j[k] is None else str(j[k])), "viewer run")
    for slot in flat["slots"]:
        s = jobs[slot["job"]]["slots"][int(slot["slot"]) - 1]
        for k in ("slot", "origin", "operation", "policy", "status", "wins", "arrivals", "anchor"):
            require(slot[k] == ("" if s[k] is None else str(s[k])), "viewer proposal")
        require(bool(s["paragraph"]) == bool(int(slot["placement_note"])), "placement feedback")
    require(
        set(data["sources"]) == {r["policy"] for r in flat["slots"] if r["policy"]},
        "source coverage",
    )
    for r in flat["weights"]:
        weights = jobs[r["job"]]["weights"]
        require(weights[r["method"]] == int(r["deployed"]), "viewer deployment probabilities")
        if r["method"] == "rule":
            require(weights["tiebreak"] == int(r["tiebreak"]), "viewer secondary analysis")
    outcomes = {}
    for e in flat["episodes"]:
        if e["stage"] == "test":
            outcomes.setdefault(e["job"], []).append(
                [
                    e["outcome"],
                    *[
                        int(e[k]) if e[k] else None
                        for k in ("steps", "near", "grasped", "lifted", "entered")
                    ],
                ]
            )
    require(outcomes == {k: j["test"] for k, j in jobs.items()}, "viewer assessment rows")
    films = movies.portable(root / "videos")
    require(
        films == data["films"]
        and films["selection"] == stats["selection"]
        and films["rule"] == recount.digest((root / "PROTOCOL.md").read_text()),
        "movie selection",
    )
    recorded = {e["record"]: e for e in flat["episodes"] if e["stage"] == "test" and e["commands"]}
    for arm, pair in films["examples"].items():
        if pair:
            for kind in ("success", "failure"):
                clip = films["clips"][arm + "-" + kind]
                r = recorded[clip["record"]]
                require(
                    r["policy"] == pair["policy"]
                    and r["outcome"] == clip["outcome"]
                    and int(r["scene"]) == clip["scene"],
                    "film trial",
                )
    return {"programs": len(data["sources"]), "films": len(films["clips"])}


def position(e):
    stage = e["stage"]
    name = f"{stage}/{e['job']}/"
    if stage == "search":
        name += f"slots/{int(e['slot']):04d}/"
    if stage == "validation":
        name += e["checkpoint"] + "/"
    return name + e["scene"] + ".json"


def compare_replays(root, flat, stats):
    folder = root / "replay"
    source = recount.locked(folder / "source.json")
    require(
        source["selection"] == stats["selection"]
        and source["stages"] == {k: v["seal"] for k, v in stats["stages"].items()},
        "original stage seals",
    )
    for k, index in source["stages"].items():
        part = recount.locked(root / "evidence" / f"{k}.json")
        require(
            part["manifest"] == source["collection"] and part["seal"] == index, "archive manifest"
        )
    info = json.loads((folder / "results/summary.json").read_text())
    slots = {
        (s["job"], s["slot"]): {**s, "added": str(bool(int(s["placement_note"])))}
        for s in flat["slots"]
    }
    samples = []
    expected = {}
    records = {}
    for e in flat["episodes"]:
        if e["outcome"] in recount.NOT_EXECUTED:
            continue
        name = position(e)
        expected[name] = tuple(e[k] for k in ("stage", "policy", "scene", "outcome", "steps"))
        records[name] = e["record"]
        if e["stage"] == "search":
            samples.append(
                {
                    **e,
                    "tick": e["entry_tick"],
                    "reason": e["measurement"],
                    "y_mm": e["delta_y_mm"],
                    "z_mm": e["delta_z_mm"],
                }
            )
    readings = read(folder / "results/readings.csv")
    audit_replays.observations(slots, samples, readings, info)
    require(
        {r["search_record"] for r in readings} == {s["record"] for s in samples},
        "observation identity",
    )
    comparisons = read(folder / "results/comparisons.csv")
    audit_replays.comparisons(comparisons, expected, info)
    for stage in ("observer", *recount.STAGES):
        with lzma.open(folder / f"evidence/{stage}.json.xz", "rt") as stream:
            packets = json.load(stream)
        if stage == "observer":
            check_ids = {s["record"] for s in samples}
            require(
                set(packets) == check_ids and all(k == r["record"] for k, r in packets.items()),
                "observation packets",
            )
        else:
            distinct = {
                r["key"]: r for r in comparisons if r["first"] == "True" and r["stage"] == stage
            }
            require(set(packets) == set(distinct), "execution packets")
            for key, packet in packets.items():
                r = distinct[key]
                if r["classification"] == "missing":
                    require(packet == {"pending": key}, "missing replay")
                else:
                    require(packet["original"] == records[r["original"]], "replay binding")
    return {
        "observations": len(readings),
        "reruns": info["reruns"]["executions_completed"],
        "native_flips": info["reruns"]["native_changed"],
    }


def portable(root):
    counts = check.check(root)
    flat, stats, _ = recount.load(root / "results")
    counts.update(viewer(root, flat, stats))
    layouts = overlap.verify(root, flat)["layouts"]
    counts["distinct_layouts"] = layouts["distinct_layouts"]
    counts["prior_matches"] = len(layouts["layout_overlap"])
    counts.update(compare_replays(root, flat, stats))
    with tempfile.TemporaryDirectory() as work:
        new = Path(work) / "diagnostics"
        diagnose.write(new, flat, stats)
        release.same_directory(root / "diagnostics", new)
    counts["possible_quartets"] = regroup.verify(root)["replication"]["primary"]["possible_groups"]
    counts["placement_traces"] = motion.verify(flat, root / "motion")["replayed"]
    counts["full_program_requests"] = drafting.verify(flat)["paid"]
    counts["archived_drafts"] = prompt_audit.verify(root)["inventory"]["all_ten"]["requests"]
    historical = calibrate.calculate(root.parent / "wrist")
    require(
        historical == json.loads((root / "calibration/summary.json").read_text()), "calibration"
    )
    return counts


def full():
    from report import bundle
    from study import register

    from . import export, replay, runner

    root = protocol.ROOT
    here = protocol.HERE
    evidence = here / "evidence"
    stats = json.loads((here / "results/summary.json").read_text())
    release.compressed(evidence, protocol.ID, {k: v["seal"] for k, v in stats["stages"].items()})
    if root.exists():
        bundle.check(evidence, against=root)
    else:
        bundle.restore(evidence, root)
    data = runner.run("test", audit=True)
    require(
        data["manifest"]["revision"] == register.publication(protocol.LOCK),
        "collection began at registration",
    )
    with tempfile.TemporaryDirectory() as work:
        new = Path(work) / "results"
        new.mkdir()
        export.write(data, root, new, demo=False)
        release.same_directory(here / "results", new)
    movies.verify(data, root)
    replay.verify(data, root)
    flat, _, _ = recount.load(here / "results")
    motion.verify(flat, journals=True)
    drafting.verify(flat, journals=True)
    require(
        view.page(view.build(root)) == (here / "index.html").read_text(), "viewer reconstruction"
    )
    print("Verified raw evidence, tables, films, independent reruns and offline report.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    print(json.dumps(portable(protocol.HERE), indent=2), flush=True)
    if args.full:
        full()


if __name__ == "__main__":
    main()
