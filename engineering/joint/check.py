"""Recount the committed experiment with the Python standard library alone.

Run python3 joint/check.py to check the receipts, or add --raw to stream every
archived simulator record. This does not execute programs or send requests.
"""

import argparse
import csv
import json
import math
import tarfile
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
STAGES = ("propose", "search", "refine", "assessment")


def require(ok, label):
    if not ok:
        raise ValueError(f"Evidence check failed for {label}")


def digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def read(blob):
    item = json.loads(blob)
    require(item.pop("checksum") == digest(item), "JSON checksum")
    return item


def archive(stage, receipt, folder=HERE / "evidence"):
    manifest = read((folder / f"{stage}.json").read_bytes())
    require(
        manifest["receipt"] == digest(receipt) and manifest["stage"] == stage, "archive binding"
    )
    seen = set()
    for i, part in enumerate(manifest["parts"], 1):
        path = folder / f"{stage}-{i:03}.tar.xz"
        require(
            path.name == part["name"] and path.stat().st_size == part["compressed"] <= 45 * 2**20,
            "part size",
        )
        require(sha256(path.read_bytes()).hexdigest() == part["sha256"], path)
        chain = sha256()
        size = count = 0
        with tarfile.open(path, "r|xz") as stream:
            for entry in stream:
                name = entry.name
                require(
                    entry.isreg()
                    and 0 < entry.size <= 16 * 2**20
                    and name not in seen
                    and name.startswith(stage + "/")
                    and ".." not in name,
                    "unique record",
                )
                seen.add(name)
                size += entry.size
                count += 1
                require(count <= part["files"] and size <= part["bytes"], "part bounds")
                data = stream.extractfile(entry).read()
                chain.update(name.encode("ascii") + b"\0" + sha256(data).digest())
                yield name, data
        require(
            count == part["files"]
            and size == part["bytes"]
            and chain.hexdigest() == part["content_sha256"],
            "archive contents",
        )
    require(
        len(seen) == receipt["executions"] + len(receipt["calls"]) + len(receipt["layouts"]) + 1,
        "archive coverage",
    )


def outcome(r, scene):
    ep = r["episode"]
    steps = len(ep["actions"])
    require((ep["seed"], ep["task"], ep["limit"]) == (scene, "PegInsertionSide-v1", 100), "task")
    require(len(ep["state_hashes"]) == steps + 1 and len(r["tip"]) == steps <= 100, "trace")
    require(all(len(a) == 7 and all(-1 <= v <= 1 for v in a) for a in ep["actions"]), "command")
    radius = r["radius"]
    require(math.isfinite(radius) and radius > 0, "hole radius")
    hits = [
        k
        for k, (x, y, z) in enumerate(r["tip"], 1)
        if x >= -0.015 and max(abs(y), abs(z)) <= radius
    ]
    label = ep["outcome"]
    require(hits == ([steps] if label == "success" else []), "native insertion")
    if label == "truncated":
        require(steps == 100 and ep["truncated"], "time limit")
    mark = {
        "success": "W",
        "terminated": "-",
        "truncated": "-",
        "policy_error": "E",
        "invalid_action": "E",
        "policy_timeout": "E",
    }[label]
    return mark, steps


def records(
    stage,
    receipt,
    folder=HERE / "evidence",
    *,
    signatures=None,
    frames=None,
    prefixes=None,
    pickups=None,
    episodes=None,
    diagnostics=None,
):
    attempts = {}
    resets = {}
    starts = {}
    calls = set()
    spent = 0
    timed = False
    for name, raw in archive(stage, receipt, folder):
        if name.endswith(".bin"):
            require(sha256(raw[32:]).digest() == raw[:32], "frame digest")
            scene = int(Path(name).stem)
            require(name == f"{stage}/starts/{scene}.bin", "frame path")
            starts[scene] = (raw[32:96].decode(), sha256(raw[96:]).hexdigest())
            continue
        item = read(raw)
        if name == f"{stage}/timing.json":
            require(item == receipt["timing"] and not item["running"], "active time")
            timed = True
            continue
        if "/calls/" in name:
            tag = Path(name).stem
            captured = receipt["calls"][tag]
            identity = item["identity"]
            require(
                name == f"{stage}/calls/{tag}.json"
                and identity["tag"] == tag
                and identity["previous"] == receipt["previous"]
                and identity["stage"] == stage
                and captured["digest"] == digest(item)
                and item["status"] == captured["status"],
                "call",
            )
            if item["answer"] is not None:
                for key in ("model", "input_tokens", "output_tokens", "finish_reason", "seconds"):
                    require(item["answer"][key] == captured[key], "response use")
            calls.add(tag)
            continue
        bind = item["binding"]
        scene, program = bind["scene"], bind["policy"]
        require(
            bind["previous"] == receipt["previous"] and bind["stage"] == stage, "execution binding"
        )
        require(
            name == f"{stage}/raw/{scene}/{program.removeprefix('candidate:')}.json", "trial path"
        )
        result = item["result"]
        ep = result["episode"]
        require(
            result["policy"] == program and receipt["layouts"][str(scene)] == ep["layout_hash"],
            "layout",
        )
        physical = digest([result["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
        expected = (physical, ep["reset_sensor_hash"])
        require(resets.setdefault(scene, expected) == expected, "matched initial state")
        attempts[scene, program] = outcome(result, scene)
        if diagnostics is not None and program == diagnostics[0]:
            traces = result["contact"]
            require(len(traces) == len(ep["actions"]), "contact coverage")
            diagnostics[1][scene] = (
                set(ep["milestones"]),
                result["end"] is not None,
                [len(traces) >= 5 and all(c[i] > 1 for c in traces[-5:]) for i in (0, 1)],
            )
        if episodes is not None:
            episodes[scene, program] = digest(ep)
        if prefixes is not None:
            prefixes[scene, program] = digest([ep["actions"][:81], ep["state_hashes"][:82]])
        if pickups is not None:
            pickups[scene, program] = digest([ep["actions"][:46], ep["state_hashes"][:47]])
        if signatures is not None:
            signatures[scene, program] = digest(
                {k: v for k, v in ep.items() if k not in ("elapsed_s", "policy_s")}
            )
        spent += item["interruptions"]
    require(starts == resets and len(resets) == len(receipt["layouts"]), "all matched starts")
    require(calls == set(receipt["calls"]) and timed, "all metadata")
    require(
        len(attempts) == receipt["executions"]
        and spent == receipt["interruptions"]
        and sum(n for _, n in attempts.values()) == receipt["commands"]
        and sum(mark == "E" for mark, _ in attempts.values()) == receipt["errors"],
        "execution totals",
    )
    if frames is not None:
        frames.update(starts)
    return attempts


def best(entries, count):
    ranked = sorted(entries, key=lambda r: (-r["wins"], r["errors"], r["win_steps"], r["slot"]))
    distinct = {}
    for row in ranked:
        distinct.setdefault(row["policy"], row)
    result = list(distinct.values())[:count]
    require(len(result) == count, "distinct policies")
    return result


def same_policy(a, b):
    require(all(a[k] == b[k] for k in ("slot", "recipe", "policy")), "policy transfer")


def decision(entries, checked, choice):
    for a, b in zip(best(entries, len(checked)), checked, strict=True):
        same_policy(a, b)
    require(best(checked, 1) == [choice], "held-out choice")


def paired(pairs, expected):
    changes = []
    for a, b in pairs:
        changes.append(
            [
                int(x == "W") - int(y == "W")
                for x, y in zip(a["outcomes"], b["outcomes"], strict=True)
            ]
        )
    delta = [v for row in changes for v in row]
    require(
        expected["n"] == len(delta)
        and expected["gains"] == delta.count(1)
        and expected["losses"] == delta.count(-1)
        and expected["by_group"] == list(map(sum, changes))
        and expected["delta"] == sum(delta),
        "paired change",
    )


def check_stage(stage, plan, receipt, earlier, raw, frames=None, signatures=None):
    runs = records(stage, receipt, frames=frames, signatures=signatures) if raw else None
    used = set()
    assignments = 0

    def tally(row, scenes):
        nonlocal assignments
        assignments += len(scenes)
        require(
            row["starts"] == len(scenes) and 0 <= row["wins"] <= len(scenes) - row["errors"],
            "starts",
        )
        keys = [(s, row["policy"]) for s in scenes]
        used.update(keys)
        if runs is not None:
            results = [runs[k] for k in keys]
            marks = "".join(m for m, _ in results)
            require(
                marks.count("W") == row["wins"]
                and marks.count("E") == row["errors"]
                and sum(n for m, n in results if m == "W") == row["win_steps"],
                "recount",
            )
            if "outcomes" in row:
                require(row["outcomes"] == marks, "test order")
        if "outcomes" in row:
            marks = row["outcomes"]
            require(
                set(marks) <= set("-WE")
                and len(marks) == row["starts"]
                and marks.count("W") == row["wins"]
                and marks.count("E") == row["errors"],
                "test results",
            )

    data = receipt["data"]
    if stage == "propose":
        replies = [r for group in data["founders"] for r in group]
        require([r["tag"] for r in replies] == list(receipt["calls"]), "founder order")
    elif stage == "search":
        triples = zip(plan["groups"], data["groups"], earlier["propose"]["founders"], strict=True)
        for group, found, proposed in triples:
            require(group["seed"] == found["seed"], "search seed")
            paths = found["methods"]
            for method in plan["methods"]:
                path = paths[method]
                screen = path["screen"]
                require(
                    [r["slot"] for r in screen] == list(range(19)) and len(path["validate"]) == 3,
                    "search budget",
                )
                require(screen[0]["policy"] == plan["references"]["start"], "common start")
                for row in screen:
                    tally(row, group["screen"])
                for row in path["validate"]:
                    tally(row, group["validate"])
                decision(screen, path["validate"], path["choice"])
            for i, proposal in enumerate(proposed):
                a = paths["joint"]["screen"][1 + i * 3]
                b = paths["staged"]["screen"][3 + i * 3]
                require(
                    a["policy"] == b["policy"] and a["recipe"] == b["recipe"] == proposal["recipe"],
                    "shared proposal",
                )
    elif stage == "refine":
        tune, confirm = data["tune"], data["confirm"]
        require(len(tune) == 51 and len(confirm) == 10, "extra budget")
        for r in tune:
            tally(r, plan["tune"])
        for r in confirm:
            tally(r, plan["confirm"])
        prior = plan["references"]["incumbent_rescue"]
        require(tune[0]["policy"] == confirm[0]["policy"] == prior, "reference controller")
        for i, g in enumerate(earlier["search"]["groups"], 1):
            require(
                tune[i]["policy"] == g["methods"]["joint"]["choice"]["policy"], "joint shortlist"
            )
        decision([r for r in tune if r["policy"] != prior], confirm[1:], data["choice"])
    else:
        results, methods, summary = data["policies"], data["groups"], data["contrasts"]
        require(
            results["selected"]["policy"] == earlier["refine"]["choice"]["policy"], "locked choice"
        )
        for name, program in plan["references"].items():
            require(results[name]["policy"] == program, "reference")
        for name, r in results.items():
            tally(r, plan["assessment"])
            if name != "selected":
                paired([(results["selected"], r)], summary["selected_minus"][name])
        seeds = []
        for group in earlier["search"]["groups"]:
            seed = group["seed"]
            seeds.append(seed)
            for m in plan["methods"]:
                r = methods[f"{seed}/{m}"]
                require(group["methods"][m]["choice"]["policy"] == r["policy"], "tested program")
                tally(r, plan["assessment"][: plan["overlap"]])
        for method in plan["methods"][1:]:
            paired(
                [(methods[f"{s}/joint"], methods[f"{s}/{method}"]) for s in seeds],
                summary["joint_minus"][method],
            )
        interaction = sum(
            results[k]["wins"] * sign
            for k, sign in [
                ("selected", 1),
                ("no_refit", -1),
                ("start_grasp", -1),
                ("start_grasp_no_refit", 1),
            ]
        )
        require(summary["grasp_by_refit"]["delta"] == interaction, "interaction")
    require(len(used) == receipt["executions"] and assignments == receipt["assignments"], "budget")
    require({str(s) for s, _ in used} == set(receipt["layouts"]), "panel coverage")
    if runs is not None:
        require(set(runs) == used, "complete journal")


def follow(tree, features):
    for _ in range(2):
        if type(tree) is int:
            break
        j, threshold, left, right = tree
        require(type(j) is int and 0 <= j < 8 and type(threshold) is int, "tree split")
        tree = left if features[j] <= threshold else right
    require(type(tree) is int and 0 <= tree < 10, "tree leaf")
    return tree


def route_check(earlier, layouts, primary_frames, raw, calibration=None, episodes=None):
    folder = HERE / "route"
    archive_dir = folder / "evidence"
    lock = read((folder / "registration.json").read_bytes())
    for name, value in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == value, name)
    prior = read((HERE / "refine.json").read_bytes())
    main_test = read((HERE / "assessment.json").read_bytes())
    training = read((folder / "selection.json").read_bytes())
    test = read((folder / "assessment.json").read_bytes())
    require(
        lock["refinement"] == digest(prior)
        and training["previous"] == digest(lock)
        and test["previous"] == digest([digest(training), digest(main_test)]),
        "routing order",
    )
    require(
        (training["assignments"], test["assignments"]) == (2560, 1536)
        and not training["calls"]
        and not test["calls"],
        "additional budget",
    )
    require(
        len(set(training["layouts"].values())) == 256
        and layouts.isdisjoint(training["layouts"].values())
        and test["layouts"] == main_test["layouts"],
        "extra calibration and shared test",
    )
    data = training["data"]
    selection = data["selection"]
    library = [r["policy"] for r in earlier["refine"]["confirm"]]
    require(
        library == [r["policy"] for r in lock["library"]] == [r["policy"] for r in data["programs"]]
        and len(set(library)) == 10,
        "confirmation library",
    )
    seeds = lock["plan"]["groups"][0]["screen"]
    train_runs = (
        records("search", training, archive_dir, signatures=calibration, episodes=episodes)
        if raw
        else {}
    )
    for program, results in zip(library, data["programs"], strict=True):
        require(
            len(results["outcomes"]) == len(seeds) == 256
            and results["outcomes"].count("W") == results["wins"]
            and results["outcomes"].count("E") == results["errors"],
            "calibration results",
        )
        if raw:
            scores = [train_runs[s, program] for s in seeds]
            require(
                "".join(m for m, n in scores) == results["outcomes"]
                and sum(n for m, n in scores if m == "W") == results["win_steps"],
                "calibration recount",
            )
    require(len(train_runs) == (2560 if raw else 0), "training coverage")

    def score(i):
        r = data["programs"][i]
        return -r["wins"], r["errors"], r["win_steps"], i

    require(selection["fixed"] == min(range(10), key=score), "best constant")
    for item in selection["candidates"]:
        for split in ("held", "fit"):
            labels = [
                follow(item["tree"] if split == "fit" else item["folds"][i % 4], x)
                for i, x in enumerate(data["features"])
            ]
            result = "".join(data["programs"][j]["outcomes"][i] for i, j in enumerate(labels))
            require(
                len(result) == 256
                and result.count("W") == item[split]["wins"]
                and result.count("E") == item[split]["errors"],
                "fitted and cross-validated outcomes",
            )
            if raw:
                require(
                    sum(
                        train_runs[s, library[j]][1]
                        for i, (s, j) in enumerate(zip(seeds, labels, strict=True))
                        if result[i] == "W"
                    )
                    == item[split]["win_steps"],
                    "winning commands",
                )

    def rank(row):
        t = row["held"]
        return -t["wins"], t["errors"], t["win_steps"], row["depth"]

    best_rule = min(selection["candidates"][1:], key=rank)
    require(
        (selection["tree"], selection["depth"]) == (best_rule["tree"], best_rule["depth"]),
        "chosen depth",
    )
    measured = test["data"]
    labels = [follow(selection["tree"], x) for x in measured["features"]]
    require(labels == measured["routed"] and len(labels) == 512, "all decisions")
    fixed = measured["fixed"]
    adaptive = measured["adaptive"]
    require(
        fixed["policy"] == data["reference"] == library[selection["fixed"]]
        and adaptive["policy"] == data["adaptive"],
        "frozen controllers",
    )
    for k, r in (
        ("fixed", fixed),
        ("prior", earlier["assessment"]["policies"]["incumbent"]),
        ("challenger", earlier["assessment"]["policies"]["selected"]),
    ):
        paired([(adaptive, r)], measured["comparisons"][k])
    if raw:
        hashes, frames = {}, {}
        attempts = records("assessment", test, archive_dir, signatures=hashes, frames=frames)
        require(frames == primary_frames, "identical main and routing reset bytes")
        mismatched = []
        used = set()
        direct = []
        for i, s in enumerate(lock["plan"]["assessment"]):
            leaf = library[labels[i]]
            for r in (adaptive, fixed):
                key = s, r["policy"]
                used.add(key)
                require(attempts[key][0] == r["outcomes"][i], "selector test")
            used.add((s, leaf))
            direct.append(attempts[s, leaf][0])
            if hashes[s, leaf] != hashes[s, adaptive["policy"]]:
                mismatched.append(s)
        require(
            used == set(attempts)
            and mismatched == measured["mismatched"]
            and direct.count("W") == measured["direct_wins"]
            and direct.count("E") == measured["direct_errors"],
            "direct strategy replay",
        )
    print(
        f"conditional choice · {adaptive['wins']}/512 · fixed {fixed['wins']}/512 · {len(measured['mismatched'])} mismatches"
    )


def aperture_tallies(groups, attempts):
    """Recount search trials and conditional controls, charging cached attempts."""
    used = set()
    assigned = 0
    for scenes, rows in groups:
        for r in rows:
            marks = r["outcomes"]
            require(
                len(marks) == len(scenes) == r["starts"]
                and set(marks) <= set("-WE")
                and marks.count("W") == r["wins"]
                and marks.count("E") == r["errors"],
                "aperture totals",
            )
            assigned += len(marks)
            if attempts is not None:
                keys = [(s, r["policy"]) for s in scenes]
                used.update(keys)
                require(
                    "".join(attempts[k][0] for k in keys) == marks
                    and sum(attempts[k][1] for k in keys if attempts[k][0] == "W")
                    == r["win_steps"],
                    "aperture replay",
                )
    if attempts is not None:
        require(used == set(attempts), "aperture coverage")
    return assigned


def aperture_check(primary_frames, dev_frames, parent_hashes, raw, pickups=None):
    folder = HERE / "aperture"
    lock = read((folder / "registration.json").read_bytes())
    for name, value in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == value, name)
    training = read((folder / "selection.json").read_bytes())
    test = read((folder / "assessment.json").read_bytes())
    primary = read((HERE / "assessment.json").read_bytes())
    report = read((folder / "results/summary.json").read_bytes())
    require(
        lock["refinement"] == primary["previous"]
        and training["previous"] == digest(lock) == report["registration"]
        and test["previous"] == digest([digest(training), digest(primary)])
        and report["assessment"] == digest(test)
        and report["training"] == digest(training)
        and report["primary"] == digest(primary),
        "aperture order",
    )
    panel = lock["plan"]["groups"][0]
    scenes = lock["plan"]["assessment"]
    chosen, data = training["data"], test["data"]
    eligible = data["eligible"]
    require(
        not training["calls"]
        and not test["calls"]
        and len(panel["screen"]) == 16
        and len(panel["validate"]) == 25
        and set(map(str, panel["screen"] + panel["validate"]))
        == set(lock["cases"])
        == set(training["layouts"])
        and len(lock["cases"]) == 41
        and test["layouts"] == primary["layouts"]
        and scenes == read((HERE / "registration.json").read_bytes())["plan"]["assessment"]
        and [s for s in scenes if s in eligible] == eligible,
        "aperture panels",
    )
    for stage in ("search", "refine"):
        previous = read((HERE / (stage + ".json")).read_bytes())
        for s, case in lock["cases"].items():
            require(case["stage"] in ("search", "refine"), "opening source")
            if case["stage"] == stage:
                require(training["layouts"][s] == previous["layouts"][s], "same development layout")
    screen, checked = chosen["screen"], chosen["validate"]
    require(
        [r["slot"] for r in screen] == list(range(24))
        and [r["fit"]["rule"] for r in screen[:2]] == [0, 1]
        and len({r["policy"] for r in screen}) == 24
        and len(checked) == 6
        and best(checked, 1) == [chosen["choice"]]
        and report["choice"] == chosen["choice"]
        and chosen["choice"]["policy"] == chosen["patched"]["selected"],
        "aperture ranking",
    )
    for a, b in zip(screen[:2] + best(screen[2:], 4), checked, strict=True):
        require(all(a[k] == b[k] for k in ("fit", "policy", "slot", "parent")), "aperture finalist")
    controls, programs = data["controls"], data["policies"]
    base = primary["data"]["policies"]
    require(
        set(programs) == {"selected", "incumbent"}
        and set(controls) == ({"retry", "center"} if eligible else set())
        and report["controls"] == controls
        and report["eligible"] == len(eligible)
        and report["paired"] == data["paired"]
        and report["against_prior"] == data["against_prior"],
        "aperture tables",
    )
    for i, k in enumerate(("retry", "center")):
        if eligible:
            require(controls[k]["policy"] == screen[i]["policy"], "fixed opening policies")
    train_runs = test_runs = None
    hashes = {}
    if raw:
        archive_dir = folder / "evidence"
        dev, frames = {}, {}
        train_runs = records("search", training, archive_dir, frames=dev)
        test_runs = records(
            "assessment", test, archive_dir, signatures=hashes, frames=frames, pickups=pickups
        )
        require(frames == primary_frames, "identical opening test frames")
        for s, case in lock["cases"].items():
            require(
                dev[int(s)] == dev_frames[int(s)] == tuple(case["reset"]),
                "identical development frames",
            )
    a = aperture_tallies([(panel["screen"], screen), (panel["validate"], checked)], train_runs)
    b = aperture_tallies([(scenes, programs.values()), (eligible, controls.values())], test_runs)
    require(
        training["assignments"] == a == 534
        and test["assignments"] == b == 1024 + 2 * len(eligible),
        "aperture attempts",
    )
    for k, item in programs.items():
        prior = base[k]
        require(
            item["policy"] == chosen["patched"][k] and prior["policy"] == lock["bases"][k],
            "opening parents",
        )
        paired([(item, prior)], data["paired"][k])
        row = report["outcomes"][k]
        require(
            prior["wins"] == row["original"]
            and item["wins"] == row["repaired"]
            and row["eligible_original"]
            == sum(prior["outcomes"][j] == "W" for j, s in enumerate(scenes) if s in eligible)
            and row["eligible_repaired"]
            == sum(item["outcomes"][j] == "W" for j, s in enumerate(scenes) if s in eligible),
            "opening scores",
        )
        if raw:
            mismatches = sum(
                hashes[s, item["policy"]] != parent_hashes[s, prior["policy"]]
                for s in scenes
                if s not in eligible
            )
            require(mismatches == row["outside_mismatches"], "untouched trajectories")
        print(
            f"opening repair · {k} · {prior['wins']} to {item['wins']}/512 · {len(eligible)} eligible"
        )
    paired([(programs["selected"], base["incumbent"])], data["against_prior"])
    subset = {
        "outcomes": "".join(
            programs["selected"]["outcomes"][i] for i, s in enumerate(scenes) if s in eligible
        )
    }
    require(set(report["conditional"]) == set(controls), "conditional comparisons")
    for k, item in controls.items():
        paired([(subset, item)], report["conditional"][k])


def timing_cases(calibration, starts, source):
    """Rebuild the development pairing from measured lengths, widths and outcomes."""
    data = calibration["data"]
    (result,) = [row for row in data["programs"] if row["policy"] == source]
    sizes = dict(zip(starts, data["features"], strict=True))
    flags = dict(zip(starts, result["outcomes"], strict=True))
    pool = [s for s in starts if flags[s] == "W" and sizes[s][0]]
    pairs = []
    for s in starts:
        if not sizes[s][0] or flags[s] != "-":
            continue
        x, y = sizes[s][:2]
        closest = min(
            pool,
            key=lambda k, x=x, y=y: (sizes[k][0] - x) ** 2 + (3 * (sizes[k][1] - y)) ** 2,
        )
        pairs.extend([s, closest])
        pool.remove(closest)
    return pairs


def timing_choice(screen, validation, picked, preferred):
    fixed = ["parent", "wait", "feedback"]
    require(
        [r["slot"] for r in screen] == list(range(36))
        and [r["origin"] for r in screen[:3]] == fixed
        and screen[0]["outcomes"] == "-W" * 24,
        "timing controls",
    )
    for r in screen[3:]:
        if r["slot"] < 18:
            require(r["origin"] == "sample" and r["parent"] is None, "initial timing draws")
        else:
            require(
                r["origin"] == "mutate"
                and r["parent"] in {v["slot"] for v in best(screen[2 : r["slot"]], 4)},
                "timing parents",
            )
            parent = screen[r["parent"]]["pace"]
            require(sum(r["pace"][key] != parent[key] for key in parent) == 2, "two timing changes")
        require(r["pace"]["wait"] + r["pace"]["ramp"] <= 19, "timing budget")
    for a, b in zip(screen[:3] + best(screen[3:], 4), validation, strict=True):
        require(
            all(a[k] == b[k] for k in ("slot", "parent", "policy", "pace", "origin")),
            "timing finalists",
        )
    require(
        best(validation, 1) == [picked["preferred"]]
        and best(validation[3:], 1) == [picked["learned"]],
        "timing choices",
    )
    name = picked["preferred"]["origin"]
    require(preferred == (name if name in fixed else "learned"), "timing deployment")


def check_offsets(observed, lock, panel, policy, seeds, outcomes, episodes):
    """Bind the camera replay to its parent, including the complete episode in raw mode."""
    require(
        observed["registration"] == digest(lock)
        and observed["panel"] == digest(panel)
        and observed["policy"] == policy
        and [row["seed"] for row in observed["rows"]] == seeds,
        "timing replay order",
    )
    for row, mark in zip(observed["rows"], outcomes, strict=True):
        require(row["success"] == int(mark == "W"), "timing replay outcome")
        if episodes is not None:
            require(row["episode"] == episodes[row["seed"], policy], "timing replay episode")
        v = row["error_mm"]
        if v is not None:
            require(
                row["target"] and len(v) == 2 and all(math.isfinite(x) for x in v),
                "two finite offsets",
            )
        require(row["lag_mm"] == (max(map(abs, v)) if v is not None else None), "tip offset")


def check_decisions(log, observations, selection, policies, attempts=None, episodes=None):
    """Reconstruct when a timed action was due, when each fit was due, and when to drive."""
    spec = selection["choice"]["learned"]["pace"]
    program = policies["learned"]["policy"]
    chosen = [
        (i, row)
        for i, row in enumerate(observations["rows"])
        if row["lag_mm"] is not None and row["lag_mm"] >= spec["trigger"]
    ]
    require(
        log["parent"] == digest(observations)
        and log["policy"] == program
        and [row["seed"] for row in log["rows"]] == [row["seed"] for _, row in chosen],
        "timing activations",
    )
    for (i, parent), row in zip(chosen, log["rows"], strict=True):
        readings = row["readings"]
        require(
            row["success"] == int(policies["learned"]["outcomes"][i] == "W")
            and row["before_mm"] == parent["error_mm"]
            and 1 <= len(readings) <= row["commands_checked"] <= 19,
            "replayed push",
        )
        if attempts is not None:
            key = row["seed"], program
            require(
                row["episode"] == episodes[key]
                and row["commands_checked"] == attempts[key][1] - 81,
                "replayed timing commands",
            )
        drive = None
        for tick, estimate in enumerate(readings):
            fit_due = (tick == 0 and spec["looks"] > 0) or (
                spec["looks"] == 2 and tick == spec["wait"] // 2
            )
            errors = estimate["error_mm"]
            require(
                drive is None
                and estimate["command"] == 82 + tick
                and (type(estimate["fit"]) is bool if fit_due else estimate["fit"] is None)
                and len(errors) == 2
                and all(math.isfinite(x) for x in errors),
                "alignment readings",
            )
            if tick >= spec["wait"] or max(map(abs, errors)) <= spec["tolerance10"] / 10:
                drive = estimate["command"]
        require(
            row["drive"] == drive
            and (drive is not None or len(readings) == row["commands_checked"]),
            "first push command",
        )


def alignment_counts(readings, policies):
    """Recount the exploratory error groups, keeping missing readings in the test."""
    labels = ("Under 3 mm", "3 to <12 mm", "12 to <20 mm", "20 mm or more", "Unavailable")
    keys = ("parent", "wait", "feedback", "learned")
    counts = [dict.fromkeys(("layouts", *keys, "gains", "losses"), 0) for _ in labels]
    for i, row in enumerate(readings):
        value = row["lag_mm"]
        which = 4 if value is None else sum(value >= edge for edge in (3, 12, 20))
        group = counts[which]
        wins = {k: policies[k]["outcomes"][i] == "W" for k in keys}
        group["layouts"] += 1
        group["gains"] += wins["learned"] and not wins["parent"]
        group["losses"] += wins["parent"] and not wins["learned"]
        for key in keys:
            group[key] += wins[key]
    return [dict(band=k, **r) for k, r in zip(labels, counts, strict=True) if r["layouts"]]


def check_residual(observations, decisions, policies, diagnostics, expected):
    """Recount the remaining misses by observed milestone, without assigning a cause."""
    active = {r["seed"] for r in decisions["rows"]}
    counts = dict.fromkeys(("fault", "no_grasp", "no_lift", "no_entry", "short", "missing"), 0)
    remaining = dict.fromkeys(
        (
            "misses",
            "all_failed",
            "learned_camera_last5",
            "learned_peg_last5",
            "activated",
            "recovery",
        ),
        0,
    )
    for j, row in enumerate(observations["rows"]):
        flags, recovery, contact = diagnostics[row["seed"]]
        remaining["recovery"] += recovery
        mark = policies["learned"]["outcomes"][j]
        if mark == "W":
            continue
        remaining["misses"] += 1
        remaining["all_failed"] += all(p["outcomes"][j] != "W" for p in policies.values())
        remaining["activated"] += row["seed"] in active
        remaining["learned_camera_last5"] += contact[0]
        remaining["learned_peg_last5"] += contact[1]
        if mark == "E":
            name = "fault"
        elif "entered" in flags:
            name = "short"
        elif "lifted" in flags:
            name = "no_entry" if row["target"] else "missing"
        else:
            name = "no_lift" if "grasped" in flags else "no_grasp"
        counts[name] += 1
    require({**remaining, "groups": counts} == expected, "remaining timing failures")


def pace_check(layouts, raw, signatures=None, episodes=None, pickups=None, frames=None):
    folder = HERE / "pace"
    lock = read((folder / "registration.json").read_bytes())
    for name, value in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == value, name)
    original = read((HERE / "assessment.json").read_bytes())
    route = read((HERE / "route/registration.json").read_bytes())
    calibration = read((HERE / "route/selection.json").read_bytes())
    repair = read((HERE / "aperture/selection.json").read_bytes())
    training = read((folder / "selection.json").read_bytes())
    test = read((folder / "assessment.json").read_bytes())
    report = read((folder / "results/summary.json").read_bytes())
    development = read((folder / "development.json").read_bytes())
    observations = read((folder / "observations.json").read_bytes())
    require(
        lock["calibration"] == digest(calibration)
        and lock["repair"] == digest(repair)
        and calibration["previous"] == digest(route)
        and training["previous"] == digest([digest(lock), digest(original)])
        and test["previous"] == digest(training) == report["selection"]
        and digest(test) == report["assessment"]
        and digest(development) == report["development"]
        and digest(observations) == report["observations"]
        and digest(lock) == report["registration"],
        "timing order",
    )
    panel = lock["plan"]["groups"][0]
    old, valid, fresh = panel["screen"], panel["validate"], lock["plan"]["assessment"]
    prior = route["plan"]["groups"][0]["screen"]
    codes = lock["programs"]
    require(
        codes["challenger"] == original["data"]["policies"]["selected"]["policy"]
        and codes["prior"] == original["data"]["policies"]["incumbent"]["policy"]
        and codes["parent"] == repair["data"]["patched"]["selected"]
        and codes["repaired_prior"] == repair["data"]["patched"]["incumbent"]
        and old == timing_cases(calibration, prior, codes["challenger"]),
        "matched development cases",
    )
    ids = {int(s): h for r in [training, test] for s, h in r["layouts"].items()}
    new_layouts = {ids[s] for s in valid + fresh}
    require(
        (len(old), len(valid), len(fresh)) == (48, 192, 1024)
        and len(set(old + valid + fresh)) == 1264
        and set(training["layouts"]) == set(map(str, old + valid))
        and set(test["layouts"]) == set(map(str, fresh))
        and len(new_layouts) == 1216
        and new_layouts.isdisjoint(layouts)
        and new_layouts.isdisjoint(calibration["layouts"].values())
        and all(ids[s] == calibration["layouts"][str(s)] for s in old),
        "timing panels",
    )
    fit, data = training["data"], test["data"]
    screen, validation, preferred = fit["screen"], fit["validate"], fit["preferred"]
    timing_choice(screen, validation, fit["choice"], preferred)
    policies = data["policies"]
    require(
        {k: v["policy"] for k, v in policies.items()}
        == fit["programs"]
        == {**codes, "learned": fit["choice"]["learned"]["policy"]}
        and all(codes[r["origin"]] == r["policy"] for r in screen[:3])
        and preferred == data["preferred"] == report["preferred"]
        and data["comparisons"] == report["comparisons"]
        and {"learned/parent", "learned/wait", "learned/feedback"} <= set(data["comparisons"]),
        "timing test identities",
    )
    train_runs = test_runs = None
    if raw:
        if signatures is None:
            signatures, episodes = {}, {}
            records(
                "search",
                calibration,
                HERE / "route/evidence",
                signatures=signatures,
                episodes=episodes,
            )
        require(episodes is not None, "timing replay hashes")
        hashes, prefixes, diagnostics = {}, {}, {}
        train_runs = records("search", training, folder / "evidence", signatures=hashes)
        test_runs = records(
            "assessment",
            test,
            folder / "evidence",
            prefixes=prefixes,
            episodes=episodes,
            pickups=pickups,
            frames=frames,
            diagnostics=(policies["learned"]["policy"], diagnostics),
        )
        require(
            all(hashes[s, codes["parent"]] == signatures[s, codes["challenger"]] for s in old),
            "replicated timing cases",
        )
        for key in ("learned", "wait", "feedback"):
            misses = sum(
                prefixes[s, codes["parent"]] != prefixes[s, policies[key]["policy"]] for s in fresh
            )
            require(misses == report["outcomes"][key]["prefix_mismatches"], "timing prefixes")
    check_offsets(
        development, lock, calibration, codes["challenger"], old, screen[0]["outcomes"], episodes
    )
    check_offsets(
        observations, lock, test, codes["parent"], fresh, policies["parent"]["outcomes"], episodes
    )
    decisions = read((folder / "decisions.json").read_bytes())
    require(report["decisions"] == digest(decisions), "decision table binding")
    check_decisions(decisions, observations, fit, policies, test_runs, episodes)
    if raw:
        check_residual(observations, decisions, policies, diagnostics, report["residual"])
    require(
        alignment_counts(observations["rows"], policies) == report["alignment"], "timing groups"
    )
    require(
        not training["calls"]
        and not test["calls"]
        and aperture_tallies([(old, screen), (valid, validation)], train_runs)
        == training["assignments"]
        == 3072
        and aperture_tallies([(fresh, policies.values())], test_runs)
        == test["assignments"]
        == 7168,
        "timing costs",
    )
    for k, row in policies.items():
        require(row["wins"] == report["outcomes"][k]["wins"], "timing wins")
        print(f"timing · {k} · {row['wins']}/1024")
    for key, delta in data["comparisons"].items():
        a, b = key.split("/")
        paired([(policies[a], policies[b])], delta)


def schedule_check(raw, parent_frames=None, parent_pickups=None):
    """Recount the ancillary comparison using both previously checked parent panels."""
    root = HERE / "aperture"
    folder = root / "schedule"
    lock = read((folder / "registration.json").read_bytes())
    for name, value in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == value, name)
    training = read((root / "selection.json").read_bytes())
    original = read((root / "assessment.json").read_bytes())
    timing = read((HERE / "pace/registration.json").read_bytes())
    fresh = read((HERE / "pace/assessment.json").read_bytes())
    test = read((folder / "assessment.json").read_bytes())
    selection = training["data"]
    repeated, first = selection["screen"][2], selection["screen"][5]
    require(
        lock["opening_selection"] == digest(training)
        and lock["timing_design"] == digest(timing)
        and lock["original_test"] == digest(original)
        and test["previous"] == digest([digest(lock), digest(fresh)])
        and lock["first"] == first["policy"]
        and lock["repeated"] == repeated["policy"] == selection["choice"]["policy"]
        and repeated["fit"]["window"] == 2
        and first["fit"] == (repeated["fit"] | {"window": 0}),
        "image schedule comparison",
    )
    cases, panels = test["data"]["cases"], test["data"]["panels"]
    require(
        set(cases) == set(panels) == {"original", "independent"}
        and list(map(int, cases["original"])) == original["data"]["eligible"],
        "image schedule panels",
    )
    starts, prefixes = {}, {}
    attempts = None
    if raw:
        attempts = records("assessment", test, folder / "evidence", frames=starts, pickups=prefixes)
    groups = []
    initial = read((root / "registration.json").read_bytes())["plan"]["assessment"]
    for key, seeds, prior, name in (
        ("original", initial, original, "selected"),
        ("independent", timing["plan"]["assessment"], fresh, "parent"),
    ):
        row = panels[key]
        subset = [s for s in seeds if str(s) in cases[key]]
        require(subset == list(map(int, cases[key])), "diagnostic order")
        if not subset:
            require(row is None, "no eligible start")
            continue
        a, b = row["multi"], row["single"]
        policy = prior["data"]["policies"][name]
        require(
            b["policy"] == lock["first"]
            and a["policy"] == policy["policy"] == lock["repeated"]
            and row["layout"] == [seeds.index(s) + 1 for s in subset]
            and len(row["first_aim_mm"]) == len(subset)
            and a["outcomes"] == "".join(policy["outcomes"][seeds.index(s)] for s in subset)
            and all(test["layouts"][str(s)] == prior["layouts"][str(s)] for s in subset),
            "matched programs and subset",
        )
        paired([(a, b)], row["paired"])
        aperture_tallies([(subset, [a])], None)
        groups.append((subset, [b]))
        if raw:
            changes = []
            for s in subset:
                case = cases[key][str(s)]
                require(
                    starts[s] == parent_frames[s] == tuple(case["reset"])
                    and case["prefix"] == parent_pickups[s, a["policy"]],
                    "matched original camera frame and pickup",
                )
                if prefixes[s, b["policy"]] != case["prefix"]:
                    changes.append(s)
            require(changes == row["pickup_mismatches"], "first 46 commands and states")
        print(f"opening · {key} · first image {b['wins']}, repeated {a['wins']} of {len(subset)}")
    require(
        not test["calls"]
        and aperture_tallies(groups, attempts)
        == test["assignments"]
        == test["executions"]
        == len(test["layouts"]),
        "schedule trials",
    )


def grip_pairs(starts, features, scores):
    good = [i for i, c in enumerate(scores) if c == "W"]
    result = []
    for i, c in enumerate(scores):
        if not good or len(result) == 80:
            break
        if c != "-":
            continue
        v, r = features[i]
        _, nearest = min(
            ((v - features[j][0]) ** 2 + 4 * (r - features[j][1]) ** 2, j) for j in good
        )
        result.extend((starts[i], starts[nearest]))
        good.remove(nearest)
    return result


def grip_library(screen, features):
    """Reconstruct the two generalists, two specialists and two coverage choices."""
    keep = [0]
    for step in range(6):
        group = []
        if step in (2, 3):
            values = [x[step - 2] for x in features]
            group = sorted(range(len(values)), key=lambda i, a=values: (-a[i], i))
            group = group[: math.ceil(len(values) / 4)]
        if step >= 4:
            group = [
                i
                for i in range(len(features))
                if not any(screen[k]["outcomes"][i] == "W" for k in keep)
            ]
        ranking = []
        for j, r in enumerate(screen):
            if j in keep:
                continue
            marks = [r["outcomes"][i] for i in group]
            ranking.append(
                (-marks.count("W"), marks.count("E"), -r["wins"], r["errors"], r["win_steps"], j)
            )
        keep.append(min(ranking)[-1])
    return keep


def grip_fit(features, rows):
    """Independent exhaustive fit using Python integer bitsets of wins and faults."""

    def bits(flags):
        return sum(1 << i for i, flag in enumerate(flags) if flag)

    n = len(features)
    full = (1 << n) - 1
    wins = {r["slot"]: bits(c == "W" for c in r["outcomes"]) for r in rows}
    errors = {r["slot"]: bits(c == "E" for c in r["outcomes"]) for r in rows}
    branches = []
    for k, unit in enumerate((10, 5)):
        for t in range(0, max(x[k] for x in features), unit):
            high = bits(x[k] > t for x in features)
            if 4 <= high.bit_count() <= n - 4:
                branches.append((k, t, high))

    def best_edit(mask):
        return min(
            (-(v & mask).bit_count(), (errors[s] & mask).bit_count(), s)
            for s, v in wins.items()
            if s
        )

    def default(mask):
        return (-(wins[0] & mask).bit_count(), (errors[0] & mask).bit_count())

    single, double = [], []
    for k, t, a in branches:
        w, e, s = best_edit(a)
        first = [k, t, s]
        base_w, base_e = default(full ^ a)
        single.append((w + base_w, e + base_e, a.bit_count(), [first]))
        for j, u, b in branches:
            remaining = full ^ (a | b)
            second = b & ~a
            if j == k or min(remaining.bit_count(), second.bit_count()) < 4:
                continue
            w2, e2, s2 = best_edit(second)
            base_w, base_e = default(remaining)
            double.append(
                (w + w2 + base_w, e + e2 + base_e, (a | b).bit_count(), [first, [j, u, s2]])
            )
    return {
        "parent": {"default": 0, "tests": []},
        "fixed": {"default": best(rows, 1)[0]["slot"], "tests": []},
        "single": {"default": 0, "tests": min(single)[-1]},
        "double": {"default": 0, "tests": min(double)[-1]},
    }


def grip_attempts(receipt, groups, attempts, extra=()):
    planned = set(extra)
    for row, scenes in groups:
        keys = [(s, row["policy"]) for s in scenes]
        planned.update(keys)
        marks = row["outcomes"]
        require(
            set(marks) <= set("WE-")
            and len(marks) == len(keys) == row["starts"]
            and marks.count("W") == row["wins"]
            and marks.count("E") == row["errors"],
            "pickup indicators",
        )
        if attempts is not None:
            require(
                "".join(attempts[k][0] for k in keys) == marks
                and sum(attempts[k][1] for k in keys if attempts[k][0] == "W") == row["win_steps"],
                "pickup execution scores",
            )
    require(
        len(planned) == receipt["executions"] and (attempts is None or planned == set(attempts)),
        "distinct pickup executions",
    )


def field_contrast(full, restored, indices, expected):
    """Recount a whole activated panel, or one first-match branch."""
    if not indices:
        require(expected is None, "empty pickup branch")
        return
    pair = [{"outcomes": "".join(r["outcomes"][i] for i in indices)} for r in (full, restored)]
    require(
        pair[0]["outcomes"].count("W") == expected["full"]
        and pair[1]["outcomes"].count("W") == expected["restored"],
        "pickup field counts",
    )
    paired([pair], expected)


def field_check(folder, lock, training, assessment, raw=False, frames=None, signatures=None):
    """Independently match the four diagnostics to the two-threshold test."""
    plan = read((folder / "registration.json").read_bytes())
    for name, value in plan["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == value, name)
    test = read((folder / "assessment.json").read_bytes())
    original = {"rear_mm": 58, "height10": 8, "rise_mm": 100, "ramp": 1}
    require(
        plan["pickup_design"] == digest(lock)
        and plan["mode"] == "double"
        and plan["original"] == original
        and plan["order_seed"] == 2026122053
        and test["previous"] == digest([digest(plan), digest(assessment)])
        and test["stage"] == "assessment"
        and not test["calls"],
        "pickup field registration",
    )
    data = test["data"]
    chosen = training["data"]
    policy = assessment["data"]["policies"]["double"]
    cases = []
    for i, (s, x) in enumerate(
        zip(lock["plan"]["assessment"], assessment["data"]["features"], strict=True), 1
    ):
        for k, cut, slot in chosen["rules"]["double"]["tests"]:
            if x[k] > cut:
                cases.append([i, s, ["volume", "reach"][k], slot])
                break
    scenes = [s for _, s, *_ in cases]
    marks = "".join(policy["outcomes"][i - 1] for i, *_ in cases)
    require(
        cases == data["cases"]
        and len(data["reference"]) == len(cases)
        and test["layouts"] == {str(s): assessment["layouts"][str(s)] for s in scenes}
        and test["assignments"] == 4 * len(scenes)
        and set(data["results"]) == (set(original) if scenes else set())
        and data["full"]
        == {
            "outcomes": marks,
            "starts": len(scenes),
            "wins": marks.count("W"),
            "errors": marks.count("E"),
            "policy": policy["policy"],
        },
        "all edited pickups in panel order",
    )
    stamps, starts = {}, {}
    attempts = None
    if raw:
        attempts = records(
            "assessment", test, folder / "evidence", frames=starts, signatures=stamps
        )
        for s, ref in zip(scenes, data["reference"], strict=True):
            require(
                starts[s] == frames[s] == tuple(ref["reset"])
                and ref["signature"] == signatures[s, policy["policy"]],
                "pickup field reference",
            )
    grip_attempts(test, [(r["score"], scenes) for r in data["results"].values()], attempts)
    for field, row in data["results"].items():
        unchanged = [
            (i, s)
            for i, s, _, slot in cases
            if chosen["screen"][slot]["grasp"][field] == original[field]
        ]
        restored = row["score"]
        require(
            row["changed"] == len(cases) - len(unchanged)
            and set(row["branches"]) == {"volume", "reach"}
            and set(row["unchanged_mismatches"]) <= {i for i, _ in unchanged},
            "restored field coverage",
        )
        if raw:
            require(
                row["unchanged_mismatches"]
                == [
                    i
                    for i, s in unchanged
                    if stamps[s, restored["policy"]] != signatures[s, policy["policy"]]
                ],
                "unchanged pickup mechanics",
            )
        field_contrast(data["full"], restored, range(len(scenes)), row["paired"])
        for branch, result in row["branches"].items():
            idx = [j for j, c in enumerate(cases) if c[2] == branch]
            field_contrast(data["full"], restored, idx, result)
        print(f"pickup · restore {field} · {restored['wins']}/{len(scenes)}")
    return test


def check_grip_by_lift(record, original, table):
    """Recount the exploratory comparison directly from all four outcome strings."""
    data = record["data"]
    a = {"outcomes": "".join(original["outcomes"][i - 1] for i, *_ in data["cases"])}
    b = data["results"]["rear_mm"]["score"]
    c = data["results"]["rise_mm"]["score"]
    d = data["full"]
    scores = [r["outcomes"] for r in (a, b, c, d)]
    baseline, lift, offset, both = [r.count("W") for r in scores]
    require(
        table["n"] == len(data["cases"])
        and table["wins"] == [[baseline, lift], [offset, both]]
        and table["patterns"] == dict(Counter("".join(row) for row in zip(*scores, strict=True)))
        and table["interaction"]["delta"] == (both - lift) - (offset - baseline),
        "pickup offset and lift table",
    )
    paired([(c, a)], table["offset_at_original_lift"])
    paired([(b, a)], table["lift_at_original_offset"])


def check_regions(data, recorded):
    """Recount gains and losses by first match, including ties and the default."""
    matrix = {r["slot"]: r["outcomes"] for r in data["calibration"]}
    counts = {}
    for i, x in enumerate(data["features"]):
        chosen = next(
            (
                (["volume", "reach"][k], s)
                for k, cut, s in data["rules"]["double"]["tests"]
                if x[k] > cut
            ),
            ("unchanged", 0),
        )
        for slot, outcomes in matrix.items():
            cells = counts.setdefault((*chosen, slot), [0, 0, 0, 0])
            before, after = matrix[0][i] == "W", outcomes[i] == "W"
            cells[0] += 1
            cells[1] += after
            cells[2] += after and not before
            cells[3] += before and not after
    require(len(recorded) == len(counts), "pickup region count")
    for r in recorded:
        key = (r["region"], r["chosen"], r["slot"])
        require(
            counts.pop(key, None) == [r["starts"], r["wins"], r["gains"], r["losses"]],
            "pickup calibration region",
        )


def check_pickup_misses(test, scores, rule, reported, traces=None):
    results = scores["policies"]
    outcomes = results[scores["preferred"]]["outcomes"]
    failed = [i for i, mark in enumerate(outcomes) if mark != "W"]
    keys, stages = [], []
    for i in failed:
        x = scores["features"][i]
        keys.append(
            next((["volume", "reach"][k] for k, cut, _ in rule["tests"] if x[k] > cut), "unchanged")
        )
        if traces is None:
            continue
        flags = traces[test[i]][0]
        if outcomes[i] == "E":
            stages.append("fault")
        else:
            stages.append(
                next(
                    (
                        label
                        for key, label in [
                            ("entered", "short"),
                            ("lifted", "no_entry"),
                            ("grasped", "no_lift"),
                        ]
                        if key in flags
                    ),
                    "no_grasp",
                )
            )
    require(
        len(failed) == reported["total"]
        and reported["by_first_match"] == dict(Counter(keys))
        and sum(all(r["outcomes"][i] != "W" for r in results.values()) for i in failed)
        == reported["all_miss"],
        "pickup misses",
    )
    if traces is not None:
        require(
            reported["by_stage"] == dict(Counter(stages))
            and reported["warning"] == sum(traces[test[i]][1] for i in failed)
            and reported["camera_last5"] == sum(traces[test[i]][2][0] for i in failed)
            and reported["peg_last5"] == sum(traces[test[i]][2][1] for i in failed),
            "pickup miss diagnostics",
        )


def check_carry(rows, test, scores, rule, reported, episodes=None):
    """Match the before-command-74 observations to the original two programs."""
    groups = {}
    seen = set()
    for r in rows:
        i, s, k = int(r["layout"]) - 1, int(r["seed"]), r["program"]
        require(0 <= i < len(test) and test[i] == s and (s, k) not in seen, "carry layout")
        seen.add((s, k))
        x = scores["features"][i]
        region = next((["volume", "reach"][j] for j, t, _ in rule["tests"] if x[j] > t), None)
        slot = scores["direct"]["double"]["slots"][i]
        require(
            k in ("parent", "double")
            and region == r["measurement"]
            and slot
            and x == [int(r["volume_cm3"]), int(r["reach_mm"])]
            and int(r["slot"]) == (slot if k == "double" else 0)
            and r["held_74"] in ("0", "1")
            and r["fit_74"] in ("0", "1")
            and (r["category"] == "success") == (scores["policies"][k]["outcomes"][i] == "W"),
            "carry branch and outcome",
        )
        if episodes is not None:
            require(episodes[s, scores["policies"][k]["policy"]] == r["episode"], "carry episode")
        groups.setdefault(region, {}).setdefault(s, {})[k] = r
    require(
        seen
        == {
            (s, k)
            for s, slot in zip(test, scores["direct"]["double"]["slots"], strict=True)
            if slot
            for k in ("parent", "double")
        }
        and set(groups) == set(reported),
        "complete paired carry observations",
    )
    for name, pairs in groups.items():
        together = [
            pair for pair in pairs.values() if all(r["held_74"] == "1" for r in pair.values())
        ]
        stats = {"starts": len(pairs), "both_held": len(together)}
        for k in ("parent", "double"):
            part = [pair[k] for pair in pairs.values()]
            angles = [float(pair[k]["down_deg_74"]) for pair in together]
            stats[k] = {
                "held_74": sum(r["held_74"] == "1" for r in part),
                "fit_and_held_74": sum(r["fit_74"] == r["held_74"] == "1" for r in part),
                "paired_tilt": round(median(angles), 3) if angles else None,
                "paired_fits": sum(pair[k]["fit_74"] == "1" for pair in together),
                "stages": dict(Counter(r["category"] for r in part)),
            }
        require(stats == reported[name], "carry counts, fits and median tilt")
        lower = sum(
            float(p["double"]["down_deg_74"]) < float(p["parent"]["down_deg_74"]) for p in together
        )
        print(f"pickup · {name} · lower tilt on {lower}/{len(together)} paired grasps")


def grip_check(raw, *, search_only=False, published=False):
    """Recount selection and compare both conditional programs to their branches."""
    folder = HERE / "grip"
    lock = read((folder / "registration.json").read_bytes())
    for name, value in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == value, name)
    parent = read((HERE / "pace/assessment.json").read_bytes())
    rehearsal = read((folder / "rehearsal.json").read_bytes())
    training = read((folder / "selection.json").read_bytes())
    require(
        digest(parent) == lock["timing_assessment"]
        and parent["data"]["policies"]["learned"]["policy"] == lock["programs"]["parent"]
        and parent["data"]["policies"]["prior"]["policy"] == lock["programs"]["prior"]
        and lock["live_requests"] == 0
        and not training["calls"]
        and training["stage"] == "search"
        and training["previous"] == digest(lock),
        "pickup search order",
    )
    panel, calibration = lock["plan"]["groups"]
    mine, fit, validate = panel["screen"], calibration["screen"], panel["validate"]
    test = lock["plan"]["assessment"]
    all_seeds = mine + fit + validate + test
    old = set(rehearsal["layouts"].values())
    old_seeds = set(map(int, rehearsal["layouts"])) | {20, 37}
    for path in (
        "search",
        "refine",
        "assessment",
        "route/selection",
        "pace/selection",
        "pace/assessment",
    ):
        previous = read((HERE / f"{path}.json").read_bytes())["layouts"]
        old.update(previous.values())
        old_seeds.update(map(int, previous))
    require(
        tuple(map(len, (mine, fit, validate, test))) == (1024, 768, 512, 2048)
        and len(set(all_seeds)) == len(all_seeds)
        and old_seeds.isdisjoint(all_seeds)
        and set(training["layouts"]) == set(map(str, mine + fit + validate))
        and len(set(training["layouts"].values())) == len(training["layouts"])
        and old.isdisjoint(training["layouts"].values()),
        "fresh pickup panels",
    )
    data = training["data"]
    census = data["census"]
    measured = data["observed"]
    cases = grip_pairs(mine, measured, census["outcomes"])
    table = data["screen"]
    chosen = data["finalists"]
    lookup = dict(zip(mine, measured, strict=True))
    require(
        cases == data["matched"]
        and table[0]["outcomes"] == "-W" * (len(cases) // 2)
        and table[0]["policy"] == census["policy"] == lock["programs"]["parent"]
        and [row["slot"] for row in table] == list(range(40))
        and len({row["policy"] for row in table}) == 40
        and chosen == grip_library(table, [lookup[s] for s in cases])
        and [r["slot"] for r in data["calibration"]] == chosen
        and all(r["policy"] == table[r["slot"]]["policy"] for r in data["calibration"])
        and training["assignments"] == 1024 + 39 * len(cases) + 7 * 768 + 4 * 512,
        "matched screen and pickup library",
    )
    rules = grip_fit(data["features"], data["calibration"])
    val = data["validation"]
    preferred = min(rules, key=lambda k: (-val[k]["wins"], val[k]["errors"]))
    require(
        len(data["features"]) == 768
        and rules == data["rules"]
        and preferred == data["preferred"]
        and set(val) == set(rules)
        and {k: r["policy"] for k, r in val.items()} | {"prior": lock["programs"]["prior"]}
        == data["programs"]
        and val["fixed"]["policy"] == table[rules["fixed"]["default"]]["policy"]
        and val["parent"]["policy"] == census["policy"],
        "pickup fit and validation choice",
    )
    groups = [(census, mine)] + [(r, cases) for r in table]
    groups.extend((r, fit) for r in data["calibration"])
    groups.extend((r, validate) for r in val.values())
    trials = records("search", training, folder / "evidence") if raw else None
    grip_attempts(training, groups, trials)
    print(f"pickup · {preferred} on validation · {val[preferred]['wins']}/512", flush=True)
    if search_only:
        return
    assessment = read((folder / "assessment.json").read_bytes())
    scores = assessment["data"]
    outcomes = scores["policies"]
    old.update(training["layouts"].values())
    require(
        assessment["previous"] == digest(training)
        and assessment["stage"] == "assessment"
        and set(assessment["layouts"]) == set(map(str, test))
        and len(set(assessment["layouts"].values())) == len(test)
        and old.isdisjoint(assessment["layouts"].values())
        and assessment["assignments"] == 7 * len(test)
        and not assessment["calls"]
        and preferred == scores["preferred"]
        and {k: r["policy"] for k, r in outcomes.items()} == data["programs"],
        "frozen pickup programs and test",
    )
    signatures, frames, traces, episodes = {}, {}, {}, {}
    trials = (
        records(
            "assessment",
            assessment,
            folder / "evidence",
            signatures=signatures,
            frames=frames,
            diagnostics=(outcomes[preferred]["policy"], traces),
            episodes=episodes,
        )
        if raw
        else None
    )
    extra = set()
    for mode in ("single", "double"):
        expected = scores["direct"][mode]
        for s, x, slot, matched in zip(
            test, scores["features"], expected["slots"], expected["matched"], strict=True
        ):
            actual = next((i for k, t, i in rules[mode]["tests"] if x[k] > t), 0)
            require(actual == slot and type(matched) is bool, "pickup routing")
            key = (s, table[slot]["policy"])
            extra.add(key)
            if raw:
                require(
                    matched == (signatures[key] == signatures[s, outcomes[mode]["policy"]]),
                    "direct pickup replay",
                )
        print(f"pickup · {mode} · {sum(expected['matched'])}/{len(test)} branch matches")
    grip_attempts(assessment, [(row, test) for row in outcomes.values()], trials, extra)
    require(f"{preferred}/parent" in scores["comparisons"], "primary pickup contrast")
    for label, contrast in scores["comparisons"].items():
        a, b = label.split("/")
        paired([(outcomes[a], outcomes[b])], contrast)
    for k, row in outcomes.items():
        print(f"pickup · {k} · {row['wins']}/{len(test)}")
    if published:
        exports = folder / "results"
        report = read((exports / "summary.json").read_bytes())
        check_regions(data, report["regions"])
        with (folder / "carry.csv").open(newline="", encoding="utf-8") as readings:
            check_carry(
                csv.DictReader(readings),
                test,
                scores,
                rules["double"],
                report["before_74"],
                episodes if raw else None,
            )
        check_pickup_misses(
            test, scores, rules["double"], report["misses"], traces if raw else None
        )
        fields = field_check(
            folder / "ablation", lock, training, assessment, raw, frames, signatures
        )
        check_grip_by_lift(fields, outcomes["parent"], report["grip_by_lift"])
        require(
            report["registration"] == digest(lock)
            and report["ablation"] == digest(fields)
            and report["fields"]
            == {
                name: {k: v for k, v in r.items() if k != "score"}
                for name, r in fields["data"]["results"].items()
            }
            and report["selection"] == digest(training)
            and report["assessment"] == digest(assessment)
            and report["comparisons"] == scores["comparisons"]
            and report["preferred"] == preferred
            and report["rules"] == rules
            and report["validation"] == {k: r["wins"] for k, r in val.items()}
            and report["test"] == {k: r["wins"] for k, r in outcomes.items()},
            "published pickup results",
        )
        for k, r in {**outcomes, "preferred": outcomes[preferred]}.items():
            path = exports / f"{k}.py.txt"
            require("candidate:" + sha256(path.read_bytes()).hexdigest() == r["policy"], path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", choices=STAGES, default="assessment")
    parser.add_argument("--route", action="store_true", help="also check the camera selector")
    parser.add_argument("--pace", action="store_true", help="also check the fresh timing study")
    parser.add_argument("--grip", action="store_true", help="also check the pickup study")
    parser.add_argument(
        "--aperture", action="store_true", help="also check the guarded opening repair"
    )
    parser.add_argument(
        "--raw", action="store_true", help="also recount all archived commands and native successes"
    )
    args = parser.parse_args()
    if (args.route or args.aperture or args.pace or args.grip) and args.through != "assessment":
        parser.error("supplements require the complete primary study")
    lock = read((HERE / "registration.json").read_bytes())
    for name, expected in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == expected, name)
    prior = digest(lock)
    earlier = {}
    frames = {}
    dev_frames, parent_hashes = {}, {}
    layouts = set()
    for stage, total in zip(STAGES, (0, 12000, 2272, 9472), strict=True):
        receipt = read((HERE / f"{stage}.json").read_bytes())
        require(
            receipt["stage"] == stage
            and receipt["previous"] == prior
            and receipt["assignments"] == total
            and len(receipt["calls"]) == lock["live_requests"][stage],
            "receipt",
        )
        for layout in receipt["layouts"].values():
            require(layout not in layouts, "distinct layouts")
            layouts.add(layout)
        check_stage(
            stage,
            lock["plan"],
            receipt,
            earlier,
            args.raw,
            frames if stage == "assessment" else dev_frames if args.aperture else None,
            parent_hashes if args.aperture and stage == "assessment" else None,
        )
        earlier[stage] = receipt["data"]
        prior = digest(receipt)
        print(
            f"{stage} · {total:,} assigned · {receipt['executions']:,} executed · {len(receipt['calls'])} model slots",
            flush=True,
        )
        if stage == args.through:
            break
    if "assessment" in earlier:
        require(len(layouts) == 1088, "complete panel")
        results = earlier["assessment"]
        for m in lock["plan"]["methods"]:
            wins = sum(r["wins"] for k, r in results["groups"].items() if k.endswith("/" + m))
            print(f"{m} · {wins}/1280")
        for name, r in results["policies"].items():
            print(f"{name} · {r['wins']}/512")
    signatures = {} if args.route and args.pace and args.raw else None
    episodes = {} if signatures is not None else None
    if args.route:
        route_check(earlier, layouts, frames, args.raw, signatures, episodes)
    both = args.aperture and args.pace
    pickups = {} if both and args.raw else None
    if args.aperture:
        aperture_check(frames, dev_frames, parent_hashes, args.raw, pickups)
    if args.pace:
        pace_check(layouts, args.raw, signatures, episodes, pickups, frames if both else None)
    if both:
        schedule_check(args.raw, frames, pickups)
    if args.grip:
        grip_check(args.raw, published=True)


if __name__ == "__main__":
    main()
