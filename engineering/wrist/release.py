"""Audit the portable release. Add --full for Git history and all four sealed journals."""

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from . import audit_replays, audit_tables, check

HERE = Path(__file__).resolve().parent


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular file {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def founders(root, groups):
    """Distinguish starting the place callback from sensor-diagnosed arrival."""
    from collections import Counter

    counts = Counter(
        (r["job"], int(r["slot"])) for r in check.read(root / "results/samples.csv") if r["tick"]
    )
    choices = check.load(root / "allocation/choices.json")[0]["choices"]
    commands, arrived = set(), set()
    for row in choices:
        rep, arm = row["rep"], row["arm"]
        job = groups[rep - 1][arm]
        gate = job["gate"]
        check.require(
            gate["arrivals"] == row["edit_arrivals"]
            and gate["choice"] == row["choice"]
            and gate["mismatch"] == row["mismatch"],
            "viewer founder allocation",
        )
        for i, slot in enumerate(job["slots"][:3], 1):
            trials = counts[job["key"], i]
            check.require(
                sum(sample[0] is not None for sample in slot["samples"].values()) == trials,
                "viewer founder commands",
            )
            if arm == "wrist" and slot["status"] == "evaluated" and trials >= 2:
                commands.add(rep)
        if arm == "wrist" and gate["choice"] == arm:
            arrived.add(rep)
    return {
        "founder_place_commands": len(commands),
        "founder_arrivals": len(arrived),
        "founder_commands_only": len(commands - arrived),
    }


def portable(root):
    from report import standalone
    from search.program import DRIVER

    from . import (
        advance_tables,
        check_transfer,
        deployment_results,
        geometry,
        opportunity,
        plan_search,
        retries,
        tip_note,
        trajectory_tables,
        view,
    )

    totals = {
        **check.check(root),
        **audit_tables.verify(root),
        **audit_replays.verify(root),
        **deployment_results.verify(root),
        **advance_tables.verify(root),
        **opportunity.portable(root),
        **trajectory_tables.verify(root),
    }
    totals["enumerated_rates"] = len(check_transfer.verify(root))
    totals["proposed_budgets"] = plan_search.verify(root)
    html = (root / "index.html").read_text()
    raw = html.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    data = json.loads(raw)
    check.require(
        html == standalone.page((root / "explorer.html").read_text(), data), "viewer script"
    )
    check.require(data["primary"] == audit_tables.summary(root)["contrasts"], "viewer contrasts")
    check.require(data["pooling"] == audit_tables.summary(root / "pooling"), "viewer budgets")
    check.require(data["screening"] == audit_tables.summary(root / "screening"), "viewer screening")
    check.require(
        data["deployment"] == audit_tables.summary(root / "deployment")["budgets"],
        "viewer deployment",
    )
    check.require(
        data["risk"] == json.loads((root / "planning/summary.json").read_text())["choices"],
        "viewer deployment risk",
    )
    check.require(data["motionNotes"] == view.motion_notes(root), "viewer proposed messages")
    suggestions = tip_note.proposals(root)
    check.require(
        data["tipNotes"] == suggestions and suggestions.keys() == data["motionNotes"].keys(),
        "viewer proposed tip messages",
    )
    totals["tip_notes"] = sum(bool(note["note"]) for note in suggestions.values())
    omissions = check.read(root / "deployment" / "results" / "omissions.csv")
    for item, row in zip(data["omissions"], omissions, strict=True):
        check.require(
            item["arm"] == row["arm"]
            and item["omitted"] == row["omitted"]
            and all(
                item[k] == float(row[k]) for k in ("rate", "reference", "effect_pp", "searches")
            ),
            "viewer omissions",
        )
    check.require(len(data["groups"]) == 40, "viewer coverage")
    for policy, source in data["sources"].items():
        check.require(
            policy == "candidate:" + hashlib.sha256((source + DRIVER).encode()).hexdigest(),
            "viewer source",
        )
    totals.update(retries.portable(root, data["sources"]))
    for s in check.read(root / "results" / "slots.csv"):
        job = data["groups"][int(s["rep"]) - 1][s["arm"]]
        slot = job["slots"][int(s["slot"]) - 1]
        check.require(
            job["key"] == s["job"]
            and slot["policy"] == s["policy"]
            and slot["status"] == s["status"]
            and slot["wins"] == int(s["wins"])
            and bool(slot["paragraph"]) == (s["added"] == "True")
            and (s["status"] not in ("failed", "evaluated") or s["policy"] in data["sources"]),
            "viewer proposal",
        )
    totals.update(founders(root, data["groups"]))
    films, _ = check.load(root / "videos" / "index.json")
    check.require(data["films"] == films, "film list")
    check.require(
        data["gaps"] == geometry.video_series(films["clips"], root / "geometry"),
        "video tip positions",
    )
    for name, item in films["clips"].items():
        check.require(
            name == Path(name).name
            and name == item["file"]
            and item["source"] == name.removesuffix(".mp4") + ".py.txt"
            and sha(root / "videos" / name) == item["sha256"]
            and "candidate:" + sha(root / "videos" / item["source"]) == item["policy"],
            "clip or program",
        )
    totals.update(clips=len(films["clips"]), sources=len(data["sources"]))
    return totals


def archives(root):
    from report import bundle, release
    from study import workflow

    from . import census, deploy, probe, protocol

    for directory, live in (
        (root, protocol.ROOT),
        (root / "probe", probe.ROOT),
        (root / "archive", census.ROOT),
        (root / "deployment", deploy.ROOT),
    ):
        evidence = directory / "evidence"
        summary = audit_tables.summary(directory)
        later = live != protocol.ROOT
        stages = ("development",) if later else workflow.STAGES
        seals = (
            {"development": summary["usage"]["seal"]}
            if later
            else {k: summary["stages"][k]["seal"] for k in stages}
        )
        release.compressed(evidence, live.name, seals)
        if live.exists():
            bundle.check(evidence, stages=stages, against=live)
        else:
            bundle.restore(evidence, live, development=later)


def full():
    from report.release import same_directory
    from study import register

    from . import (
        advance,
        allocate,
        census,
        deploy,
        detail,
        geometry,
        mechanism,
        movies,
        opportunity,
        pooling,
        probe,
        protocol,
        reproduce,
        retries,
        runner,
        screening,
        tabulate,
        tip_note,
        trajectory,
        view,
    )

    protocol.verify()
    archives(HERE)
    # Check each block of preregistered decisions in historical order.
    chain = [
        protocol.LOCK,
        allocate.LOCK,
        census.CATALOGUE,
        screening.LOCK,
        protocol.SELECTION,
        pooling.LOCK,
        probe.PLAN,
        census.PLAN,
        deploy.SPEC,
        deploy.PLAN,
    ]
    revisions = [register.publication(p) for p in chain]
    for i, commit in enumerate(revisions[1:]):
        register.git("merge-base", "--is-ancestor", revisions[i], commit + "^")
    for spec in (
        movies.RULE,
        detail.HERE / "PLAN.md",
        HERE / "replication" / "PLAN.md",
        pooling.PLAN,
        screening.HERE / "PLAN.md",
    ):
        register.git("merge-base", "--is-ancestor", register.publication(spec), revisions[1] + "^")
    print("Verified chronology. Reconstructing the pilot from recorded replies.", flush=True)
    data = runner.run("test", audit=True)
    results = HERE / "results"
    tabulate.export(data, results, verify=True)
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        detail.export(data, protocol.ROOT, results, tmp / "detail")
        allocate.export(results, tmp / "allocation")
        probe.export(tmp / "probe")
        census.export(tmp / "archive")
        deploy.export(tmp / "deployment")
        pooling.export(results / "slots.csv", tmp / "archive" / "programs.csv", tmp / "pooling")
        screening.export(tmp / "archive" / "trials.csv", tmp / "screening")
        mechanism.export(HERE, tmp / "mechanism")
        retries.export(tmp / "retries")
        for name in (
            "detail",
            "allocation",
            "probe",
            "archive",
            "pooling",
            "mechanism",
            "retries",
            "screening",
            "deployment",
        ):
            same_directory(HERE / name / "results", tmp / name)
    plan = data["manifest"]["identity"]["plan"]
    reruns = reproduce.verify(protocol.ROOT, plan, HERE / "replication")
    if reruns["reruns"]["comparisons"] != sum(
        s["counts"]["episodes"] for s in data["stages"].values()
    ):
        raise ValueError("Reruns do not cover the original episodes")
    movies.check(data, probe.run(audit=True))
    geometry.verify()
    advance.verify()
    opportunity.verify(opportunity.HERE)
    trajectory.verify(trajectory.HERE)
    tip_note.verify()
    check.require(
        (HERE / "index.html").read_text() == view.page(view.build()), "viewer regeneration"
    )
    print("Verified all stage seals, tables, replay records, films and the offline viewer.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    os.environ.pop("DEEPSEEK_API_KEY", None)
    print(json.dumps(portable(HERE), indent=2), flush=True)
    if args.full:
        full()


if __name__ == "__main__":
    main()
