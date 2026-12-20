"""Replay a search from archived trials or run one new group without a model key."""

import argparse
import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from evaluator import sandbox
from experiments import records
from guard import common
from search import logs

from . import design as d
from . import experiment, measure, runner
from .aperture import design as aperture
from .aperture import once
from .pace import design as pace
from .policy import Recipe, controller, require
from .route import design as route


def group_input(group, seed=None):
    lock = logs.read(d.LOCK)
    proposals = logs.read(d.RECEIPTS["propose"])
    require(proposals["previous"] == logs.digest(lock), "archived proposals")
    plan = lock["plan"]
    require(type(group) is int and 1 <= group <= len(plan["groups"]), "group")
    original = plan["groups"][group - 1]
    selected = original
    if seed is not None:
        require(type(seed) is int and 0 <= seed <= 2**31 - 1, "new random seed")
        used, _ = d.blocked()
        for stage in d.STAGES:
            used.update(d.panels(plan, stage))
        used.update(d.panels(route.panels(plan), "search"))
        timing = logs.read(pace.LOCK)["plan"]
        for stage in pace.STAGES:
            used.update(d.panels(timing, stage))
        drawn = common.draw(seed, d.SCREEN + d.VALIDATE, used)
        selected = {"seed": seed, "screen": drawn[: d.SCREEN], "validate": drawn[d.SCREEN :]}
    return {
        "group": group,
        "proposal_digest": logs.digest(proposals),
        "plan": {"groups": [selected], "order_seed": plan["order_seed"]},
        "strategies": {"founders": [proposals["data"]["founders"][group - 1]]},
    }


def export(path, result):
    path.mkdir(parents=True, exist_ok=True)
    for name, run in result["methods"].items():
        choice = run["choice"]
        raw = controller(Recipe(**choice["recipe"]))
        require(sandbox.identifier(raw) == choice["policy"], "winner source")
        dest = path / (name + ".py")
        if dest.exists():
            require(not dest.is_symlink() and dest.read_bytes() == raw, "existing export")
        else:
            with dest.open("xb") as file:
                file.write(raw)
        print(
            f"{name} · slot {choice['slot']} · {choice['wins']}/{choice['starts']} validation · {dest}"
        )


def replay(group, root, out):
    inputs = group_input(group)
    book = runner.Ledger(root, "search", inputs["plan"], inputs["proposal_digest"])
    result = experiment.search(inputs["plan"], inputs["strategies"], book)["groups"][0]
    published = logs.read(d.RECEIPTS["search"])
    require(
        published["previous"] == inputs["proposal_digest"]
        and result == published["data"]["groups"][group - 1],
        "published group",
    )
    export(out, result)
    return result


def code():
    return logs.digest(
        {
            "evaluator": logs.code_hash(),
            "joint": {
                name: records.file_hash(d.HERE / f"{name}.py")
                for name in (
                    "repeat",
                    "policy",
                    "design",
                    "runner",
                    "measure",
                    "experiment",
                    "evolution",
                    "route/design",
                )
            },
        }
    )


def fresh(group, seed, root, workers, audit=False):
    """The registered study stays read only, including when a new run is resumed."""
    root = root.resolve()
    for location in (d.ROOT, route.ROOT, aperture.ROOT, pace.ROOT, once.ROOT, d.HERE):
        require(not root.is_relative_to(location.resolve()), "separate exploration directory")
    inputs = group_input(group, seed)
    identity = {"id": "independent-peg-repeat", "code": code(), "inputs": inputs}
    if not root.exists() and not audit:
        root.mkdir(parents=True)
    require(root.is_dir(), "existing exploration")
    manifest = root / "identity.json"
    if not manifest.exists():
        require(not audit and not any(root.iterdir()), "empty output directory")
        logs.write(manifest, identity)
    require(logs.read(manifest) == identity, "same experiment on resume")
    path = root / "result.json"
    folder = root / "search"
    if not audit:
        folder.mkdir(exist_ok=True)

    def run(**kwargs):
        book = runner.Ledger(root, "search", inputs["plan"], logs.digest(identity), **kwargs)
        data = experiment.search(inputs["plan"], inputs["strategies"], book)
        return book, data

    with logs.locked(root):
        if not path.exists():
            require(not audit and 1 <= workers <= 6, "live simulation")
            with (
                records.ActiveTimer(folder) as timer,
                ProcessPoolExecutor(
                    max_workers=workers,
                    mp_context=multiprocessing.get_context("spawn"),
                    initializer=measure.initialize,
                ) as pool,
            ):
                book, data = run(timer=timer, pool=pool)
            result = book.finish(data)
            offline, again = run()
            require(
                result == offline.finish(again) and identity["code"] == code(), "offline repeat"
            )
            logs.write(path, result)
        else:
            book, data = run()
            result = book.finish(data)
            require(result == logs.read(path), "repeated selections")
        if audit:
            print(
                "Verified",
                result["assignments"],
                "assignments and",
                result["executions"],
                "executions",
            )
        else:
            export(root / "programs", result["data"]["groups"][0])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    replay_cmd = cli.add_parser("replay", help="use a restored archive, no new simulation")
    replay_cmd.add_argument("--root", type=Path, default=d.ROOT)
    replay_cmd.add_argument("--out", type=Path, required=True)
    start = cli.add_parser("run", help="simulate one new group on 48 layouts")
    start.add_argument("--seed", type=int, required=True)
    start.add_argument("--out", type=Path, required=True)
    start.add_argument("--workers", type=int, choices=range(1, 7), default=2)
    for cmd in (replay_cmd, start):
        cmd.add_argument("--group", type=int, choices=range(1, d.GROUPS + 1), required=True)
    verify = cli.add_parser("audit", help="check a completed new group from disk")
    verify.add_argument("folder", type=Path)
    args = parser.parse_args()
    for var in (
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "OMP_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[var] = "1"
    if args.action == "replay":
        replay(args.group, args.root, args.out)
    elif args.action == "run":
        fresh(args.group, args.seed, args.out, args.workers)
    else:
        inputs = logs.read(args.folder / "identity.json")["inputs"]
        fresh(inputs["group"], inputs["plan"]["groups"][0]["seed"], args.folder, 0, audit=True)


if __name__ == "__main__":
    main()
