"""Independent, data-only verification with python3 -I -S retention/check.py."""

import argparse
import csv
import hashlib
import json
import lzma
import math
import tarfile
from collections import Counter, deque
from itertools import zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("recent", "hold")
PHASES = ("fork", "validation", "test")
SIZES = {"fork": 6, "validation": 16, "test": 128}
FAULTS = {"policy_timeout", "policy_error", "invalid_action", "interrupted"}
ALLOWED = FAULTS | {"success", "truncated", "terminated", "step_limit"}
TAGS = {
    "peg": ["near", "grasped", "lifted", "entered"],
    "assembly": [
        "piece_1_near",
        "piece_1_grasped",
        "piece_1_lifted",
        "first_piece_assembled",
        "piece_2_near",
        "piece_2_grasped",
        "piece_2_lifted",
        "lost_insert",
    ],
}


def require(ok, where):
    if not ok:
        raise ValueError("Invalid " + where)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(x):
    return sha(json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def signed(raw):
    data = json.loads(raw)
    require(data.pop("checksum", None) == digest(data), "file checksum")
    return data


def read(path):
    return signed(path.read_bytes())


def table(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def clean(raw):
    lines = raw.strip().splitlines()
    if len(lines) > 1 and lines[0].lower() in {"```python", "```", "```py"} and lines[-1] == "```":
        lines = lines[1:-1]
    return "\n".join(lines) + "\n"


def controller(text, v):
    prefix = (
        f"V = {v}\nmem = {{}}\n__note = ()\ndef trace(*values):\n"
        "    global __note\n    __note = values\n"
    )
    return "candidate:" + sha((prefix + clean(text)).encode())


def design(home):
    lock = read(home / "registration.json")
    d = lock["design"]
    require(d["study"] == "deepseek-retention-01" and tuple(d["arms"]) == ARMS, "design")
    require(len(d["order"]) == len(set(d["order"])) == len(d["units"]) == 10, "units")
    starts = []
    ledger = []
    seen = Counter()
    for path in d["order"]:
        unit = d["units"][path]
        require(path == f"case-{unit['case']:02}/repeat-{unit['repeat']:02}", "unit ID")
        for stage, n in SIZES.items():
            group = unit["panels"][stage]
            require(len(group) == n and all(128 <= s < 2**31 for s in group), "panel")
            starts.extend(group)
        require(len(unit["pairs"]) == 3 and set(unit["anchors"].values()) == {"A", "B"}, "slots")
        for j, (letters, p) in enumerate(zip(("CD", "EF", "GH"), unit["pairs"], strict=True), 1):
            require(
                p["turn"] == j
                and sorted(p["send"]) == sorted(p["names"].values()) == list(letters),
                "paired send order",
            )
            seen[unit["case"], j] += int(p["send"][0] == p["names"]["hold"])
            ledger.extend(path + "/requests/" + n for n in p["send"])
    require(seen == Counter({(c, t): 1 for c in range(1, 6) for t in (1, 2, 3)}), "order balance")
    require(ledger == d["ledger"] and len(set(ledger)) == d["request_cap"] == 60, "budget")
    require(len(starts) == len(set(starts)) == 1500, "new scene panels")
    archive = read(home / "archive.json")
    require(digest(archive) == d["archive"], "registered archive")
    cards = {c["case"]: c for c in archive["cases"]}
    require(
        {k: c["task"] for k, c in cards.items()}
        == {i: "assembly" if i == 3 else "peg" for i in range(1, 6)},
        "archive cases",
    )
    return lock, cards


def score(panel, phase):
    outcomes = [x["result"] for x in panel]
    require(len(outcomes) == SIZES[phase] and set(outcomes) <= ALLOWED, "complete scores")
    return outcomes.count("success"), -sum(x in FAULTS for x in outcomes)


def h_count(v):
    return sum(
        s["hold"] is not None and t["result"] not in FAULTS
        for t, s in zip(v["train"], v["signals"], strict=True)
    )


def select(rows, val):
    ranks = {}
    safety = {}
    primary = {}
    protected = {}
    starts = {r["archive"]: r["versions"][0]["name"] for r in rows.values() if r["arm"] == "anchor"}
    for row in rows.values():
        for v in row["versions"]:
            n = v["name"]
            metrics = (*score(val[n], "validation"), *score(v["train"], "fork"))
            ranks[n] = (*metrics, row["turn"], -v["v"])
            safety[n] = (*metrics, h_count(v))
    require(set(val) == set(ranks), "validation population")
    for a in ARMS:
        eligible = [k for k in ranks if rows[k[0]]["arm"] == a]
        chosen = max(eligible, key=ranks.get, default=None)
        primary[a] = chosen
        backup = starts["hold"]
        protected[a] = chosen if chosen and safety[chosen] > safety[backup] else backup
    return {"anchors": starts, "new": primary, "protected": protected}


def parent(rows, arm, turn):
    if turn == 1:
        return next(r["versions"][0]["name"] for r in rows.values() if r.get("archive") == arm)
    options = {}
    for row in rows.values():
        if row["turn"] >= turn:
            continue
        for v in row["versions"]:
            options[v["name"]] = (
                *score(v["train"], "fork"),
                h_count(v) if arm == "hold" else 0,
                row["turn"],
                -v["v"],
                -ord(row["name"]),
            )
    return max(options, key=options.get)


def programs(path, unit, cards, rows, files, bill, call_index):
    case = cards[unit["case"]]
    require(case["task"] == unit["task"] and set(rows) == set("ABCDEFGH"), "source pool")
    for arm, k in unit["anchors"].items():
        row = rows[k]
        source = case["cards"][arm]
        require(
            row["arm"] == "anchor"
            and row["archive"] == arm
            and row["text"] == source["text"]
            and row["prior"] == source["training"]
            and row["turn"] == (0 if arm == "recent" else -1)
            and [v["policy"] for v in row["versions"]] == [source["policy"]],
            "original parent",
        )
    for pair in unit["pairs"]:
        normalized = []
        lengths = []
        leaders = []
        for k in pair["send"]:
            row = rows[k]
            arm = row["arm"]
            turn = pair["turn"]
            name = path + "/requests/" + k
            req = files[name + "/request.json"]
            answer = files[name + "/response.json"]
            require(
                row["turn"] == turn
                and pair["names"][arm] == k == req["slot"]
                and req["arm"] == arm,
                "paired slot",
            )
            require(
                answer["request"] == digest(req) and row["response"] == digest(answer),
                "reply binding",
            )
            leader = parent(rows, arm, turn)
            require(row["parent"] == req["leader"] == leader, "recommendation")
            leaders.append(leader)
            body = req["body"]
            first, last = body["messages"]
            prefix, label, end = last["content"].rpartition("\n\nRecommended parent\n")
            require(
                first["role"] == "system"
                and last["role"] == "user"
                and end == leader
                and label
                and digest(prefix) == req["context"],
                "recommendation field",
            )
            normalized.append({**body, "messages": [first, {**last, "content": prefix}]})
            lengths.append(req["input_estimate"])
            require(
                len(json.dumps(body).encode()) <= 112 * 1024
                and 0 < lengths[-1] <= 24000
                and body["model"] == "deepseek-flash"
                and body["max_tokens"] == 6144
                and body["temperature"] == 0.6
                and body["thinking"] == {"type": "disabled"}
                and body["stream"] is False,
                "model configuration",
            )
            gen = answer["generation"]
            require((clean(gen["source"]) if gen else "") == row["text"], "unaltered answer")
            log = call_index[path, k]
            require(
                log["arm"] == arm
                and log["recommended"] == leader
                and log["response"] == digest(answer)
                and int(log["versions"]) == len(row["versions"])
                and log["context"] == digest(prefix),
                "call table",
            )
            bill["reservations"] += 1
            if gen:
                bill["replies"] += 1
                for field in ("input_tokens", "output_tokens"):
                    bill[field] += gen[field]
                    require(int(log[field]) == gen[field], "reported usage")
                bill["input_mismatches"] += lengths[-1] != gen["input_tokens"]
                require(not row["versions"] or gen["finish_reason"] == "stop", "complete answer")
            else:
                require(not row["versions"], "absent reply")
        require(normalized[0] == normalized[1] and lengths[0] == lengths[1], "matched prompts")
        for k in pair["send"]:
            require(int(call_index[path, k]["different"]) == (leaders[0] != leaders[1]), "contrast")
    for k, row in rows.items():
        require(row["name"] == k and row["task"] == unit["task"], "program ID")
        if row["arm"] != "anchor":
            expected = [] if row["problem"] else list(range(row["code"]["variants"]))
            require([v["v"] for v in row["versions"]] == expected, "admitted variants")
        for v in row["versions"]:
            require(
                v["name"] == f"{k}.{v['v']}"
                and v["v"] in (0, 1, 2)
                and controller(row["text"], v["v"]) == v["policy"],
                "executed controller",
            )


def result(test, picks):
    require(
        set(test) == (set(picks["new"].values()) | set(picks["anchors"].values())) - {None},
        "test population",
    )

    def won(n):
        return [t["result"] == "success" for t in test[n]] if n else [False] * 128

    summary = {}
    for pool, choice in picks.items():
        first, second = (won(choice[a]) for a in ARMS)
        paired = Counter(zip(first, second, strict=True))
        summary[pool] = {
            "n": 128,
            "recent": sum(first),
            "hold": sum(second),
            "gain": paired[False, True],
            "loss": paired[True, False],
        }
    return summary


def stamp(files, path, u, p):
    return files[f"{path}/{p}/{u['task']}/seal.json"]


def panel(path, u, p, seal, rows, assignments, starts):
    variants = {v["name"]: v for k in sorted(rows) for v in rows[k]["versions"]}
    data = seal["data"]
    scores = {n: v["train"] for n, v in variants.items()} if p == "fork" else data["scores"]
    head = seal["previous"]
    seen = {}
    assigned = 0
    layouts = {}
    commands = faults = interrupted = 0
    for name in sorted(scores):
        v = variants[name]
        r = rows[name[0]]
        hashes = []
        score(scores[name], p)
        for i, (seed, visible) in enumerate(zip(u["panels"][p], scores[name], strict=True), 1):
            t = assignments.pop((path, p, name, i))
            require(
                t["outcome"] == visible["result"]
                and int(t["steps"]) == visible["steps"]
                and t["task"] == u["task"]
                and int(t["case"]) == u["case"]
                and t["arm"] == r["arm"]
                and int(t["turn"]) == r["turn"]
                and int(t["repeat"]) == u["repeat"]
                and int(t["seed"]) == seed
                and t["policy"] == v["policy"]
                and int(t["v"]) == v["v"],
                "trial table",
            )
            require(
                int(t["success"]) == (t["outcome"] == "success")
                and int(t["fault"]) == (t["outcome"] in FAULTS),
                "success and failures",
            )
            if p == "fork":
                mark = v["signals"][i - 1]
                for dest, key in (
                    ("close", "close"),
                    ("rise", "rise"),
                    ("hold", "hold"),
                    ("own", "flag"),
                ):
                    require(
                        t[dest] == ("" if mark[key] is None else str(mark[key])), "training signals"
                    )
            require(int(t["H"]) == int(t["hold"] != "" and not int(t["fault"])), "motion credit")
            for idx, k in enumerate(("grasp", "lift", "next"), 1):
                require(int(t[k]) == bool(t["step_" + TAGS[u["task"]][idx]]), "physical event")
            if u["task"] == "assembly":
                for tag in ("grasp", "lift"):
                    require(
                        int(t["second_" + tag]) == bool(t["step_piece_2_" + tag + "ed"]),
                        "cap event",
                    )
            key = (v["policy"], seed)
            require(int(t["distinct"]) == (key not in seen), "cache accounting")
            if key not in seen:
                seen[key] = t["record"]
                commands += int(t["steps"])
                if t["outcome"] == "interrupted":
                    interrupted += 1
                else:
                    faults += int(t["fault"])
            require(t["record"] == seen[key], "trajectory reused")
            if t["outcome"] != "interrupted":
                require(
                    t["layout"] == layouts.setdefault(str(seed), t["layout"]), "physical layout"
                )
                initial = (t["layout"], t["reset"])
                require(initial == starts.setdefault(seed, initial), "common reset")
            hashes.append(t["record"])
            assigned += 1
        head = digest([head, name, v["policy"], hashes])
    expected = {
        "layouts": layouts,
        "commands": commands,
        "interrupted": interrupted,
        "faults": faults,
        "assigned": assigned,
        "distinct": len(seen),
        "episodes_digest": head,
    }
    require(all(seal["summary"][k] == x for k, x in expected.items()), "episode ledger")


def verify(home=HERE):
    lock, cards = design(home)
    d = lock["design"]
    data = home / "results"
    book = read(data / "journal.json")
    files = book["files"]
    previous = digest(lock)
    require(files["manifest.json"] == {"registration": previous, "design": d}, "manifest")
    bills = dict.fromkeys(
        ("replies", "reservations", "input_tokens", "output_tokens", "input_mismatches"), 0
    )
    calls = table(data / "calls.csv")
    call_index = {(r["unit"], r["name"]): r for r in calls}
    require(
        [r["unit"] + "/requests/" + r["name"] for r in calls] == d["ledger"]
        and [int(r["slot"]) for r in calls] == list(range(1, 61)),
        "global ledger",
    )
    trials = table(data / "trials.csv")
    by_key = {(r["unit"], r["stage"], r["version"], int(r["index"])): r for r in trials}
    require(len(by_key) == len(trials), "assignment count")
    selections = {}
    results = {}
    starts = {}
    expected = {"manifest.json"}
    expected.update(p + "/" + k + ".json" for p in d["ledger"] for k in ("request", "response"))
    for phase in PHASES:
        main = phase + ".json"
        expected.add(main)
        receipt = read(home / "receipts" / main)
        require(
            files[main] == receipt
            and receipt["previous"] == previous
            and receipt["phase"] == phase,
            "stage receipt",
        )
        seals = {}
        for path in d["order"]:
            u = d["units"][path]
            item = stamp(files, path, u, phase)
            seals[path] = digest(item)
            folder = f"{path}/{phase}/{u['task']}/"
            expected.update(folder + k + ".json" for k in ("timing", "seal"))
            require(
                item["previous"] == previous
                and item["unit"] == path
                and item["phase"] == phase
                and item["timing"] == files[folder + "timing.json"]
                and not item["timing"]["running"],
                "bound unit and clock",
            )
            rows = stamp(files, path, u, "fork")["data"]["rows"]
            if phase == "fork":
                programs(path, u, cards, rows, files, bills, call_index)
            elif phase == "validation":
                selections[path] = select(rows, item["data"]["scores"])
                require(selections[path] == item["data"]["choices"], "frozen selection")
            else:
                results[path] = result(item["data"]["scores"], selections[path])
                require(results[path] == item["data"]["outcomes"], "paired score")
            panel(path, u, phase, item, rows, by_key, starts)
        layouts = [v[0] for v in starts.values()]
        require(
            len(layouts) == len(set(layouts))
            and digest(sorted(layouts)) == receipt["layouts"]
            and seals == receipt["seals"],
            "layout and seal chain",
        )
        previous = digest(receipt)
        if phase == "fork":
            require(bills == receipt["usage"], "model accounting")
        else:
            name = "choices.json" if phase == "validation" else "result.json"
            expected.add(name)
            item = read(home / "receipts" / name)
            require(files[name] == item and item[phase] == previous, "published decision")
            if phase == "validation":
                require(selections == item["choices"], "all selections")
            else:
                primary = {
                    k: sum(r["new"][k] for r in results.values())
                    for k in ("recent", "hold", "gain", "loss", "n")
                }
                require(
                    primary == item["primary"]
                    and primary["n"] == 1280
                    and item["by_unit"] == results,
                    "primary result",
                )
            previous = digest(item)
    require(not by_key and set(files) == expected and book["head"] == previous, "complete journal")
    return {
        "primary": primary,
        "usage": bills,
        "assigned": len(trials),
        "distinct": len({t["record"] for t in trials}),
        "layouts": len(starts),
        "different_pairs": sum(int(x["different"]) for x in calls) // 2,
    }


def observe(actions, hand):
    """Independent sliding-window implementation, using two gap queues and one z queue."""
    require(len(hand) == len(actions) + 1, "one observation per action plus reset")
    close = rise = hold = None
    low, high = deque(), deque()
    height = deque()
    closed = False
    floor = None
    for i, cmd in enumerate(actions):
        t = i + 1
        z, gap = hand[t][2:4]
        if cmd[6] > 0:
            closed = False
        if not closed and cmd[6] < 0:
            closed = True
            if close is None:
                close = i
            start = left = t
            floor = None
            low.clear()
            high.clear()
            height.clear()
        if not closed:
            continue
        if t >= start + 2:
            before = hand[t - 2][2]
            floor = before if floor is None else min(floor, before)
            if rise is None and z - floor > 30:
                rise = t
        if not 5 <= gap <= 75:
            left = t + 1
            low.clear()
            high.clear()
            height.clear()
            continue
        while low and hand[low[-1]][3] >= gap:
            low.pop()
        while high and hand[high[-1]][3] <= gap:
            high.pop()
        low.append(t)
        high.append(t)
        while hand[high[0]][3] - hand[low[0]][3] > 2:
            if low[0] < high[0]:
                left = low.popleft() + 1
            else:
                left = high.popleft() + 1
        while height and height[0] < left:
            height.popleft()
        if t >= left + 2:
            while height and hand[height[-1]][2] >= hand[t - 2][2]:
                height.pop()
            height.append(t - 2)
            if hold is None and z - hand[height[0]][2] > 30:
                hold = t
    return close, rise, hold


def readings(notes):
    if not notes or notes["status"] != "matched":
        return None
    samples = [e[2] for e in notes["events"] if e[1] == 255]
    return int(any(samples)) if samples and set(samples) <= {0, 1} else None


def number(value):
    return "" if value is None else str(value)


def rebuild_repeat(original, delta, report):
    """Check a fresh policy run against its raw episode, independently of the simulator."""
    clocks = {k: delta[k] for k in ("elapsed_s", "policy_s")}
    require(all(math.isfinite(x) and x >= 0 for x in clocks.values()), "repeat times")
    before = original["episode"]
    predicted = {
        **original,
        "capture": delta["capture"],
        "episode": {**before, **clocks},
        "notes": None,
    }
    # Replacing the whole record is only allowed if clocks, capture and removing
    # diagnostics cannot explain the difference. Never run the controller here.
    matched = digest(predicted) == delta["digest"]
    require(matched == ("new" not in delta), "repeat reconstruction")
    item = delta.get("new", predicted)
    after = item["episode"]
    if not matched:
        require(
            digest(item) == delta["digest"]
            and item["notes"] is None
            and item["capture"] == delta["capture"]
            and all(after[k] == v for k, v in clocks.items())
            and item["policy"] == original["policy"]
            and all(
                after[k] == before[k] for k in ("seed", "task", "layout_hash", "reset_sensor_hash")
            ),
            "complete repeat on the same start",
        )

    def first(key):
        for i, (x, y) in enumerate(zip_longest(before[key], after[key])):
            if x != y:
                return i
        return None

    action, state = first("actions"), first("state_hashes")
    limit = min(len(before["actions"]), len(after["actions"]))
    change = (
        "same_commands"
        if action is None
        else "length_only"
        if action == limit
        else "command_change"
    )
    expected = {
        "match": matched,
        "repeat_digest": delta["digest"],
        "repeat_outcome": after["outcome"],
        "repeat_steps": len(after["actions"]),
        "first_action_difference": action,
        "first_state_difference": state,
        "commands": change,
        "same_prefix_states": state is None or state > limit,
        "same_success": original["success"] == item["success"],
        "repeat_success": item["success"],
        "repeat_milestones": " ".join(f"{k}={v}" for k, v in sorted(after["milestones"].items())),
        "rounded_channels": delta["capture"]["rounded_channels"],
        "seconds": round(clocks["elapsed_s"], 6),
    }
    require(all(report[k] == number(v) for k, v in expected.items()), "raw policy comparison")


def packet(row, item, start_hashes, prior, repeats=None):
    require(digest(item) == row["record"], "raw episode hash")
    bind = item["binding"]
    require(
        bind["previous"] == prior
        and bind["stage"] == row["stage"]
        and bind["task"] == row["task"]
        and bind["policy"] == row["policy"]
        and bind["seed"] == int(row["seed"]),
        "raw binding",
    )
    result = item["result"]
    if result is None:
        require(row["outcome"] == "interrupted", "interruption")
        return
    if repeats is not None:
        require(row["record"] in repeats, "one repeat for each raw trajectory")
        rebuild_repeat(result, *repeats.pop(row["record"]))
    episode = result["episode"]
    actions = episode["actions"]
    require(
        len(actions) == int(row["steps"])
        and digest(actions) == row["motion"]
        and digest(episode["state_hashes"]) == row["states"]
        and result["policy"] == row["policy"]
        and episode["seed"] == bind["seed"]
        and episode["outcome"] == row["outcome"]
        and episode["layout_hash"] == row["layout"]
        and episode["reset_sensor_hash"] == row["reset"]
        and result["success"] == (row["success"] == "1"),
        "raw results",
    )
    milestones = {k: int(row["step_" + k]) for k in TAGS[row["task"]] if row["step_" + k]}
    require(milestones == episode["milestones"], "step of each true event")
    for value, k in zip(observe(actions, result["hand"]), ("close", "rise", "hold"), strict=True):
        require(row[k] == number(value), "independent motion observation " + k)
    notes = result["notes"]
    require(
        row["probe"] == (notes["status"] if notes else "") and (notes is not None) == bind["probe"],
        "diagnostic assignment",
    )
    if row["arm"] != "anchor":
        require(number(readings(notes)) == row["own"], "criterion flag")
    physical = digest([result["simulator"], row["layout"], episode["state_hashes"][0]])
    first = (physical, row["reset"])
    require(start_hashes.setdefault(row["seed"], first) == first, "same start on each layout")


def raw(home=HERE, *, repeats=None):
    """Read tar members one at a time. Never extract files or evaluate model text."""
    data = home / "results"
    journal = read(data / "journal.json")["files"]
    trials = table(data / "trials.csv")
    fixed = set(journal)
    initial = {}
    n_repeats = len(repeats) if repeats is not None else 0
    total = 0
    for phase in PHASES:
        frame_files = {}
        packets = {}
        for r in trials:
            if r["stage"] != phase:
                continue
            folder = r["unit"] + "/"
            frame_files[folder + "frames/" + r["task"] + "/starts/" + r["seed"] + ".bin"] = r[
                "seed"
            ]
            n = (
                folder
                + phase
                + "/"
                + r["task"]
                + "/episodes/"
                + r["seed"]
                + "/"
                + r["policy"].split(":")[1]
                + ".json"
            )
            packets.setdefault(n, r)
        directory = home / "evidence"
        index = read(directory / (phase + ".json"))
        require(
            index["registration"] == journal["manifest.json"]["registration"]
            and index["receipt"] == digest(journal[phase + ".json"])
            and index["phase"] == phase,
            "archive signature",
        )
        for i, part in enumerate(index["parts"], 1):
            require(part["name"] == f"{phase}-{i:03}.tar.xz", "shard order")
            path = directory / part["name"]
            require(
                not path.is_symlink()
                and path.stat().st_size == part["compressed"] <= 45 * 1024**2
                and sha(path.read_bytes()) == part["sha256"],
                "compressed part",
            )
            h = hashlib.sha256()
            count = size = 0
            with tarfile.open(path, "r|xz") as stream:
                for m in stream:
                    name = m.name
                    require(
                        m.type == tarfile.REGTYPE
                        and 0 < m.size <= 16 * 1024**2
                        and total < 32 * 1024**3,
                        "regular record",
                    )
                    content = stream.extractfile(m).read()
                    h.update(name.encode("ascii") + b"\0" + hashlib.sha256(content).digest())
                    size += len(content)
                    total += len(content)
                    count += 1
                    if name in packets:
                        packet(
                            packets.pop(name),
                            signed(content),
                            initial,
                            journal[phase + ".json"]["previous"],
                            repeats,
                        )
                    elif name in frame_files:
                        require(
                            hashlib.sha256(content[32:]).digest() == content[:32], "frame checksum"
                        )
                        frame = (content[32:96].decode("ascii"), sha(content[96:]))
                        require(
                            initial.setdefault(frame_files.pop(name), frame) == frame,
                            "initial frame",
                        )
                    else:
                        require(
                            name in fixed and signed(content) == journal[name], "raw study decision"
                        )
                        fixed.remove(name)
            require(
                count == part["files"]
                and size == part["bytes"]
                and h.hexdigest() == part["content_sha256"],
                "complete shard",
            )
        require(not packets and not frame_files, "raw stage coverage")
    require(not fixed, "raw ledger coverage")
    require(not repeats, "all policy repeats matched to raw trajectories")
    summary = {"bytes": total, "starts": len(initial)}
    if n_repeats:
        summary["reconstructed_policy_results"] = n_repeats
    return summary


def conditions(t, values, report):
    require(len(values) == int(t["steps"]), "all post-action geometry observations")
    peg = t["task"] == "peg"
    ok = []
    for v in values:
        require(len(v) == (3 if peg else 5), "native term count")
        ok.append([x <= 0 for x in v] if peg else [x < 0 for x in v[:3]] + v[3:])
    wins = [j for j, f in enumerate(ok, 1) if all(f)]
    require(wins == ([len(ok)] if t["success"] == "1" else []), "simultaneous native success")
    start = None
    if peg:
        start = t["step_lifted"]
        events = {"lateral": [1, 2], "deep": [0]}
    else:
        first = t["step_first_piece_assembled"]
        cap = t["step_piece_2_lifted"]
        lost = t["step_lost_insert"]
        if first and cap and int(first) < int(cap) and (not lost or int(cap) < int(lost)):
            start = cap
        events = {
            "insert": [0, 3],
            "insert_xy_cap": [0, 3, 1],
            "insert_z_cap": [0, 3, 2],
            "insert_cap_position": [0, 3, 1, 2],
            "insert_free_cap": [0, 3, 4],
            "insert_xy_free": [0, 3, 1, 4],
            "insert_z_free": [0, 3, 2, 4],
        }
    require(report["checkpoint"] == (start or ""), "checkpoint")
    for section, begin in (("all", 1), ("after", int(start) if start else len(ok) + 1)):
        for name, ids in events.items():
            value = next(
                (i for i in range(begin, len(ok) + 1) if all(ok[i - 1][k] for k in ids)), None
            )
            require(number(value) == report[section + "_" + name], "simultaneous conditions")
        labels = (
            ("depth", "y", "z")
            if peg
            else ("insert_xy", "cap_xy", "cap_z", "free_insert", "free_cap")
        )
        for idx, key in enumerate(labels):
            cases = [
                i
                for i in range(begin, len(ok) + 1)
                if not ok[i - 1][idx] and ok[i - 1].count(False) == 1
            ]
            best = min(cases, key=lambda i, idx=idx: values[i - 1][idx], default=None)
            require(number(best) == report[section + "_only_" + key], "sole remaining condition")
            if best and idx < 3:
                require(
                    float(report[section + "_" + key + "_mm"]) == values[best - 1][idx] * 1000,
                    "excess in millimetres",
                )
    return ok


def replay_job(row):
    fields = ("unit", "stage", "task", "policy", "arm", "version", "record", "outcome")
    job = {key: row[key] for key in fields}
    job.update({key: int(row[key]) for key in ("seed", "steps", "case", "repeat", "index")})
    job["milestones"] = " ".join(
        name + "=" + row["step_" + name] for name in TAGS[row["task"]] if row["step_" + name]
    )
    return job


def replays(home=HERE, *, on_test=None, repeats=None):
    directory = home / "replay"
    rows = [
        r
        for r in table(home / "results/trials.csv")
        if r["distinct"] == "1" and r["outcome"] != "interrupted"
    ]
    output = {}
    binding = {
        "jobs": digest([replay_job(row) for row in rows]),
        "registration": digest(read(home / "registration.json")),
        "result": digest(read(home / "receipts/result.json")),
        "count": len(rows),
        "steps": sum(int(row["steps"]) for row in rows),
    }
    for mode in ("physics", "policy"):
        meta = read(directory / (mode + ".json"))
        blob = directory / (mode + ".jsonl.xz")
        data = directory / ("geometry.csv" if mode == "physics" else "policy.csv")
        require(
            sha(blob.read_bytes()) == meta["sha256"]
            and sha(data.read_bytes()) == meta["table"]
            and meta["binding"]["mode"] == mode
            and all(meta["binding"][k] == v for k, v in binding.items()),
            "bound replay files",
        )
        records = table(data)
        report = {r["record"]: r for r in records}
        require(len(report) == len(records), "unique replay records")
        visibility = {}
        if mode == "physics":
            path = directory / "visibility.csv"
            require(sha(path.read_bytes()) == meta["summary"]["visibility"], "visibility table")
            diagnostics = table(path)
            visibility = {r["record"]: r for r in diagnostics}
            require(len(visibility) == len(diagnostics), "unique diagnostics")
        count = Counter()
        with lzma.open(blob, "rt") as stream:
            for t, line in zip_longest(rows, stream):
                require(line and t and len(line) < 8 * 1024**2, "episode coverage")
                name, detail = json.loads(line)
                require(name == t["record"], "replay identity")
                if mode == "physics":
                    require(
                        int(t["steps"]) + 1 == detail["states"], "one state per command plus reset"
                    )
                    count["states"] += detail["states"]
                    if t["stage"] == "test":
                        row = report.pop(name)
                        flags = conditions(t, detail["values"], row)
                        if on_test:
                            on_test(t, flags, row)
                        count["test_trajectories"] += 1
                    elif t["stage"] == "fork" and t["arm"] != "anchor":
                        r = visibility.pop(name)
                        channel = detail["channel"]
                        own = readings(channel)
                        require(
                            number(own) == r["dedicated_flag"] and t["own"] == r["flag"],
                            "dedicated channel flag",
                        )
                        paired = t["probe"] == channel["status"] == "matched"
                        require(int(r["paired"]) == paired, "matched observers")
                        count["investigated"] += 1
                        count["paired"] += paired
                        count["recovered"] += paired and int(r["events"]) == 0 and own is not None
                        count["changed"] += paired and bool(t["own"]) and t["own"] != number(own)
                else:
                    repeat = report.pop(name)
                    require(
                        repeat["repeat_digest"] == detail["digest"]
                        and repeat["match"] == str("new" not in detail)
                        and all(repeat[k] == str(v) for k, v in replay_job(t).items()),
                        "policy delta",
                    )
                    if repeats is not None:
                        require(name not in repeats, "distinct policy results")
                        repeats[name] = (detail, repeat)
                    count["match"] += int("new" not in detail)
                    if "new" in detail:
                        replay = detail["new"]
                        require(digest(replay) == detail["digest"], "new episode hash")
                        native = replay["success"]
                        same = digest(replay["episode"]["actions"]) == t["motion"]
                    else:
                        native = t["success"] == "1"
                        same = True
                    require(same == (repeat["commands"] == "same_commands"), "same action sequence")
                    count["same_success"] += int(native == (t["success"] == "1"))
                    count[repeat["commands"]] += 1
                    count["same_prefix_states"] += int(repeat["same_prefix_states"] == "True")
        require(
            not report
            and not visibility
            and all(count[k] == v for k, v in meta["summary"].items() if k != "visibility"),
            "replay report",
        )
        output[mode] = dict(count)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="also stream and check every archive")
    parser.add_argument(
        "--replays", action="store_true", help="also check independent replay tables"
    )
    args = parser.parse_args()
    result = verify()
    repeats = {} if args.raw and args.replays else None
    if args.replays:
        result["replay"] = replays(repeats=repeats)
    if args.raw:
        result["raw"] = raw(repeats=repeats)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
