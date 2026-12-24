"""Verify the recovery study and optionally assemble a keyless, portable review ZIP."""

import argparse
import csv
import hashlib
import json
import lzma
import re
import zipfile
from collections import Counter
from pathlib import Path

import imageio_ffmpeg

from experiments import records
from report import release, standalone
from search import logs

from . import (
    changes,
    check,
    collect,
    distance_check,
    evidence,
    export,
    geometry,
    locations,
    movies,
    rawcheck,
    replay,
    view,
)
from . import protocol as p
from .confirmation import view as case_view
from .observations import Study
from .protocol import require
from .subsets import view as phase_view
from .transfer import view as transfer_view

HERE = p.HERE
READING = (
    "review.py",
    "README.md",
    "NOTES.md",
    "RESULTS.md",
    "TABLES.md",
    "PROTOCOL.md",
    "DIAGNOSTICS.md",
    "GEOMETRY.md",
    "LOCATIONS.md",
    "REPLAY.md",
    "REPRODUCTION.md",
    "confirmation/APPROACH.md",
    "confirmation/SENSORS.md",
    "subsets/PLAN.md",
    "transfer/PLAN.md",
    *(
        f"{folder}/{doc}.md"
        for folder in ("subsets", "transfer", "confirmation")
        for doc in ("README", "REPRODUCTION")
    ),
)


def documents(summary, tables, raw):
    html = (HERE / "index.html").read_text()
    markup = release.Navigation()
    markup.feed(html)
    markup.close()
    require(
        all(link.startswith("#") and link[1:] in markup.ids for link in markup.links),
        "internal navigation",
    )
    body = html.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    value = json.loads(body)
    require(
        not value["demo"]
        and standalone.page(view.TEMPLATE.read_text(), value) == html
        and value["registered"] == summary["registered"]
        and value["budget"] == summary["budget"]
        and value["flow"] == summary["enrollment"]
        and value["interventions"] == phase_view.payload()
        and value["caseStudy"] == case_view.payload()
        and value["preservation"] == transfer_view.payload(),
        "viewer summary",
    )
    pairs = value["pairs"]
    require(
        [r["slot"] for r in pairs]
        == [r["slot"] for r in logs.read(p.receipt("parents"))["data"]["pairs"]],
        "viewer order",
    )
    for row in tables["proposals"]:
        if row["pair"]:
            program = pairs[int(row["pair"]) - 1]["arms"][row["arm"]]
            require(
                program["gate"] == row["gate"]
                and program["source"] == view.code(raw[row["source"]]),
                "displayed program",
            )
    for section in ("diagnostics", "assessment"):
        for row in tables[section]:
            if row["pair"]:
                pair = pairs[int(row["pair"]) - 1]
                pos = int(row["index"]) - 1
                require(
                    pair[section][pos] == row["scene"]
                    and pair["arms"][row["arm"]][section][pos] == view.observation(row),
                    "displayed episode",
                )
    return value


def videos(summary, tables, payload):
    index = logs.read(movies.DIRECTORY / "index.json")
    require(
        index["assessment"] == summary["receipts"]["test"] and payload["clips"] == index["clips"],
        "viewer clips",
    )
    picks = changes.examples(
        [
            {**r, **{k: int(r[k]) for k in ("pair", "slot", "index", "scene")}}
            for r in tables["changes"]
        ]
    )
    require(summary["examples"] == picks and picks["absent"] == index["absent"], "case selection")
    files = {"index.json"}
    for i, (pick, clip) in enumerate(zip(picks["selected"], index["clips"], strict=True), 1):
        require(pick == {k: clip[k] for k in pick}, "movie role")
        stem = f"{i:02}-{pick['arm']}"
        for tag in ("parent", "revision", "paired"):
            info = clip[tag]
            name = stem + ("" if tag == "paired" else "-" + tag) + ".mp4"
            path = movies.DIRECTORY / name
            frames = info["frames"] if tag == "paired" else 1 + info["steps"]
            require(
                name == info["file"]
                and info["sha256"] == records.file_hash(path)
                and imageio_ffmpeg.count_frames_and_secs(str(path))[0] == frames,
                "video " + name,
            )
            files.add(name)
            if tag != "paired":
                arm = "parent" if tag == "parent" else pick["arm"]
                program = f"{pick['slot']:04}-{arm}.py.txt"
                require(
                    info["program"] == program
                    and info["outcome"] == pick["before" if arm == "parent" else "proposed"]
                    and info["policy"]
                    == "candidate:" + records.file_hash(movies.DIRECTORY / program),
                    "video program",
                )
                files.add(program)
    require(files == {path.name for path in movies.DIRECTORY.iterdir()}, "video list")


def repeats(summary, payload):
    path = replay.OUTPUT
    report = json.loads((path / "summary.json").read_bytes())
    proof = logs.read(path / "manifest.json")
    require(
        proof["receipts"] == summary["receipts"]
        and proof["workers"] == 4
        and report["stages"] == payload["repeat"],
        "verification scope",
    )
    require(proof["implementation"] == replay.implementation(), "replay code")
    with (path / "comparisons.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    for stage, group in report["stages"].items():
        matched = [r for r in rows if r["stage"] == stage]
        packet = path / (stage + ".json.xz")
        require(records.file_hash(packet) == group["sha256"], "repeat packets")
        with lzma.open(packet, "rt") as stream:
            keys = set(json.load(stream))
        require(
            len(matched)
            == group["comparisons"]
            == summary["enrollment"]["stages"][stage]["executions"].get("episodes", 0)
            and {r["key"] for r in matched} == keys
            and len(keys) == group["executions_reserved"]
            and sum(r["native_changed"] == "True" for r in matched) == group["native_changed"]
            and dict(Counter(r["classification"] for r in matched)) == group["classifications"],
            "repeat counts",
        )
    return report


def full():
    if p.ROOT.exists():
        counts = evidence.verify(against=p.ROOT)
    else:
        counts = evidence.restore(p.ROOT)
    print("Archive files", sum(c["files"] for c in counts.values()), flush=True)
    rawcheck.verify()
    print("All ordered seals match", flush=True)
    collect.run("test", audit=True)
    print("Decisions reconstructed", flush=True)
    study = Study()
    export.build(study, verify=True)
    print("Tables reconstructed", flush=True)
    replay.verify(study)
    geometry.build(study, verify=True)
    print("Reruns and post-result geometry checked", flush=True)
    movies.verify(study)
    view.build(verify=True)
    print("Clips and viewer checked", flush=True)


def review(path, *, subsets=False, transfer=False, confirmation=False):
    """Provide one compact scope for offline reading. Full journals stay in Git."""
    names = [
        "REVIEW.txt",
        "check.py",
        "index.html",
        "repair.pdf",
        "registration.json",
        *(p.receipt(stage).name for stage in p.STAGES),
    ]
    for folder, pattern in {
        "results": r"(?:assessment|changes|diagnostics|effects|layouts|pairs|proposals)\.csv|(?:manifest|summary)\.json|driver\.py\.txt|sources\.json\.xz",
        "locations": r"(?:parents|revisions)\.csv|summary\.json",
        "videos": r"index\.json|[0-9]{2}-(?:masked|usual|context)(?:-parent|-revision)?\.mp4|[0-9]{4}-(?:parent|masked|usual|context)\.py\.txt",
        "plots": r"(?:assessment|pipeline|transfers|effort)\.png",
    }.items():
        names.extend(
            str(f.relative_to(HERE))
            for f in sorted((HERE / folder).iterdir())
            if re.fullmatch(pattern, f.name)
        )
    if subsets or transfer or confirmation:
        from .subsets.release import REVIEW

        names.extend("subsets/" + name for name in REVIEW)
        names.extend(("distance_check.py", "replication/summary.json"))
        names.extend(
            "geometry/" + name
            for name in (
                "summary.json",
                "episodes.csv",
                "pairs.csv",
                "manifest.json",
                "timing.json",
                "trajectories.json.xz",
            )
        )
    if transfer or confirmation:
        from .transfer.release import REVIEW as TRANSFER

        names.extend("transfer/" + name for name in TRANSFER)
    if confirmation:
        from .confirmation import release as case

        names.extend(READING)
        names.extend("confirmation/" + name for name in case.REVIEW)
        names.extend(
            "confirmation/videos/" + name for name in case.recordings(HERE / "confirmation")
        )
    require(len(names) == len(set(names)), "unique review filenames")
    with zipfile.ZipFile(path, "x") as archive:

        def add(name, data):
            info = zipfile.ZipInfo("recovery/" + name, (2026, 12, 18, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)

        checksums = []
        for name in names:
            src = HERE / name
            require(
                src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(HERE),
                "review file",
            )
            data = src.read_bytes()
            add(name, data)
            if confirmation:
                checksums.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
        if confirmation:
            add("SHA256SUMS", "".join(checksums).encode())
    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None, "review ZIP")
    return records.file_hash(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="Restore or compare the raw study, then audit offline"
    )
    parser.add_argument("--review", type=Path, help="New destination ZIP file")
    parser.add_argument(
        "--with-subsets",
        action="store_true",
        help="Also verify and include the separate phase experiment",
    )
    parser.add_argument(
        "--with-transfer",
        action="store_true",
        help="Also verify and include the preservation study and phase experiment",
    )
    parser.add_argument(
        "--with-confirmation",
        action="store_true",
        help="Include all three follow-ups and the fixed-case videos",
    )
    args = parser.parse_args()
    result = check.verify(bootstrap=True)
    print(json.dumps(result, indent=2), flush=True)
    tables, summary, raw, _ = check.files(HERE / "results")
    locations.build(verify=True)
    payload = documents(summary, tables, raw)
    videos(summary, tables, payload)
    repeats(summary, payload)
    require((HERE / "repair.pdf").read_bytes().startswith(b"%PDF-"), "paper")
    if args.full:
        full()
    if args.with_subsets or args.with_transfer or args.with_confirmation:
        from .subsets import release as phases

        distance_check.verify()
        phases.verify(full=args.full)
    if args.with_transfer or args.with_confirmation:
        from .transfer import release as preservation

        preservation.verify(full=args.full)
    if args.with_confirmation:
        from .confirmation import release as case

        case.verify(full=args.full)
    if args.review:
        print(
            "Review SHA256",
            review(
                args.review,
                subsets=args.with_subsets,
                transfer=args.with_transfer,
                confirmation=args.with_confirmation,
            ),
        )
    print("Verified", p.ID)


if __name__ == "__main__":
    main()
