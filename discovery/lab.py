"""Independent development runs of the discovery loop, separate from the sealed pilot."""

import argparse
import json
import multiprocessing
import random
import re
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
from pathlib import Path

from benchmarks import splits
from evaluator import sandbox
from evaluator import simulator as sim
from experiments import records
from search import engine, logs

from . import (
    collect,
    contrast,
    donors,
    evolution,
    execution,
    export,
    fields,
    prompts,
    registry,
    repeats,
    run,
)
from . import design as d
from .design import check

LAB = d.PROJECT / "runs" / "discovery-lab"
FEEDBACK_ARMS = ("standard", "execution")
FEEDBACK_PAIRS = {
    "compare": FEEDBACK_ARMS,
    "compare-signals": ("execution", "signals"),
    "compare-fields": ("signals", "fields"),
}
FEEDBACK_TYPES = (*FEEDBACK_ARMS, "signals", "fields")
CONTEXTS = ("local", *contrast.ARMS)


@dataclass(frozen=True)
class Experiment:
    tasks: tuple[str, ...]
    seed: int
    rounds: int = 6
    common: int = 3
    mode: str = "paired"
    train: int = 4
    validation: int = 8
    test: int = 16
    feedback: str = "standard"
    archive: str = "prefix"

    @property
    def arms(self):
        if self.feedback in FEEDBACK_PAIRS:
            return FEEDBACK_PAIRS[self.feedback]
        if self.mode == "compare-reuse":
            return contrast.ARMS
        return d.ARMS if self.mode == "paired" else (self.mode,)

    @property
    def calls(self):
        return len(self.tasks) * (self.common + len(self.arms) * (self.rounds - self.common))

    @property
    def measure_fields(self):
        return self.feedback in ("fields", "compare-fields")

    def __post_init__(self):
        check(
            bool(self.tasks)
            and len(set(self.tasks)) == len(self.tasks)
            and set(self.tasks) <= d.TASKS.keys(),
            "task list",
        )
        check(self.mode in (*CONTEXTS, "paired", "compare-reuse"), "study type")
        check(self.feedback in (*FEEDBACK_TYPES, *FEEDBACK_PAIRS), "feedback mode")
        check(
            self.feedback not in FEEDBACK_PAIRS or self.mode in CONTEXTS,
            "compare feedback at fixed context using --mode local, transfer or contrast",
        )
        check(self.archive in ("prefix", donors.LABEL), "archive type")
        if self.archive == donors.LABEL:
            check(self.mode != "local", "an archive requires a branch with peer access")
        else:
            check(self.mode == "local" or len(self.tasks) > 1, "multiple tasks for transfer")
        check(
            all(
                type(n) is int
                for n in (
                    self.seed,
                    self.common,
                    self.rounds,
                    self.train,
                    self.validation,
                    self.test,
                )
            ),
            "integer settings",
        )
        check(
            0 <= self.seed < 2**32 and 2 <= self.common < self.rounds and self.calls <= d.REQUESTS,
            "two founders, revisions and bounded request count",
        )
        check(
            min(self.train, self.validation, self.test) >= 1
            and max(self.train, self.validation, self.test) <= 10000,
            "panel sizes",
        )


@dataclass(frozen=True)
class Trial(d.Slot):
    experiment: Experiment
    past: tuple[tuple[str, str], ...] = ()

    @property
    def context(self):
        return self.experiment.mode if self.arm in FEEDBACK_TYPES else self.arm

    @property
    def test_reuse(self):
        return self.context == "contrast"

    @property
    def show_diagnostics(self):
        return (
            self.experiment.feedback in ("execution", "signals", "compare-signals")
            or self.experiment.measure_fields
            or self.arm == "execution"
        )

    @property
    def show_signals(self):
        return (
            self.experiment.feedback == "signals"
            or self.experiment.measure_fields
            or self.arm == "signals"
        )

    @property
    def show_fields(self):
        return self.experiment.feedback == "fields" or self.arm == "fields"

    @property
    def measure_diagnostics(self):
        # A shared proposal can be revisited after the fork. Never add diagnostics
        # to a common prompt when comparing two feedback conditions.
        return self.show_diagnostics or (
            self.experiment.feedback == "compare" and self.arm == "prefix"
        )

    def history(self):
        return [
            d.Slot(self.key, "prefix" if r <= self.experiment.common else self.arm, r).name
            for r in range(1, self.turn)
        ]

    def peers(self):
        if self.context not in contrast.ARMS:
            return {}
        if self.experiment.archive == donors.LABEL:
            available = {task: [name] for task, name in self.past if task != self.key}
            check(bool(available), "at least one winning peer from another task")
            return available
        return {
            key: [d.Slot(key, "prefix", r).name for r in range(1, self.experiment.common + 1)]
            for key in self.experiment.tasks
            if key != self.key
        }


def schedule(config, bank=None):
    if bank is None:
        bank = donors.load() if config.archive == donors.LABEL else {}
    past = tuple((row["task"], name) for name, row in bank.items())
    for stage in ("prefix", "fork"):
        turns = (
            range(1, config.common + 1)
            if stage == "prefix"
            else range(config.common + 1, config.rounds + 1)
        )
        for i, k in enumerate(config.tasks):
            for r in turns:
                arms = config.arms if (r + i) % 2 == 0 else config.arms[::-1]
                for arm in ("prefix",) if stage == "prefix" else arms:
                    yield stage, Trial(k, arm, r, config, past)


def panels(spec):
    """Exclude the pilot, earlier registered splits and early development setups."""
    old = json.loads(splits.MANIFEST.read_bytes())["scenes"]
    used = set(range(128))
    boards = {splits.kit_for_seed(seed, 512) for seed in used}
    for task, groups in old.items():
        for seeds in groups.values():
            used.update(seeds)
            if task == sim.PROCEDURAL:
                boards.update(splits.kit_for_seed(s, 512) for s in seeds)
    for groups in d.layouts().values():
        boards.update(groups["boards"].values())
        for s in d.SIZES:
            used.update(groups[s])
    if "kits" in spec.tasks:
        remaining = 512 - len(boards)
        check(
            spec.train + spec.validation + spec.test <= remaining,
            f"available unused boards for kits: --train + --validation + --test must be <= {remaining}",
        )
    rng = random.Random(spec.seed)
    result = {}
    for task in spec.tasks:
        result[task] = {}
        for phase in d.SIZES:
            starts = []
            while len(starts) < getattr(spec, phase):
                seed = rng.randrange(128, 2**31)
                if seed in used:
                    continue
                if task == "kits":
                    board = splits.kit_for_seed(seed, 512)
                    if board in boards:
                        continue
                    boards.add(board)
                used.add(seed)
                starts.append(seed)
            result[task][phase] = starts
    return result


def describe(config):
    bank = donors.load() if config.archive == donors.LABEL else {}
    order = list(schedule(config, bank))
    slots = [s.name for _, s in order]
    check(len(set(slots)) == len(slots) == config.calls, "planned calls")
    sources = [*registry.SOURCES, "lab.py", "export.py", "contrast.py", "donors.py"]
    if config.archive == donors.LABEL:
        for _, slot in order:
            slot.peers()
    if config.feedback != "standard":
        sources.extend(
            (
                "_mark.py",
                "execution.py",
                "instruments.py",
                "movies.py",
                "readings.py",
                "telemetry.py",
            )
        )
    if config.measure_fields:
        sources.append("fields.py")
    return {
        "spec": {**asdict(config), "tasks": list(config.tasks)},
        "slots": slots,
        "request_cap": len(slots),
        **({"archive": donors.describe(bank)} if bank else {}),
        "max_diagnostic_replays": sum(s.measure_diagnostics for _, s in order) * d.VARIANTS,
        **({"diagnostic_observers_per_replay": 2} if config.measure_fields else {}),
        "panels": panels(config),
        "max_rollouts": {
            "training": config.calls * d.VARIANTS * config.train,
            "validation": config.calls * d.VARIANTS * config.validation,
            "test": len(config.tasks) * len(config.arms) * config.test,
        },
        "api_settings": {"max_tokens": d.MAX_TOKENS, "max_body_bytes": d.MAX_BYTES},
        "evaluator": logs.code_hash(),
        "inputs": {p: records.file_hash(d.HERE / p) for p in sources},
    }


def proposal(slot, rows, book, manifest, live):
    study_reuse = slot.experiment.mode in ("contrast", "compare-reuse") and slot.arm != "prefix"
    if slot.experiment.archive == donors.LABEL and slot.context in contrast.ARMS:
        study_reuse = True
    visible = fields.context(slot, rows) if slot.show_fields else rows
    if study_reuse:
        req = contrast.request(slot, visible)
    else:
        req = (
            execution.request(slot, visible)
            if slot.show_diagnostics
            else prompts.request(slot, visible)
        )
    path = book.root / "requests" / slot.name
    if live:
        if paused(book.root, manifest):
            raise collect.Paused("Paused between programs")
        paid = {p.parent.name for p in path.parent.glob("*/request.json")}
        check(
            paid | {slot.name} <= set(manifest["slots"])
            and len(paid | {slot.name}) <= manifest["request_cap"],
            "development request cap",
        )
        check(
            not (path / "response.json").exists() or (path / "request.json").exists(),
            "complete request",
        )
        path.mkdir(parents=True, exist_ok=True)
        if slot.name not in paid:
            print(f"DeepSeek {len(paid) + 1}/{manifest['request_cap']} · {slot.name}", flush=True)
        engine._response(path, req, None)
    check(logs.read(path / "request.json") == req, "reconstructed development prompt")
    answer = logs.read(path / "response.json")
    check(answer["request"] == logs.digest(req), "development reply")
    gen = answer["generation"]
    row = evolution.family(slot, gen, [rows[n] for n in slot.history()])
    row.update(shown=req["shown"], leader=req["leader"], response=logs.digest(answer))
    row["usage"] = {k: v for k, v in gen.items() if k != "source"} if gen else None
    programs = evolution.materialize({slot.name: row})
    observed, diffs = book.measure(programs, probe=row["code"].get("probe", False))
    row["first_move_diff"] = diffs
    for v in row["versions"]:
        v["train"] = observed[v["name"]]
    if study_reuse:
        row["reuse"] = contrast.inspect(slot, rows, row, abridged=req["abridged"])
    if slot.experiment.measure_fields:
        fields.attach(book, row, live)
    elif slot.experiment.feedback in ("signals", "compare-signals"):
        # Run the same instrument in both arms. Only visibility of its extra
        # fields changes after the shared beginning.
        execution.attach(book, row, live, signals=True)
    elif slot.measure_diagnostics:
        execution.attach(book, row, live)
    if live:
        book.timer.checkpoint()
        print(slot.name, prompts.outcomes(row) or row["problem"], flush=True)
    return row


def choose(config, rows, results):
    winners = {}
    for arm in config.arms:
        options = []
        for row, v in evolution.variants(rows.values()):
            if row["arm"] not in ("prefix", arm):
                continue
            score = evolution.score(results[v["name"]])
            check(score["n"] == config.validation, "validation count")
            rank = (score["success"], -score["fault"], *evolution.rank(row, v))
            options.append((rank, v["name"]))
        winners[arm] = max(options)[1] if options else None
    return winners


@contextmanager
def stage_book(root, stage, key, starts, previous, exclude, workers):
    folder = root / stage / key
    if workers:
        (root / "frames" / key / ".locks").mkdir(exist_ok=True, parents=True)
        folder.mkdir(parents=True, exist_ok=True)
        clock = records.ActiveTimer(folder)
        executor = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=collect.initialize,
            initargs=(key,),
        )
    else:
        clock = executor = nullcontext()
    with clock as timer, executor as pool:
        yield collect.Book(root, stage, key, starts, previous, exclude, pool, timer)


def paused(root, manifest):
    return (root / "PAUSE").exists() or ("repeat" in manifest and (root.parent / "PAUSE").exists())


def conduct(root, spec, manifest, workers, *, through="test"):
    """Reconstruct every prompt and decision before spending another request."""
    check(through in ("fork", "validation", "test"), "known endpoint")
    rows = {}
    bank = donors.load() if spec.archive == donors.LABEL else {}
    if bank:
        check(donors.describe(bank) == manifest["archive"], "same training examples")
    order = list(schedule(spec, bank))
    selections = {}
    excluded = {k: set() for k in spec.tasks}
    previous = logs.digest(manifest)
    trials = {}
    comparisons = {}
    reuse = {}
    for stage in d.STAGES:
        for key in spec.tasks:
            stamp = root / stage / key / "seal.json"
            active = workers if not stamp.exists() else 0
            if active and paused(root, manifest):
                raise collect.Paused("Paused between task stages")
            phase = "train" if stage in ("prefix", "fork") else stage
            starts = manifest["panels"][key][phase]
            with stage_book(
                root,
                stage,
                key,
                starts,
                previous,
                excluded[key] if phase != "train" else (),
                active,
            ) as book:
                if phase == "train":
                    fresh = {}
                    for part, slot in order:
                        if part == stage and slot.key == key:
                            # The archive is a read-only source of other tasks' public
                            # examples. It never joins this run's selection pools.
                            context = rows
                            if bank and slot.context in contrast.ARMS:
                                offered = {
                                    n: bank[n] for names in slot.peers().values() for n in names
                                }
                                context = {**rows, **offered}
                            row = proposal(slot, context, book, manifest, bool(active))
                            fresh[slot.name] = rows[slot.name] = row
                    data = {"rows": fresh}
                else:
                    local = {n: r for n, r in rows.items() if r["task"] == key}
                    sources = evolution.materialize(local)
                    if stage == "validation":
                        evaluated, _ = book.measure(sources)
                        values = run.results_only(evaluated)
                        selections[key] = choose(spec, local, values)
                        reuse.update(contrast.evaluate(local, values))
                        data = {"selected": selections[key], "validation": values}
                    else:
                        data = assessment(book, sources, selections[key])
                        trials[key] = data["test_scores"]
                        if len(spec.arms) == 2:
                            comparisons[key] = paired(data["outcomes"], *spec.arms)
            summary = book.summary()
            excluded[key].update(summary["layouts"].values())
            seal = {
                "stage": stage,
                "task": key,
                "previous": previous,
                "summary": summary,
                "timing": logs.read(stamp.parent / "timing.json"),
                "data": data,
            }
            if active:
                logs.write(stamp, seal)
            check(logs.read(stamp) == seal, "development stage order and recorded decisions")
            previous = logs.digest(seal)
        if stage == through and through != "test":
            return previous
    measured = [r for row in rows.values() for r in row.get("diagnostics", {}).values()]
    check(len(measured) <= manifest["max_diagnostic_replays"], "diagnostic budget")
    return {
        "manifest": logs.digest(manifest),
        "final": previous,
        "selected": selections,
        "test_scores": trials,
        "paired": comparisons,
        **({"reuse": reuse} if reuse else {}),
        "usage": {
            arm: usage([r for r in rows.values() if r["arm"] == arm])
            for arm in ("prefix", *spec.arms)
        },
        "requests": spec.calls,
        **({"archive": manifest["archive"]} if bank else {}),
        "diagnostics": {
            "replays": len(measured),
            "matched": sum(r["matched"] for r in measured),
            **(
                {"fields_matched": sum(r["fields_status"] == "matched" for r in measured)}
                if spec.measure_fields
                else {}
            ),
            "worker_seconds": sum(r["seconds"] for r in measured),
        },
    }


def paired(outcomes, control, intervention):
    """Matched new starts for two frozen choices, including missing selections as failures."""
    pairs = [
        (a["result"] == "success", b["result"] == "success")
        for a, b in zip(outcomes[control], outcomes[intervention], strict=True)
    ]
    gains = pairs.count((False, True))
    losses = pairs.count((True, False))
    return {
        "control": control,
        "intervention": intervention,
        "n": len(pairs),
        "gains": gains,
        "losses": losses,
        "both": pairs.count((True, True)),
        "neither": pairs.count((False, False)),
        "difference_pp": round(100 * (gains - losses) / len(pairs), 6),
    }


def usage(rows):
    received = [r["usage"] for r in rows if r["usage"]]
    return {
        "reserved": len(rows),
        "replies": len(received),
        "input_tokens": sum(u["input_tokens"] for u in received),
        "output_tokens": sum(u["output_tokens"] for u in received),
        "training_assignments": sum(len(v["train"]) for _, v in evolution.variants(rows)),
        "diagnostic_replays": sum(len(r.get("diagnostics", {})) for r in rows),
        "verified_landmark_logs": sum(len(r.get("fields", {})) for r in rows),
    }


def assessment(book, sources, selected):
    records, _ = book.measure({a: sources[n] for a, n in selected.items() if n})
    for arm, n in selected.items():
        if not n:
            records[arm] = [{"result": "interrupted"} for _ in book.seeds]
    outcomes = run.results_only(records)
    return {
        "outcomes": outcomes,
        "selected": selected,
        "test_scores": {k: evolution.score(v) for k, v in outcomes.items()},
    }


def directory(name):
    check(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", name) is not None, "development run name")
    path = LAB / name
    check(path.resolve() == LAB.resolve() / name and not path.is_symlink(), "development directory")
    return path


def execute(root, spec, *, workers=0, limit=None, count=1):
    metadata = repeats.plan(describe(spec), count)
    if workers:
        check(
            root.parent == LAB
            and root == directory(root.name)
            and 1 <= workers <= collect.MAX_WORKERS,
            "separate live directory and worker count",
        )
        check(limit == metadata["request_cap"], "explicit exact request allocation")
        root.mkdir(exist_ok=True, parents=True)
    path = root / "manifest.json"
    with logs.locked(root) if workers else nullcontext():
        if workers and not path.exists():
            check({p.name for p in root.iterdir()} == {".lock"}, "unused development directory")
            logs.write(path, metadata)
        check(logs.read(path) == metadata, "same invocation and implementation on resume")
        if count > 1:
            return repeats.execute(root, spec, metadata, workers, conduct)
        result = conduct(root, spec, metadata, workers)
        if workers:
            check(result == conduct(root, spec, metadata, 0), "offline replay")
            if not (root / "summary.json").exists():
                logs.write(root / "summary.json", result)
        check(logs.read(root / "summary.json") == result, "assessment")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    for name in ("plan", "run"):
        cmd = cli.add_parser(name)
        cmd.add_argument("--tasks", choices=d.TASKS, nargs="+", required=True)
        cmd.add_argument("--seed", type=int, required=True)
        cmd.add_argument(
            "--repeats",
            type=int,
            default=1,
            help="Start each search from scratch on the same panels. The total cap covers all repeats.",
        )
        cmd.add_argument(
            "--archive",
            choices=("prefix", donors.LABEL),
            default="prefix",
            help="Use this run's shared beginning or successful training programs from the pilot.",
        )
        cmd.add_argument(
            "--mode",
            choices=(*CONTEXTS, "paired", "compare-reuse"),
            default="paired",
            help="Use compare-reuse to compare optional transfer with a model-designed paired test.",
        )
        cmd.add_argument(
            "--feedback",
            choices=(*FEEDBACK_TYPES, *FEEDBACK_PAIRS),
            default="standard",
            help="At fixed context compare standard vs execution, compare-signals for execution vs signals, or compare-fields for signals vs per-object pose and target counts.",
        )
        for field in ("rounds", "common", "train", "validation", "test"):
            cmd.add_argument("--" + field, type=int, default=getattr(Experiment, field))
        if name == "run":
            cmd.add_argument("name")
            cmd.add_argument("--workers", type=int, choices=range(1, 7), default=2)
            cmd.add_argument(
                "--live-deepseek",
                type=int,
                required=True,
                metavar="REQUESTS",
                help="Billable request cap, must match the plan",
            )
    audit = cli.add_parser("audit")
    audit.add_argument("name")
    deploy = cli.add_parser("export")
    deploy.add_argument("name")
    deploy.add_argument("task", choices=d.TASKS)
    deploy.add_argument("arm", choices=(*CONTEXTS, *FEEDBACK_TYPES))
    deploy.add_argument("--repeat", type=int, help="One-based search number in a repeated study")
    deploy.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action in ("audit", "export"):
        root = directory(args.name)
        meta = logs.read(root / "manifest.json")
        fields = meta["spec"]
        count = meta.get("repeats", 1)
        result = execute(
            root, Experiment(**{**fields, "tasks": tuple(fields["tasks"])}), count=count
        )
        if args.action == "export":
            if count > 1:
                if args.repeat is None or not 1 <= args.repeat <= count:
                    parser.error(f"Choose --repeat between 1 and {count}")
                root = root / repeats.label(args.repeat)
                result = logs.read(root / "summary.json")
            elif args.repeat not in (1, None):
                parser.error("This series contains only one search")
            task = args.task
            if args.arm not in result["selected"].get(task, {}):
                parser.error("Choose a task and arm present in this series")
            version = result["selected"][task][args.arm]
            if not version:
                parser.error("No runnable selection")
            prefix = logs.read(root / "prefix" / task / "seal.json")["data"]["rows"]
            fork = logs.read(root / "fork" / task / "seal.json")["data"]["rows"]
            source = evolution.materialize({**prefix, **fork})[version]
            export.save(args.out, source)
            print(version, sandbox.identifier(source))
            return
    else:
        spec = Experiment(
            tuple(args.tasks),
            args.seed,
            args.rounds,
            args.common,
            args.mode,
            args.train,
            args.validation,
            args.test,
            args.feedback,
            args.archive,
        )
        if args.action == "plan":
            result = repeats.plan(describe(spec), args.repeats)
            result.pop("inputs")
            result.pop("panels")
        else:
            result = execute(
                directory(args.name),
                spec,
                workers=args.workers,
                limit=args.live_deepseek,
                count=args.repeats,
            )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
