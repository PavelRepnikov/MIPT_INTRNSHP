"""Equal-weight method comparisons within preplanned, matched development runs."""

from statistics import mean

from . import analysis, records
from .report import interval


def _schedule(spec, task):
    if task not in spec["tasks"]:
        raise ValueError(f"{spec['id']} does not include {task}")
    return (
        sorted(spec["seeds"]),
        sorted(spec["methods"]),
        spec["tasks"][task],
        spec["slots"],
        spec["checkpoints"],
        spec.get("founders", 2),
        spec.get("elite_size", 5),
        spec.get("max_tokens", 4096),
        spec.get("max_prompt_bytes"),
    )


def _index(result, task, seeds, methods, resets):
    jobs = [job for job in result["jobs"] if job["task"] == task]
    lookup = {(j["seed"], j["method"]): j for j in jobs}
    if len(jobs) != len(lookup) or set(lookup) != {(s, m) for s in seeds for m in methods}:
        raise ValueError("Expected exactly one completed job per method and seed")
    for job in jobs:
        if job["usage"]["interrupted"]:
            raise ValueError("Incomplete evidence from an interrupted search or panel")
        peer = lookup[job["seed"], methods[0]]
        if job["founders"] != peer["founders"]:
            raise ValueError("Methods must share the same starting programs for each seed")
        # Keep charged zeros for empty archives. For each scene actually
        # executed, the fingerprint must agree across methods, seeds and starts.
        for scene, digest in job["resets"].items():
            if digest != resets.setdefault(scene, digest):
                raise ValueError(f"Unmatched reset for scene {scene}")
    return lookup


def _contrast(values):
    return {
        **analysis.estimate(values),
        "wins": sum(x > 0 for x in values),
        "ties": sum(x == 0 for x in values),
        "losses": sum(x < 0 for x in values),
    }


def _summarize(scores, focal):
    estimates = {}
    contrasts = {}
    for method, metrics in scores.items():
        estimates[method] = {k: analysis.estimate(v) for k, v in metrics.items()}
        if method != focal:
            contrasts[method] = {
                k: _contrast([a - b for a, b in zip(scores[focal][k], values, strict=True)])
                for k, values in metrics.items()
            }
    return {"methods": estimates, "differences": contrasts}


def paired(roots, focal, task=None):
    """Average across planned starting conditions first, then resample whole seeds."""
    if not roots:
        raise ValueError("Choose at least one experiment")
    runs, starts, resets = {}, set(), {}
    for path in roots:
        manifest, result = records.results(path)
        spec = manifest["spec"]
        name = spec["id"]
        if name in runs:
            raise ValueError(f"Experiment {name} repeated. A replay is not a new experiment.")
        if task is None:
            if len(spec["tasks"]) != 1:
                raise ValueError("Specify --task for a multi-task comparison")
            task = next(iter(spec["tasks"]))
        if not runs:
            schedule = _schedule(spec, task)
            seeds, methods = schedule[:2]
            if len(methods) < 2 or focal not in methods:
                raise ValueError("Choose a method in a comparison with at least two methods")
            generator = manifest["model"]
            implementation = manifest["code"]["search"]
        if _schedule(spec, task) != schedule:
            raise ValueError("Use matching methods, scenes, search seeds and budgets")
        if manifest["model"] != generator or manifest["code"]["search"] != implementation:
            raise ValueError("Use the same generator and search implementation across experiments")
        if "peg_start" in spec:
            if spec["peg_start"] in starts:
                raise ValueError("Repeated numerical start with the same search seeds")
            starts.add(spec["peg_start"])
        lookup = _index(result, task, seeds, methods, resets)
        runs[name] = {
            method: {
                metric: [lookup[s, method][metric] for s in seeds] for metric in analysis.METRICS
            }
            for method in methods
        }
    overall = {
        method: {
            metric: [
                mean(scores[method][metric][i] for scores in runs.values())
                for i in range(len(seeds))
            ]
            for metric in analysis.METRICS
        }
        for method in methods
    }
    return {
        "task": task,
        "method": focal,
        "generator": generator,
        "seeds": seeds,
        "experiments": {name: _summarize(scores, focal) for name, scores in runs.items()},
        "overall": _summarize(overall, focal),
    }


def markdown(data):
    focal = data["method"]
    overall = data["overall"]
    lines = [
        f"# Paired method comparison for {data['task']}",
        "",
        f"Method **{focal}** minus each control. Each experiment has equal weight within a seed.",
        "",
        "| Experiment | Control | Research difference | Wins / ties / losses | Validation difference | Area difference |",
        "|---|---|---:|---:|---:|---:|",
    ]
    blocks = list(data["experiments"].items())
    if len(blocks) > 1:
        blocks.append(("**Overall**", overall))
    for name, summary in blocks:
        for method, metrics in summary["differences"].items():
            score = metrics["research_rate"]
            lines.append(
                f"| {name} | {method} | {interval(score, delta=True)} | "
                f"{score['wins']} / {score['ties']} / {score['losses']} | "
                f"{interval(metrics['validation_rate'], delta=True)} | "
                f"{interval(metrics['auc'], delta=True)} |"
            )
    methods = overall["methods"]
    lines += [
        "",
        "## Research success by paired search seed",
        "",
        "| Seed | " + " | ".join(methods) + " |",
        "|---:|" + "---:|" * len(methods),
    ]
    for i, seed in enumerate(data["seeds"]):
        scores = [f"{stats['research_rate']['values'][i]:.1%}" for stats in methods.values()]
        lines.append(f"| {seed} | " + " | ".join(scores) + " |")
    lines += [
        "| **Mean** | "
        + " | ".join(f"{r['research_rate']['mean']:.1%}" for r in methods.values())
        + " |",
        "",
        (
            "Differences are in percentage points. Wins, ties and losses count search seeds. "
            "Brackets show descriptive 95% bootstrap intervals over paired seeds with layouts "
            "and starting conditions fixed. A single seed gives no interval. Small samples and "
            "reused controllers limit generalization."
        ),
    ]
    return "\n".join(lines)
