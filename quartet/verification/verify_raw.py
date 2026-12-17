"""Read the peg archive with Python 3.10+ and its standard library.

No archive member is extracted or run. Run with python3 -I -S verify_raw.py.
"""

import csv
import hashlib
import itertools
import json
import lzma
import math
import statistics
import tarfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "inputs" if (HERE / "inputs").is_dir() else HERE.parent
TASK = "PegInsertionSide-v1"
STAGES = ("search", "validation", "test")
ARMS = ("fresh", "wrist")
METHODS = ("rule", "matched", "fresh")
FAULTS = ("invalid_action", "policy_timeout", "policy_error")


def require(ok, where):
    if not ok:
        raise ValueError(f"Check failed for {where}")


def digest(x):
    payload = json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(payload).hexdigest()


def checked(raw, name):
    x = json.loads(raw)
    require(x.pop("checksum") == digest(x), name)
    return x


def load(name):
    return checked((DATA / name).read_bytes(), name)


def members(stage, source, *, frames=False):
    """Check all part hashes and content chains. Return only relevant data."""
    info = load(f"evidence/{stage}.json")
    require(info["stage"] == stage and info["manifest"] == source["collection"], stage)
    require(info["seal"] == source["stages"][stage], "stage receipt")
    seen = set()
    for i, part in enumerate(info["parts"], 1):
        name = f"{stage}-{i:03}.tar.xz"
        file = DATA / "evidence" / name
        if not file.is_file():
            raise FileNotFoundError(f"{name} requires the full checkout or the raw assessment ZIP")
        require(part["name"] == name and file.stat().st_size == part["compressed"], name)
        require(hashlib.sha256(file.read_bytes()).hexdigest() == part["sha256"], name)
        chain = hashlib.sha256()
        size = 0
        count = 0
        with tarfile.open(file, "r|xz") as archive:
            for item in archive:
                path = item.name
                require(item.isfile() and path not in seen and item.size <= 16 * 1024**2, path)
                seen.add(path)
                count += 1
                size += item.size
                raw = archive.extractfile(item).read()
                chain.update(path.encode("ascii") + b"\0" + hashlib.sha256(raw).digest())
                if path == "manifest.json":
                    require(digest(checked(raw, path)) == source["collection"], path)
                elif path == f"{stage}/seal.json":
                    require(checked(raw, path) == info["seal"], path)
                elif (
                    (
                        frames
                        and path.startswith(f"{stage}/{TASK}/starts/")
                        and path.endswith(".bin")
                    )
                    or path.startswith(f"{stage}/{TASK}/")
                    and path.endswith((".json", ".py"))
                ):
                    yield path, raw
        require(
            (count, size, chain.hexdigest())
            == (part["files"], part["bytes"], part["content_sha256"]),
            name,
        )
    require(f"{stage}/seal.json" in seen, "missing seal")


def behavior(rec):
    """Remove clocks and the pre-normalization capture. Keep effective sensors and actions."""
    x = dict(rec)
    del x["capture"]
    x["episode"] = {k: v for k, v in x["episode"].items() if k not in ("elapsed_s", "policy_s")}
    if "cost" in x:
        x["cost"] = {k: v for k, v in x["cost"].items() if k != "geometry_s"}
    return digest(x)


def expand(original, patch):
    if "record" in patch:
        rec = patch["record"]
    else:
        require(patch["clock"].keys() == {"elapsed_s", "policy_s"}, "timing update")
        rec = {
            **original,
            "capture": patch["capture"],
            "episode": {**original["episode"], **patch["clock"]},
        }
        if "cost" in rec:
            rec["cost"] = {**rec["cost"], "geometry_s": patch["geometry_s"]}
    require(digest(rec) == patch["digest"], "reconstructed rerun")
    return rec


def trial(rec, policy, scene):
    ep = rec["episode"]
    require(
        ep["task"] == TASK and ep["seed"] == scene and rec["policy"] == policy, "trial identity"
    )
    require(rec["success"] == (ep["outcome"] == "success"), "binary result")
    require(
        len(ep["actions"]) <= 100 and len(ep["state_hashes"]) == len(ep["actions"]) + 1,
        "trajectory length",
    )
    return ep["outcome"], len(ep["actions"]), behavior(rec)


def replay_totals(obs, done, stats):
    """Check comparable counts for either replay, including repeated uses and missing results."""
    matched = sum(done[r[0]][2] == r[4] for r in obs.values())
    changes = [
        r
        for r in obs.values()
        if done[r[0]][0] is not None and (done[r[0]][0] == "success") != (r[2] == "success")
    ]
    completed = sum(x[0] is not None for x in done.values())
    original_only = sum(r[2] == "success" for r in changes)
    expected = {
        "executions_reserved": len(done),
        "executions_completed": completed,
        "actions": sum(x[1] for x in done.values()),
        "comparisons": len(obs),
        "native_changed": len(changes),
        "unique_native_changed": len({r[0] for r in changes}),
        "original_only_wins": original_only,
        "repeat_only_wins": len(changes) - original_only,
    }
    require(all(stats[k] == v for k, v in expected.items()), "replay counts")
    labels = stats["classifications"]
    require(
        sum(labels.values()) == len(obs) and labels.get("exact", 0) == matched, "behavioral matches"
    )
    return matched, len(changes)


def read_stage(stage, source, additional):
    files = [DATA / "replay" / "evidence" / f"{stage}.json.xz"]
    if stage == "test" and additional:
        files.append(HERE / "results" / "test.json.xz")
    packets = [json.loads(lzma.decompress(file.read_bytes())) for file in files]
    reruns = [{} for _ in packets]
    records, obs = {}, {}
    for name, raw in members(stage, source):
        if name.endswith(".py"):
            records[name] = "candidate:" + hashlib.sha256(raw).hexdigest()
            continue
        x = checked(raw, name)
        if not Path(name).stem.isdigit():
            if name.endswith("/request.json"):
                records[name] = digest(x), x["slot"], x["operation"], x["body"]["max_tokens"]
            elif name.endswith("/response.json"):
                gen = x["generation"]
                records[name] = (
                    x["request"],
                    digest(gen),
                    gen["input_tokens"],
                    gen["output_tokens"],
                    gen["finish_reason"],
                )
            else:
                records[name] = x
            continue
        policy = x["policy"]
        scene = int(Path(name).stem)
        key = digest([stage, TASK, policy, scene])
        out, steps, fp = trial(x, policy, scene)
        diagnosis = x.get("diagnosis", {})
        phases = diagnosis.get("reached", [])
        prior = (diagnosis.get("previous") or {}).get("reached", [])
        obs[name] = (key, policy, out, steps, fp, "place" in phases, "place" in prior)
        original = digest(x)
        for saved, done in zip(packets, reruns, strict=True):
            patch = saved[key]
            if key in done:
                continue
            if patch == {"pending": key}:
                done[key] = (None, 0, None)
            elif patch["original"] == original:
                done[key] = trial(expand(x, patch), policy, scene)
    keys = {r[0] for r in obs.values()}
    reported = json.loads((DATA / "results/summary.json").read_bytes())["stages"][stage]
    counts = reported["counts"]
    require(
        reported["seal"] == source["stages"][stage] and counts["episodes"] == len(obs),
        "stage coverage",
    )
    require(
        counts["actions"] == sum(r[3] for r in obs.values())
        and counts["native"] == sum(r[2] == "success" for r in obs.values()),
        "stage totals",
    )
    for version, (saved, done) in enumerate(zip(packets, reruns, strict=True)):
        require(saved.keys() == done.keys() == keys, stage + " reconstructed cases")
        if version == 0:
            report = json.loads((DATA / "replay/results/summary.json").read_bytes())
            stats = report["stages"][stage]
        else:
            report = json.loads((HERE / "results/summary.json").read_bytes())
            stats = report["comparisons"]
        matched, changes = replay_totals(obs, done, stats)
        print(
            stage,
            ("first replay", "additional replay")[version],
            len(keys),
            "reruns.",
            matched,
            "of",
            len(obs),
            "comparisons identical.",
            changes,
            "changed native outcomes.",
        )
    return records, obs, reruns


def candidates(plan, scenes, alloc, source):
    records, obs, _ = read_stage("search", source, False)
    leaders = {}
    charges = Counter()
    for spec, choice in zip(plan, alloc["choices"], strict=True):
        seed = spec["seed"]
        require((seed, spec["block"]) == (choice["seed"], choice["group"]), "set assignment")
        for arm in ARMS:
            job = f"{TASK}/{seed}/{arm}"
            ranked = []
            founders = []
            for n in range(1, 11):
                folder = f"search/{job}/slots/{n:04}/"
                d = records[folder + "decision.json"]
                request, generation, inputs, outputs, stop = records[folder + "response.json"]
                require(
                    d["slot"] == n
                    and d["request_sha256"] == request
                    and (request, n, d["operation"], 4096) == records[folder + "request.json"]
                    and d["usage"] == {"input": inputs, "output": outputs}
                    and 0 <= outputs <= 4096,
                    folder,
                )
                shared = n <= 3 and arm != spec["order"][0]
                require(d["origin"] == ("shared" if shared else "live"), "shared founders")
                if not shared:
                    charges.update(calls=1, inputs=inputs, outputs=outputs)
                    if d["operation"] == "initialize":
                        charges["full_programs"] += 1
                        if stop == "length":
                            require(
                                outputs == 4096 and d["status"] == "invalid", "incomplete draft"
                            )
                            charges["cutoffs"] += 1
                eligible = d["status"] == "evaluated"
                executed = d["status"] in ("failed", "evaluated")
                require(d["simulator_calls"] == len(d["trials"]) == (8 if executed else 0), folder)
                if executed:
                    require(records[folder + "program.py"] == d["policy"], "program bytes")
                else:
                    require(d["status"] in ("duplicate", "invalid"), "unexecuted slot")
                arrival = present = wins = progress = faults = 0
                for event, scene in zip(d["trials"], scenes if executed else (), strict=True):
                    entry = obs.pop(folder + str(scene) + ".json")
                    require(entry[1] == d["policy"] and event["seed"] == scene, "search panel")
                    require(event["feedback"]["outcome"] == entry[2], "search outcome")
                    wins += entry[2] == "success"
                    faults += entry[2] in FAULTS
                    arrival += entry[5] or entry[6]
                    present += entry[5]
                    progress += event["progress"]
                require(
                    wins == d["successes"] and eligible == (executed and faults < 8),
                    "native search wins",
                )
                if n <= 3:
                    founders.append(
                        {
                            "request": request,
                            "generation": generation,
                            "policy": d.get("policy"),
                            "status": d["status"],
                            "wins": wins,
                            "arrivals": arrival if eligible else None,
                        }
                    )
                if eligible:
                    require(progress == d["progress"], "search progress")
                    ranked.append((-wins, -present, -progress, n, d["policy"]))
                if n in (5, 10):
                    require(ranked, "missing leader")
                    leaders[job, n] = min(ranked)[3:]
            require(founders == choice["views"][arm], "public founder readings")
            take_edit = any((item["arrivals"] or 0) >= 2 for item in founders)
            require(take_edit == (choice["choice"] == "wrist"), "allocation")
        require(choice["views"]["wrist"] == choice["views"]["fresh"], "identical founders")
    require(not obs and charges["calls"] == 816, "search coverage")
    report = json.loads((DATA / "results/summary.json").read_bytes())
    u = report["usage"]
    require(
        (charges["calls"], charges["inputs"], charges["outputs"])
        == (u["live_slots"], u["live_input"], u["live_output"]),
        "provider usage",
    )
    require(
        report["edited"] == sum(c["choice"] == "wrist" for c in alloc["choices"]),
        "allocation count",
    )
    print("Provider usage", dict(charges))
    return leaders


def select(leaders, scenes, selection, source):
    records, obs, _ = read_stage("validation", source, False)
    scores = {}
    for job, locked in selection["receipt"]["programs"].items():
        options = []
        panel = records[f"validation/{job}/panel.json"]
        for stop in (5, 10):
            slot, policy = leaders[job, stop]
            wins = 0
            for scene in scenes:
                rec = obs.pop(f"validation/{job}/{stop}/{scene}.json")
                require(rec[1] == policy, "validation program")
                wins += rec[2] == "success"
            options.append((wins, stop, slot, policy))
        wins, stop, slot, policy = max(options)
        require(
            locked == panel["selected"] == {"checkpoint": stop, "slot": slot, "policy": policy},
            "validation selection",
        )
        scores[job] = wins
    require(len(scores) == 96 and not obs, "validation coverage")
    return scores


def weights(plan, scores, allocation, selection):
    result = {name: {} for name in METHODS}
    require(len(plan) == 48 and len(selection["groups"]) == 12, "group count")
    require(selection["unit_denominator"] == 144, "weight unit")
    for g, group in enumerate(selection["groups"]):
        sets = plan[4 * g : 4 * g + 4]
        jobs = [f"{TASK}/{item['seed']}/{a}" for item in sets for a in ARMS]
        require(
            jobs == group["jobs"] and group["scores"] == [scores[k] for k in jobs],
            "validation ranks",
        )
        edit = {i for i in range(4) if allocation["choices"][4 * g + i]["choice"] == "wrist"}
        laws = {
            "rule": [edit],
            "matched": list(itertools.combinations(range(4), len(edit))),
            "fresh": [()],
        }
        for name, options in laws.items():
            distribution = Counter()
            for subset in options:
                active = [jobs[2 * i + (i in subset)] for i in range(4)]
                top = max(scores[k] for k in active)
                tied = [k for k in active if scores[k] == top]
                for k in tied:
                    distribution[k] += Fraction(1, len(options) * len(tied))
            require(sum(distribution.values()) == 1, "deployment probabilities")
            units = [distribution[k] * 144 for k in jobs]
            require(units == group["methods"][name]["deployed"], "selection weights")
            result[name].update({k: Fraction(1, 12) * distribution[k] for k in jobs})
    return result


def endpoint(rows, law, n_scenes):
    rates = {k: 100 * float(sum(r[j] * rows[j] for j in r) / n_scenes) for k, r in law.items()}
    return {
        **rates,
        "primary_pp": rates["rule"] - rates["matched"],
        "secondary_pp": rates["rule"] - rates["fresh"],
    }


def published_effects(law, wins, selection, report):
    """Check all paired contributions and the two nominal Student intervals."""
    for method, rate in endpoint(wins, law, 86).items():
        if method in METHODS:
            require(abs(report["methods"][method]["rate_percent"] - rate) < 1e-10, method + " rate")
    for question, method in (("primary", "matched"), ("secondary", "fresh")):
        values = []
        for group in selection["groups"]:
            contribution = sum(
                (law["rule"][job] - law[method][job]) * wins[job] for job in group["jobs"]
            )
            values.append(12 * 100 * contribution / 86)
        saved = report["contrasts"][question]
        require(
            all(abs(x - float(y)) < 1e-10 for x, y in zip(saved["group_pp"], values, strict=True)),
            question,
        )
        mean = float(statistics.mean(values))
        # Two-sided Student critical value with 11 degrees of freedom.
        half = 2.200985160082949 * statistics.stdev(values) / math.sqrt(12)
        require(abs(saved["effect_pp"] - mean) < 1e-10 and half > 0, "mean and variation")
        lo, hi = saved["student_95_pp"]
        require(abs(lo - mean + half) < 1e-8 and abs(hi - mean - half) < 1e-8, "nominal interval")
        signs = [sum((x > 0) - (x < 0) == k for x in values) for k in (1, 0, -1)]
        require(signs == [saved[k] for k in ("positive", "zero", "negative")], "directions")
        print(
            f"{question} difference {mean:+.4f} pp. Nominal 95% interval [{lo:+.4f}, {hi:+.4f}].",
            "Better, tied, worse",
            signs,
        )


def assess(scenes, selection, law, source):
    records, obs, reruns = read_stage("test", source, True)
    with (HERE / "results/comparisons.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    published = {r["original"]: r for r in rows}
    require(
        len(published) == len(rows) == 8256 and published.keys() == obs.keys(),
        "held-out comparison records",
    )
    wins = [Counter() for _ in range(3)]
    before, again, recent = wins
    missing = 0
    for job, locked in selection["receipt"]["programs"].items():
        panel = records[f"test/{job}/panel.json"]
        for scene in scenes:
            path = f"test/{job}/{scene}.json"
            key, policy, result, steps, fp, _, _ = obs.pop(path)
            require(policy == locked["policy"], "deployed program")
            before[job] += result == "success"
            again[job] += reruns[0][key][0] == "success"
            outcome, n, identity = reruns[1][key]
            missing += outcome is None
            recent[job] += outcome == "success"
            r = published[path]
            require((r["key"], r["policy"], r["scene"]) == (key, policy, str(scene)), path)
            require(
                (r["before"], r["before_steps"], r["original_identity"])
                == (result, str(steps), fp),
                path,
            )
            require(
                (r["after"], r["after_steps"], r["fresh_identity"])
                == (outcome or "", str(n) if outcome else "", identity or ""),
                path,
            )
            require(
                (r["classification"] == "exact") == (fp == identity), "fingerprint classification"
            )
        require(
            all(panel[k] == v for k, v in locked.items()) and panel["wins"] == before[job],
            "test outcome",
        )
    require(not obs, "assessment coverage")
    published_effects(
        law, before, selection, json.loads((DATA / "results/summary.json").read_bytes())
    )
    summary = json.loads((HERE / "results/summary.json").read_bytes())
    require(
        summary["source"] == digest(source) and summary["selection"] == digest(selection),
        "source binding",
    )
    require(
        summary["replay_sha256"]
        == hashlib.sha256((HERE / "results/test.json.xz").read_bytes()).hexdigest(),
        "rerun file",
    )
    require(
        summary["programs"] == len({row["policy"] for row in rows})
        and summary["layouts"] == len(scenes)
        and summary["stage"] == "test"
        and summary["model_requests"] == 0,
        "additional assessment scope",
    )
    require(summary["rerun"]["missing_including_shared"] == missing, "missing reruns")
    for label, count in zip(("original", "first replay", "rerun"), wins, strict=True):
        rates = endpoint(count, law, len(scenes))
        if label in summary:
            saved = summary[label]
            require(sum(count.values()) == saved["successes_including_shared"], "native successes")
            denominator = selection["unit_denominator"] * len(selection["groups"]) * len(scenes)
            require(saved["denominator"] == denominator, "deployed denominator")
            for method, weights_by_job in law.items():
                total = sum(w * count[j] for j, w in weights_by_job.items())
                require(
                    total * denominator / len(scenes) == saved["weighted_numerators"][method],
                    method + " weighted successes",
                )
            for key, rate in rates.items():
                target = (saved["success_percent"] if key in METHODS else saved)[key]
                require(abs(target - rate) < 1e-10, "weighted estimate")
        print(label, " ".join(f"{key}={value:.6f}" for key, value in rates.items()))


def package():
    """The standalone ZIP also covers its wrappers and comparison files."""
    if DATA == HERE.parent:
        return
    indexed = set()
    for line in (HERE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        require(name not in indexed, "duplicate file in manifest")
        indexed.add(name)
        file = (HERE / name).resolve()
        require(
            file.is_relative_to(HERE) and hashlib.sha256(file.read_bytes()).hexdigest() == expected,
            name,
        )
    expected = {"README.md", "PLAN.md", "verify_raw.py", "check_assessment.py", "reset_audit.py"}
    expected.update(
        p.relative_to(HERE).as_posix()
        for directory in ("inputs", "results", "inspection", "helpers")
        for p in (HERE / directory).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith(".")
    )
    require(expected == indexed, "archive manifest")


def main():
    package()
    reg = load("registration.json")
    alloc = load("allocation.json")
    selection = load("selection.json")
    source = load("replay/source.json")
    report = json.loads((DATA / "results/summary.json").read_bytes())
    require(
        (digest(reg), digest(alloc), digest(selection))
        == tuple(report[k] for k in ("registration", "allocation", "selection")),
        "study receipts",
    )
    require(
        digest(reg) == alloc["registration"] == selection["receipt"]["registration"], "registration"
    )
    require(
        selection["allocation_sha256"] == digest(alloc)
        and digest(selection) == source["selection"],
        "choices",
    )
    require(
        alloc["search"] == selection["receipt"]["search"] == source["stages"]["search"],
        "search seal",
    )
    require(selection["receipt"]["validation"] == source["stages"]["validation"], "validation seal")
    plan = reg["plan"]["groups"]
    scenes = reg["plan"]["panels"][TASK]
    require(
        tuple(len(scenes[s]) for s in STAGES) == (8, 20, 86)
        and len({i for s in STAGES for i in scenes[s]}) == 114,
        "nonoverlapping panel IDs",
    )
    leaders = candidates(plan, scenes["search"], alloc, source)
    scores = select(leaders, scenes["validation"], selection, source)
    law = weights(plan, scores, alloc, selection)
    print(
        "Reconstructed",
        len(leaders),
        "leaders,",
        len(scores),
        "selections and weights for three allocation strategies.",
    )
    assess(scenes["test"], selection, law, source)


if __name__ == "__main__":
    main()
