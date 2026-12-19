"""Independent recount from compressed logs. Run python3 -I -S rewind/check.py."""

import argparse
import csv
import json
import lzma
import math
import tarfile
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
STAGES = {"screen": "cases", "search": "selection", "assessment": "assessment"}


def require(ok, label):
    if not ok:
        raise ValueError(f"Mismatch in {label}")


def digest(value):
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def read(blob):
    obj = json.loads(blob)
    require(obj.pop("checksum") == digest(obj), "JSON checksum")
    return obj


def archive(stage, receipt):
    folder = HERE / "evidence"
    manifest = read((folder / f"{stage}.json").read_bytes())
    require(manifest["receipt"] == digest(receipt), "manifest binding")
    seen = set()
    for i, part in enumerate(manifest["parts"], 1):
        path = folder / f"{stage}-{i:03}.tar.xz"
        require(
            path.name == part["name"] and path.stat().st_size == part["compressed"] <= 45 * 2**20,
            path,
        )
        require(sha256(path.read_bytes()).hexdigest() == part["sha256"], path)
        chain = sha256()
        size = count = 0
        with tarfile.open(path, "r|xz") as stream:
            for entry in stream:
                name = entry.name
                require(entry.isfile() and name not in seen and 0 < entry.size <= 16 * 2**20, name)
                seen.add(name)
                size += entry.size
                count += 1
                require(size <= part["bytes"] and count <= part["files"], "archive limits")
                raw = stream.extractfile(entry).read()
                chain.update(name.encode("ascii") + b"\0" + sha256(raw).digest())
                yield name, raw
        require((size, count) == (part["bytes"], part["files"]), "part size")
        require(chain.hexdigest() == part["content_sha256"], "part contents")
    require(len(seen) == receipt["executions"] + len(receipt["layouts"]) + 1, "coverage")


def warning(ep, public):
    """Stop at the very first alert, even when it disqualifies this history."""
    actions = ep["actions"]
    axis, frames = public["axis"], public["frames"]
    require(len(frames) == len(actions) + 1, "camera timeline")
    if axis is None:
        return None
    pushes = [sum(a[i] * axis[i] for i in range(3)) >= 0.1 for a in actions]
    for end in range(5, min(80, len(actions)) + 1):
        if sum(pushes[end - 5 : end]) < 3:
            continue
        window = frames[end - 5 : end + 1]
        _, grip, fitted = window[0]
        if grip is None:
            continue
        x, y, z = fitted if fitted is not None else grip
        if not (-10 <= x <= 20 and max(abs(y), abs(z)) <= public["radius"] + 10):
            continue
        camera = all(f[2] is not None for f in window)
        travel = [f[2][0] if camera else f[0] for f in window]
        if max(travel) - travel[0] <= 5:
            done = end == len(actions) and (ep["terminated"] or ep["truncated"])
            return end if camera and not done else None
    return None


def signature(result, stop):
    ep = result["episode"]
    return digest(
        [
            result["radius"],
            ep["layout_hash"],
            ep["reset_sensor_hash"],
            ep["actions"][:stop],
            ep["state_hashes"][: stop + 1],
            result["tip"][:stop],
        ]
    )


def outcome(record, seed):
    ep, tip, radius = record["episode"], record["tip"], record["radius"]
    n = len(ep["actions"])
    require(ep["task"] == "PegInsertionSide-v1" and ep["seed"] == seed, "task")
    require(len(ep["state_hashes"]) - 1 == len(tip) == n <= ep["limit"] == 100, "length")
    hits = [
        i
        for i, (x, y, z) in enumerate(tip, 1)
        if x >= -0.015 and abs(y) <= radius and abs(z) <= radius
    ]
    win = int(ep["outcome"] == "success")
    require(hits == ([n] if win else []), "native success")
    return n, win


def travel(result, alert):
    tip = result["tip"]
    last = min(alert + 6, len(tip))
    return (tip[last - 1][0] - tip[alert - 1][0]) * 1000


def records(stage, receipt, plan, bases, episodes=None):
    data = {}
    resets, captured = {}, {}
    for name, blob in archive(stage, receipt):
        if name == f"{stage}/timing.json":
            require(read(blob) == receipt["timing"], "clock")
            continue
        if name.startswith(stage + "/starts/"):
            require(sha256(blob[32:]).digest() == blob[:32], "reset digest")
            captured[name] = (blob[32:96].decode(), sha256(blob[96:]).hexdigest())
            continue
        packet = read(blob)
        b = packet["binding"]
        p, s, m = key = (b["parent"], b["scene"], b["move"])
        require(b["stage"] == stage and b["previous"] == receipt["previous"], "run binding")
        require(name == f"{stage}/raw/{p:02}/{s:010}/{m}.json" and key not in data, "run name")
        r = packet["result"]
        ep = r["episode"]
        n, win = outcome(r, s)
        if m == -2:
            require(r["policy"] == plan["parents"][p - 1]["policy"], "policy")
            require(ep["layout_hash"] == receipt["layouts"][str(s)], "layout")
            reset = digest([r["simulator"], ep["layout_hash"], ep["state_hashes"][0]])
            token = (reset, ep["reset_sensor_hash"])
            require(resets.setdefault(f"{stage}/starts/{s}.bin", token) == token, "matched reset")
            end = warning(ep, r["public"])
            require(end == r["end"] and (p, s) not in bases, "trigger")
            bases[p, s] = (end, signature(r, end or n), signature(r, n))
        else:
            end, prefix, full = bases[p, s]
            require(end is not None and end < n and signature(r, end) == prefix, "branch prefix")
            if m == -1:
                require(signature(r, n) == full and n == 100 and not win, "unchanged replay")
        data[key] = (digest(packet), end, win, n, ep["outcome"])
        if episodes is not None:
            identity = {k: v for k, v in ep.items() if k not in ("elapsed_s", "policy_s")}
            episodes[key] = (digest(identity), n, ep["outcome"], travel(r, end) if end else None)
    require(captured == resets, "all initial frames")
    return data


def order(stage, plan, data, training, chosen):
    if stage == "screen":
        for p in range(1, 12):
            count = 0
            for s in plan["screen"][str(p)]:
                key = (p, s, -2)
                yield key
                _, end, _, steps, outcome = data[key]
                if end is not None and outcome == "truncated" and steps == 100:
                    training.append((p, s))
                    count += 1
                    if count == 4:
                        break
            if len(training) == 40:
                break
        require(len(training) == 40, "screen")
    elif stage == "search":
        for p, s in training:
            for move in range(-1, 32):
                yield p, s, move
    else:
        for s in plan["assessment"]:
            for p in sorted({p for p, _ in training}) + list(range(12, 22)):
                yield p, s, -2
                if data[p, s, -2][1] is not None:
                    for m in [0, 1, chosen]:
                        yield p, s, m


def choose(data, training, summary):
    hits = {m: {(p, s) for p, s in training if data[p, s, m][2]} for m in range(32)}
    scores = []
    for m, cases in hits.items():
        steps = sum(data[p, s, m][3] - data[p, s, m][1] for p, s in cases)
        scores.append((len(cases), len({p for p, _ in cases}), -steps, -m))
        require(
            summary["scores"][m]
            == {
                "move": m,
                "wins": len(cases),
                "parents": scores[-1][1],
                "commands_after_warning": steps,
            },
            "movement score",
        )
    chosen = -max(scores[2:])[-1]
    require(summary["selected"] == chosen, "selection")
    numerical = set().union(*(hits[m] for m in range(2, 32)))
    all_hits = numerical | hits[0] | hits[1]
    require(
        len(all_hits) == summary["rescued"] and len(numerical) == summary["numerical"], "rescue"
    )
    require(len(numerical - hits[0] - hits[1]) == summary["beyond_references"], "increment")
    require(sum(map(len, hits.values())) == summary["total_wins"], "total successes")
    print(
        f"Recovered {len(all_hits)}/40, numerical {len(numerical)}, beyond both references "
        f"{len(numerical - hits[0] - hits[1])}. Selected {chosen} with {len(hits[chosen])} wins."
    )
    return chosen


def transfer(data, training, chosen, summary):
    seen = {p for p, _ in training}
    for group in ("seen", "new"):
        panel = summary[group]
        keys = [(p, s) for p, s, m in data if m == -2 and (p in seen) == (group == "seen")]
        active = {(p, s) for p, s in keys if data[p, s, -2][1] is not None}
        require(len(keys) == panel["starts"] == 640 and len(active) == panel["triggers"], "panel")
        wins = {
            m: {k for k in keys if data[(*k, m if k in active else -2)][2]}
            for m in (-2, 0, 1, chosen)
        }
        require(len(wins[-2]) == panel["original"], "baseline")
        for a, b, label in (
            (0, -2, "straight"),
            (1, -2, "center"),
            (chosen, -2, "selected"),
            (chosen, 0, "vs_straight"),
            (chosen, 1, "vs_center"),
        ):
            row = panel[label]
            gain, loss = wins[a] - wins[b], wins[b] - wins[a]
            require(
                (len(wins[a]), len(gain), len(loss)) == (row["wins"], row["gains"], row["losses"]),
                label,
            )
            require(
                math.isclose(100 * (len(gain) - len(loss)) / 640, row["delta_pp"], abs_tol=1e-10),
                "rate",
            )
            nets = Counter(p for p, _ in gain)
            nets.subtract(p for p, _ in loss)
            require(sum(v > 0 for v in nets.values()) == row["better_controllers"], "controllers")
        print(
            group,
            "triggers",
            len(active),
            "wins out of 640 by original, straight, center, selected",
            *(len(wins[m]) for m in (-2, 0, 1, chosen)),
        )


def replicas(name, assignments, episodes, receipt):
    report = read((HERE / f"{name}.json").read_bytes())
    direct = name == "direct"
    binding = "selection" if direct else "assessment"
    require(report["binding"][binding] == receipt, f"{name} receipt")
    mismatches = []
    for key, row in zip(assignments, report["rows"], strict=True):
        require((row["parent"], row["scene"], row.get("move", key[2])) == key, f"{name} order")
        actual = (row["digest" if direct else "episode"], row["steps"], row["outcome"])
        if actual != episodes[key][:3]:
            mismatches.append(list(key if direct else key[:2]))
    stats = report["summary"]
    require(len(assignments) == stats["executions"], f"{name} count")
    require(mismatches == stats["mismatches"], f"{name} differences")
    require(sum(r["steps"] for r in report["rows"]) == stats["commands"], f"{name} commands")
    print(name, "verified", len(assignments), "executions,", len(mismatches), "differences")


def retreat_test(plan, final, chosen, training, forward, bases, episodes):
    folder = HERE / "retreat"
    saved = read((folder / "summary.json").read_bytes())
    require(saved["binding"]["assessment"] == final, "matched assessment")
    change = {**plan["menu"][chosen], "shift": 0.0}
    require(saved["binding"]["change"] == change, "single setting difference")
    path = folder / "episodes.json.xz"
    require(sha256(path.read_bytes()).hexdigest() == saved["episodes_sha256"], "shift records")
    with lzma.open(path) as stream:
        raw = stream.read(80 * 2**20 + 1)
        require(len(raw) <= 80 * 2**20, "shift record size")
    packets = {}
    for packet in json.loads(raw):
        stage, p, s = packet["start"]
        require((p, s) not in packets, "single shift attempt")
        require(stage == ("screen" if (p, s) in training else "assessment"), "shift stage")
        packets[p, s] = packet["result"]
    total = saved["summary"]
    require(len(packets) == total["executions"], "shift executions")
    require(sum(len(r["tip"]) for r in packets.values()) == total["commands"], "shift commands")
    parents = {p for p, _ in training}
    for group in ("development", "seen", "new"):
        keys = (
            [(p, s, chosen) for p, s in training]
            if group == "development"
            else [k for k in forward if (k[0] in parents) == (group == "seen")]
        )
        wins, zero = set(), set()
        deltas = {"selected": [], "zero_shift": []}
        for p, s, move in keys:
            _, _, status, full = episodes[p, s, move]
            if status == "success":
                wins.add((p, s))
            alert, prefix, _ = bases[p, s]
            if alert is None:
                hit = status == "success"
            else:
                r = packets.pop((p, s))
                require(signature(r, alert) == prefix, "shift prefix")
                _, hit = outcome(r, s)
                deltas["selected"].append(full)
                deltas["zero_shift"].append(travel(r, alert))
            if hit:
                zero.add((p, s))
        info = total[group]
        require(len(keys) == info["starts"] and len(deltas["selected"]) == info["warnings"], group)
        for label, data in deltas.items():
            require((median(data) if data else None) == info[label + "_median_axial_mm"], "travel")
        require((len(wins), len(zero)) == (info["wins"], info["zero_wins"]), "paired wins")
        require((len(wins - zero), len(zero - wins)) == (info["gains"], info["losses"]), "changes")
        print(group, "wins with and without retreat", len(wins), len(zero), "of", len(keys))
    require(not packets, "all zero-shift trials assigned")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", choices=STAGES, default="assessment")
    parser.add_argument("--tables", action="store_true", help="also check published execution rows")
    parser.add_argument(
        "--supplements", action="store_true", help="also check live and zero-shift trials"
    )
    args = parser.parse_args()
    if args.supplements and args.through != "assessment":
        parser.error("--supplements needs the complete assessment")
    lock = read((HERE / "registration.json").read_bytes())
    plan = lock["plan"]
    require(len(plan["menu"]) == 32 and len(set(plan["assessment"])) == 64, "schedule")
    require(len({p["seed"] for p in plan["parents"]}) == 21, "independent groups")
    for p in plan["parents"]:
        src = HERE / "programs" / f"{p['id']:02}.py.txt"
        require(p["policy"] == "candidate:" + sha256(src.read_bytes()).hexdigest(), "source bytes")
    previous, training, bases, layouts, chosen = digest(lock), [], {}, set(), None
    episodes = {} if args.supplements else None
    for stage, filename in STAGES.items():
        receipt = read((HERE / f"{filename}.json").read_bytes())
        require(receipt["previous"] == previous and receipt["stage"] == stage, "receipt order")
        for layout in receipt["layouts"].values():
            require(layout not in layouts, "new layout")
            layouts.add(layout)
        data = records(stage, receipt, plan, bases, episodes)
        keys = list(order(stage, plan, data, training, chosen))
        require(
            len(data) == len(keys) == receipt["executions"] and set(keys) == data.keys(), "schedule"
        )
        head = previous
        for key in keys:
            head = digest([head, data[key][0]])
        require(
            head == receipt["head"] and sum(v[3] for v in data.values()) == receipt["commands"],
            "journal",
        )
        if args.tables:
            with (HERE / "results" / f"{stage}.csv").open() as file:
                for key, row in zip(keys, csv.DictReader(file), strict=True):
                    require(
                        tuple(int(row[k]) for k in ("parent", "scene", "move")) == key,
                        "CSV identity",
                    )
                    end = int(row["trigger"]) if row["trigger"] else None
                    require(
                        (end, int(row["win"]), int(row["steps"]), row["outcome"]) == data[key][1:],
                        "CSV outcome",
                    )
        print(stage, "verified", len(data), "executions,", receipt["commands"], "commands")
        if stage == "screen":
            require(training == list(map(tuple, receipt["data"]["cases"])), "screened cases")
        elif stage == "search":
            chosen = choose(data, training, receipt["data"])
            if args.supplements:
                replicas("direct", keys, episodes, digest(receipt))
        else:
            transfer(data, training, chosen, receipt["data"])
            if args.supplements:
                forward = [(p, s, chosen if bases[p, s][0] else -2) for p, s, m in keys if m == -2]
                replicas("forward", forward, episodes, digest(receipt))
                retreat_test(plan, digest(receipt), chosen, training, forward, bases, episodes)
        previous = digest(receipt)
        if args.through == stage:
            break


if __name__ == "__main__":
    main()
