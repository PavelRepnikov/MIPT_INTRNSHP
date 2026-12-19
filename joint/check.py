"""Recount the committed experiment with the Python standard library alone.

Run python3 joint/check.py to check the receipts, or add --raw to stream every
archived simulator record. This does not execute programs or send requests.
"""

import argparse
import json
import math
import tarfile
from hashlib import sha256
from pathlib import Path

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


def archive(stage, receipt):
    folder = HERE / "evidence"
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


def records(stage, receipt):
    attempts = {}
    resets = {}
    starts = {}
    calls = set()
    spent = 0
    timed = False
    for name, raw in archive(stage, receipt):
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


def check_stage(stage, plan, receipt, earlier, raw):
    runs = records(stage, receipt) if raw else None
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", choices=STAGES, default="assessment")
    parser.add_argument(
        "--raw", action="store_true", help="also recount all archived commands and native successes"
    )
    args = parser.parse_args()
    lock = read((HERE / "registration.json").read_bytes())
    for name, expected in lock["inputs"].items():
        require(sha256((HERE.parent / name).read_bytes()).hexdigest() == expected, name)
    prior = digest(lock)
    earlier = {}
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
        check_stage(stage, lock["plan"], receipt, earlier, args.raw)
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


if __name__ == "__main__":
    main()
