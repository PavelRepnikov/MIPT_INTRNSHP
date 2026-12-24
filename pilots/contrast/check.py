"""Independent, standard-library-only verification. Never run a model response."""

import argparse
import hashlib
import json
import lzma
import math
import sys
import tarfile
from collections import Counter
from itertools import batched, zip_longest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__" and not __package__:
    sys.path.append(str(HERE.parent))

from retention import check as core

read, table, digest, sha = core.read, core.table, core.digest, core.sha
require, signed, clean, stamp = core.require, core.signed, core.clean, core.stamp
number, observe, rebuild_repeat = core.number, core.observe, core.rebuild_repeat
TAGS, ALLOWED, FAULTS = core.TAGS, core.ALLOWED, core.FAULTS
ARMS = ("standard", "paired")
PHASES = ("fork", "validation", "test")
SIZES = dict(zip(PHASES, (6, 12, 128), strict=True))


def controller(text, v, archived):
    if archived:
        return core.controller(text, v)
    prefix = (
        f"V = {v}\nmem = {{}}\n__note = ()\ndef trace(*values):\n"
        "    global __note\n"
        "    __note = ((values if len(values) >= 3 else (255,2,2)) "
        "if values and values[0] == 255 else "
        "(__note if __note and __note[0] == 255 else values))\n"
    )
    return "candidate:" + sha((prefix + clean(text)).encode())


def design(home):
    lock = read(home / "registration.json")
    d = lock["design"]
    require(d["study"] == "deepseek-contrast-01" and tuple(d["arms"]) == ARMS, "design")
    archive = read(home / "archive.json")
    require(digest(archive) == d["archive"], "registered archive")
    cards = {c["case"]: c for c in archive["cases"]}
    require(len(d["order"]) == len(set(d["order"])) == len(d["units"]) == len(cards) == 10, "units")
    starts = []
    ledger = []
    seen = Counter()
    for path in d["order"]:
        u = d["units"][path]
        require(path == f"case-{u['case']:02}/repeat-{u['repeat']:02}", "unit ID")
        case, donor = cards[u["case"]], cards[u["donor"]]
        require(
            u["task"] == case["task"] != donor["task"]
            and u["repeat"] == case["repeat"] == donor["repeat"],
            "donor and family",
        )
        for stage, n in SIZES.items():
            group = u["panels"][stage]
            require(len(group) == n and all(128 <= s < 2**31 for s in group), "panel")
            starts.extend(group)
        arms = u["pairs"][0]["names"]
        seen[u["task"], arms["paired"]] += 1
        for i, (letters, p) in enumerate(zip(("CD", "FE", "GH"), u["pairs"], strict=True), 1):
            require(
                p["turn"] == i
                and p["send"] == list(letters)
                and p["names"] == {k: chr(ord(arms[k]) + 2 * (i - 1)) for k in ARMS}
                and sorted(p["names"].values()) == sorted(letters),
                "paired assignment",
            )
            ledger.extend(path + "/requests/" + n for n in p["send"])
    require(
        seen["peg", "C"] == seen["assembly", "D"] and sorted(seen.values()) == [2, 2, 3, 3],
        "balance",
    )
    require(ledger == d["ledger"] and len(set(ledger)) == d["request_cap"] == 60, "budget")
    require(len(starts) == len(set(starts)) == 1460, "separate panels")
    return lock, cards


def score(panel, phase):
    outcomes = [x["result"] for x in panel]
    require(len(outcomes) == SIZES[phase] and set(outcomes) <= ALLOWED, "complete scores")
    return outcomes.count("success"), -sum(x in FAULTS for x in outcomes)


def ranks(rows):
    return {
        v["name"]: (*score(v["train"], "fork"), r["turn"], -v["v"])
        for r in rows.values()
        for v in r["versions"]
    }


def select(rows, val):
    pool = {k: r for k, r in rows.items() if r["arm"] != "anchor"}
    options = ranks(pool)
    require(options.keys() == val.keys(), "complete validation pool")
    key = {n: (*score(val[n], "validation"), *s) for n, s in options.items()}
    new = {
        a: max((n for n in options if rows[n[0]]["arm"] == a), key=key.get, default=None)
        for a in ARMS
    }
    return {"new": new, "initial": dict.fromkeys(ARMS, "B.0")}


def sample(t):
    entry = {"steps": t["steps"]}
    if t.get("hand"):
        entry["hand"] = t["hand"][:3] + t["hand"][3:][-2:]
    if values := t.get("readings"):
        entry["readings"] = values[:4] if isinstance(values, list) else values
    return entry


def message(req, prior, donor):
    """Independently recover every example and both proposed message hashes."""
    alias = {k: chr(66 + r["turn"]) for k, r in prior.items()}
    require(req["aliases"] == alias, "own earlier turns")
    names = {alias[k]: r for k, r in prior.items()}
    pool = {f"{name}.{v['v']}": v for name, r in names.items() for v in r["versions"]}
    leader = max(ranks(prior), key=ranks(prior).get)
    local = alias[leader[0]] + leader[1:]
    require((req["leader"], req["local"]) == (leader, local), "training leader")
    body = req["body"]
    instruction, user = body["messages"]
    prefix, delimiter, tail = user["content"].partition("\n\nExamples\n")
    raw, split, sources = tail.partition("\n\nSource ")
    given = json.loads(raw)
    require(
        delimiter and split and sources.endswith("\n\nRecommended parent\n" + local), "delimiters"
    )
    history = json.loads(
        prefix.split("\n\nLocal experiments\n", 1)[1].split("\n\nOther task\n", 1)[0]
    )
    require([c["id"] for c in history] == sorted(names), "complete prior chronology")
    shown = {v["id"]: v for c in history for v in c["versions"]}
    require(shown.keys() == pool.keys(), "only local versions")
    for n, v in pool.items():
        h = "".join(
            str(int(s["hold"] is not None and t["result"] not in FAULTS))
            for t, s in zip(v["train"], v["signals"], strict=True)
        )
        codes = {
            "interrupted": "I",
            "success": "S",
            **{k: "E" for k in FAULTS if k != "interrupted"},
        }
        results = "".join(codes.get(t["result"], "M") for t in v["train"])
        require((shown[n]["H"], shown[n]["results"]) == (h, results), "motion and native labels")
        if n[0] not in "AB":
            for key, field in zip("RWL", ("run", "witness", "effect"), strict=True):
                value = "".join(number(s["self"][field]) or "?" for s in v["signals"])
                require(shown[n][key] == value, "reported timeline")
            events = [r["self"] for r in v["signals"]]
            require(
                shown[n]["at"] == [[e["run_at"], e["witness_at"], e["effect_at"]] for e in events],
                "reported event indices",
            )
            require(
                shown[n]["checks"] == [[e["samples"], e["after_checks"]] for e in events],
                "reported sample counts",
            )
    latest = max(n[0] for n in pool)
    parent = names[latest]["base"]
    base = alias[parent[0]] + parent[1:]
    require(req["latest"] == latest and req["base"] == base, "sample parent and revision")
    available = {k: r["text"] for k, r in names.items() if r["versions"]}
    available["X"] = donor["cards"]["B"]["text"]
    require(
        set(req["shown"]) <= set(available) and local[0] in req["shown"], "local and donor sources"
    )
    pieces = []
    for k in req["shown"]:
        text = available[k]
        if k in req["cuts"]:
            half = (16000, 8000, 4000, 1600, 512)[req["level"] - 6] // 2
            text = text[:half] + "\n[... source omitted ...]\n" + text[-half:]
        pieces.append(k + (" (excerpt)" if k in req["cuts"] else "") + "\n" + text)
    require(
        sources == "\n\nSource ".join(pieces) + "\n\nRecommended parent\n" + local, "visible code"
    )

    def change(items):
        encoded = json.dumps(items, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        text = prefix + delimiter + encoded + split + sources
        return {**body, "messages": [instruction, {**user, "content": text}]}

    require(digest(change({})) == req["common"], "common context")
    baseline, paired = (req["sample"][arm] for arm in ARMS)
    require(
        0 < paired["tokens"] <= baseline["tokens"] <= 24000
        and 0 < paired["size"] <= baseline["size"] <= 12,
        "matched budgets",
    )
    n = 2 if req["level"] <= 4 else 1
    expected = {}
    for k in pool:
        if k[0] in (latest, local[0]):
            h = shown[k]["H"]
            order = [h.index(c) + 1 for c in "10" if c in h]
            order.extend(i for i in range(1, 7) if i not in order)
            expected[k] = sorted(map(str, order[:n]))
    require(expected == baseline["indices"], "within-version samples")
    if req["fallback"]:
        require(paired == baseline, "ordinary fallback")
    else:
        indices = paired["indices"]
        children = [k for k in indices if k[0] == latest]
        require(
            children
            and set(indices) == {base, *children}
            and set(indices[base]) == set().union(*(indices[k] for k in children)),
            "whole pairs on identical starts",
        )
        for key, positions in indices.items():
            for i in positions:
                require(
                    pool[key]["train"][int(i) - 1].get("hand")
                    and shown[key]["results"][int(i) - 1] in "SM",
                    "eligible paired example",
                )
    for arm, meta in req["sample"].items():
        items = {}
        for k, pos in sorted(meta["indices"].items()):
            require(pos == sorted(set(pos)) and set(pos) <= set("123456"), "layout indices")
            items[k] = {i: sample(pool[k]["train"][int(i) - 1]) for i in pos}
        require(
            sum(map(len, items.values())) == meta["size"] and digest(change(items)) == meta["hash"],
            "alternate sample hash",
        )
        if arm == req["arm"]:
            require(
                given == items
                and body == change(items)
                and req["input_estimate"] == meta["tokens"],
                "actual delivered examples",
            )
    return leader


def programs(path, unit, cards, rows, files, bill, call_index):
    case = cards[unit["case"]]
    require(case["task"] == unit["task"] and set(rows) == set("ABCDEFGH"), "source pool")
    for k in "AB":
        row = rows[k]
        source = case["cards"][k]
        require(
            row["arm"] == "anchor"
            and row["text"] == source["text"]
            and row["turn"] == ("AB".index(k) - 1)
            and [(v["v"], v["policy"]) for v in row["versions"]]
            == [(v["v"], v["policy"]) for v in source["variants"]],
            "archived policies",
        )
    for pair in unit["pairs"]:
        views = []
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
            prior = {
                i: r for i, r in rows.items() if r["turn"] < turn and r["arm"] in (arm, "anchor")
            }
            leader = message(req, prior, cards[unit["donor"]])
            actual = {
                f"{req['aliases'][i]}.{v['v']}": v["name"]
                for i, r in prior.items()
                for v in r["versions"]
            }
            declared = actual.get(row["reports"]["parent"])
            require(
                row["parent"] == leader
                and row["declared"] == declared
                and row["base"] == (declared or leader),
                "reference for comparison",
            )
            body = req["body"]
            views.append((req["common"], req["sample"]))
            require(
                len(json.dumps(body).encode()) <= 112 * 1024
                and body["model"] == "deepseek-flash"
                and body["max_tokens"] == 6144
                and body["temperature"] == 0.6
                and body["thinking"] == {"type": "disabled"}
                and body["stream"] is False
                and [m["role"] for m in body["messages"]] == ["system", "user"],
                "model configuration",
            )
            gen = answer["generation"]
            require((clean(gen["source"]) if gen else "") == row["text"], "unaltered answer")
            log = call_index[path, k]
            require(
                log["arm"] == arm
                and log["recommended"] == leader
                and log["base"] == row["base"]
                and log["response"] == digest(answer)
                and int(log["versions"]) == len(row["versions"])
                and log["context"] == digest(body)
                and log["common"] == req["common"]
                and int(log["samples"]) == req["sample"][arm]["size"],
                "call table",
            )
            bill["reservations"] += 1
            if gen:
                bill["replies"] += 1
                for field in ("input_tokens", "output_tokens"):
                    bill[field] += gen[field]
                    require(int(log[field]) == gen[field], "reported usage")
                bill["input_mismatches"] += req["input_estimate"] != gen["input_tokens"]
                require(not row["versions"] or gen["finish_reason"] == "stop", "complete answer")
            else:
                require(not row["versions"], "absent reply")
        if pair["turn"] == 1:
            require(views[0] == views[1], "only starting example selection differs")
    for k, row in rows.items():
        require(row["name"] == k and row["task"] == unit["task"], "program ID")
        if row["arm"] != "anchor":
            expected = [] if row["problem"] else list(range(row["code"]["variants"]))
            require([v["v"] for v in row["versions"]] == expected, "admitted variants")
        for v in row["versions"]:
            require(
                v["name"] == f"{k}.{v['v']}"
                and v["v"] in (0, 1, 2)
                and controller(row["text"], v["v"], row["arm"] == "anchor") == v["policy"],
                "executed controller",
            )


def result(test, picks):
    require(
        set(test) == (set(picks["new"].values()) | set(picks["initial"].values())) - {None},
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
            "standard": sum(first),
            "paired": sum(second),
            "gain": paired[False, True],
            "loss": paired[True, False],
        }
    return summary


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
                ):
                    require(
                        t[dest] == ("" if mark[key] is None else str(mark[key])), "training signals"
                    )
                if mark["self"] is not None:
                    for field, value in mark["self"].items():
                        require(t[field] == number(value), "training self report")
                else:
                    require(r["arm"] == "anchor" and t["status"] == "archive", "legacy archive")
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


def allocation_test(units, results):
    """Independently reassign the observed stream totals, conditioning on task balance."""
    paths = sorted(units)
    require(len(paths) == 10 and units.keys() == results.keys(), "ten randomized pairs")
    first = []
    observed = {}
    streams = []
    for p in paths:
        paired_first = units[p]["pairs"][0]["names"]["paired"] == "C"
        r = results[p]["new"]
        standard, paired = r["standard"], r["paired"]
        observed[p] = paired - standard
        if paired_first:
            first.append(p)
        streams.append((standard, paired) if paired_first else (paired, standard))
    distribution = Counter()
    for mask in range(1 << 10):
        if mask.bit_count() != 5:
            continue
        indices = [(mask >> j) & 1 for j in range(10)]
        if sum(i for p, i in zip(paths, indices, strict=True) if units[p]["task"] == "peg") not in (
            2,
            3,
        ):
            continue
        total = sum(pair[i] - pair[1 - i] for pair, i in zip(streams, indices, strict=True))
        distribution[total] += 1
    delta = sum(observed.values())
    require(
        distribution.total() == 200 and delta in distribution and len(first) == 5,
        "exact assignments",
    )
    tail = sum(v for k, v in distribution.items() if abs(k) >= abs(delta))
    return {
        "units": 10,
        "observed": delta,
        "paired_first": first,
        "distribution": {str(k): v for k, v in sorted(distribution.items())},
        "allocations": 200,
        "extreme": tail,
        "two_sided_p": tail / 200,
    }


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
                    for k in ("standard", "paired", "gain", "loss", "n")
                }
                require(
                    primary == item["primary"]
                    and primary["n"] == 1280
                    and item["by_unit"] == results,
                    "primary result",
                )
            previous = digest(item)
    require(not by_key and set(files) == expected and book["head"] == previous, "complete journal")
    assignment = allocation_test(d["units"], results)
    require(assignment["observed"] == primary["gain"] - primary["loss"], "paired net change")
    return {
        "primary": primary,
        "assignment": assignment,
        "usage": bills,
        "assigned": len(trials),
        "distinct": len({t["record"] for t in trials}),
        "layouts": len(starts),
        "changed": sum(int(x["changed"]) for x in calls),
    }


def indicators(notes):
    """Derive timing by set operations on all explicit 255 events."""
    status = "missing"
    signals = {k: None for k in ("run", "witness", "effect", "run_at", "witness_at", "effect_at")}
    counts = dict.fromkeys(("samples", "checks", "after_checks"), 0)
    if notes and notes["status"] != "matched":
        status = notes["status"]
    elif notes:
        tagged = [t for t in notes["events"] if t[1] == 255]
        if tagged:
            status = "invalid"
            if all(x in (-1, 0, 1) for t in tagged for x in t[2:4]):
                status = "matched"
                for label, key, j in (
                    ("run", "samples", 2),
                    ("witness", "checks", 3),
                    ("effect", "after_checks", 3),
                ):
                    eligible = tagged
                    if label == "effect":
                        when = signals["run_at"]
                        eligible = [] if when is None else [e for e in tagged if e[0] > when]
                    positives = {e[0] for e in eligible if e[j] == 1}
                    counts[key] = sum(e[j] >= 0 for e in eligible)
                    signals[label + "_at"] = min(positives, default=None)
                    if counts[key]:
                        signals[label] = int(bool(positives))
    return {"status": status, **counts, **signals}


def packet(row, item, start_hashes, prior, repeats=None):
    require(digest(item) == row["record"], "raw episode hash")
    bind = item["binding"]
    require(
        bind["previous"] == prior
        and bind["stage"] == row["stage"]
        and bind["task"] == row["task"]
        and bind["policy"] == row["policy"]
        and bind["seed"] == int(row["seed"])
        and bind["probe"] is True,
        "raw binding",
    )
    result = item["result"]
    report = indicators(result and result["notes"])
    if row["arm"] == "anchor":
        report = {**dict.fromkeys(report), "status": "archive"}
    require(all(row[k] == number(v) for k, v in report.items()), "self measurements on all panels")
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
    events = notes["events"]
    steps = [e[0] for e in events]
    require(
        steps == sorted(set(steps))
        and all(
            len(e) == 8
            and type(e[0]) is int
            and 0 <= e[0] < len(actions)
            and 1 <= e[1] <= 255
            and all(math.isfinite(x) and abs(x) <= 1024 for x in e[2:])
            for e in events
        )
        and (not events or notes["status"] == "matched"),
        "raw diagnostic packets",
    )
    require(
        row["seconds"] == number(episode["elapsed_s"])
        and row["policy_s"] == number(episode["policy_s"]),
        "original timing",
    )
    physical = digest([result["simulator"], row["layout"], episode["state_hashes"][0]])
    first = (physical, row["reset"])
    require(start_hashes.setdefault(row["seed"], first) == first, "same start on each layout")


def raw(home=HERE, *, repeats=None, on_episode=None):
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
            and index["phase"] == phase
            and index["study"] == "deepseek-contrast-01",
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
                        row, item = packets.pop(name), signed(content)
                        packet(row, item, initial, journal[phase + ".json"]["previous"], repeats)
                        if on_episode is not None:
                            on_episode(row, item["result"])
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


def unpack(row, detail, temporal, goal):
    frames = bytes.fromhex(detail["frames"])
    labels = [k for k in TAGS[row["task"]] if k != "lost_insert"]
    require(
        len(frames) == int(row["steps"]) == detail["states"] - 1
        and all(x < 2 ** len(labels) for x in frames),
        "valid physical masks",
    )
    times = {k: int(row[k]) if row[k] else None for k in ("run_at", "witness_at", "effect_at")}
    require(all(number(t) == temporal[k] for k, t in times.items()), "timeline synchronized")
    names = ("near", "grasp", "lift", "next", "second_near", "second_grasp", "second_lift")
    start = times["run_at"]
    end = times["effect_at"]
    for bit, label in enumerate(labels):
        present = {i for i, f in enumerate(frames, 1) if f & (1 << bit)}
        require(number(min(present, default=None)) == row["step_" + label], "first physical event")
        if label == "first_piece_assembled":
            exact = {i for i, flags in enumerate(goal, 1) if flags[0] and flags[3]}
            require(present == exact, "assembly and release")
            loss = None
            if exact:
                loss = next((i for i in range(min(exact), len(goal) + 1) if i not in exact), None)
            require(number(loss) == row["step_lost_insert"], "first placement loss")
        suffix = "_" + names[bit]
        expected = {
            k.removesuffix("_at") + suffix: (int(t in present) if t else None)
            for k, t in times.items()
        }
        expected["steps" + suffix] = len(present)
        expected["after_run" + suffix] = (
            int(any(i > start for i in present)) if start is not None else None
        )
        expected["new_after_run" + suffix] = (
            int(bool(present) and min(present) > start) if start is not None else None
        )
        expected["by_effect" + suffix] = (
            int(any(start < i <= end for i in present)) if end is not None else None
        )
        require(
            all(temporal[k] == number(v) for k, v in expected.items()), "physical timing features"
        )


def coverage(row, spec, trace, reach):
    sites = spec["sites"]
    status = trace["status"]
    require(
        status == reach["status"]
        and reach["shadow"] == spec["variants"][row["version"]]
        and int(reach["eligible"]) == spec["eligible"]
        and int(reach["sites"]) == len(sites)
        and status in ("matched", "diverged", "unavailable"),
        "observer provenance",
    )
    changes = trace["changes"]
    if status != "matched" or int(row["steps"]) == 0:
        require(not changes and not reach["hit"], "excluded observer")
        return
    require(changes and changes[0][0] == 0, "first measured step")
    seen = set()
    prior = -1
    word = None
    for t, bits in changes:
        x = int(bits, 16)
        require(
            prior < t < int(row["steps"]) and word != x and 0 <= x < 2**120 and f"{x:030x}" == bits,
            "canonical coverage changes",
        )
        indices = {i for i in range(120) if x & (1 << i)}
        require(all(i < len(sites) or i >= 108 for i in indices), "allocated bits only")
        seen.update(indices)
        prior, word = t, x
    require(sum(1 << j for j in seen) == int(reach["hit"], 16), "total reach")
    scopes = {
        "edit": {j for j, s in enumerate(sites) if s["kind"] != "trace255"},
        "branch": {j for j, s in enumerate(sites) if s["kind"] in ("then", "else")},
        "report": {j for j, s in enumerate(sites) if s["kind"] == "trace255"},
    }
    for key, pool in scopes.items():
        first = next((i for i, h in changes if any(int(h, 16) & (1 << j) for j in pool)), None)
        require(
            number(first) == reach[key + "_at"] and int(reach[key + "_sites"]) == len(pool),
            "first executed line",
        )
        if key != "report":
            require(int(reach[key + "_hit"]) == len(seen & pool), "executed sites")


def batches(folder, mode, meta, rows):
    blobs = {p.name for p in folder.glob(mode + "-*.jsonl.xz")}
    for i, (group, part) in enumerate(zip_longest(batched(rows, 384), meta["parts"]), 1):
        require(
            group
            and part
            and part["jobs"] == len(group)
            and part["name"] == f"{mode}-{i:03}.jsonl.xz",
            "replay partition",
        )
        path = folder / part["name"]
        require(
            not path.is_symlink()
            and path.stat().st_size <= 45 * 1024**2
            and sha(path.read_bytes()) == part["sha256"],
            "replay checksum",
        )
        blobs.remove(path.name)
        with lzma.open(path, "rt") as stream:
            for t, line in zip_longest(group, stream):
                require(line and t and len(line) < 8 * 1024**2, "episode coverage")
                name, detail = json.loads(line)
                require(name == t["record"], "replay identity")
                yield t, name, detail
    require(not blobs, "replay inventory")


def replays(home=HERE, *, repeats=None, on_physics=None):
    directory = home / "replay"
    rows = [
        r
        for r in table(home / "results/trials.csv")
        if r["distinct"] == "1" and r["outcome"] != "interrupted"
    ]
    output = {}
    binding = {
        "jobs": digest([core.replay_job(row) for row in rows]),
        "registration": digest(read(home / "registration.json")),
        "result": digest(read(home / "receipts/result.json")),
        "count": len(rows),
        "tables": sha((home / "results/trials.csv").read_bytes()),
        "steps": sum(int(row["steps"]) for row in rows),
    }
    for mode in ("physics", "policy"):
        meta = read(directory / (mode + ".json"))
        data = directory / ("geometry.csv" if mode == "physics" else "policy.csv")
        require(
            sha(data.read_bytes()) == meta["table"]
            and meta["binding"]["mode"] == mode
            and all(meta["binding"][k] == v for k, v in binding.items()),
            "bound replay tables",
        )

        def index(path):
            values = table(path)
            distinct = {r["record"]: r for r in values}
            require(len(values) == len(distinct), "distinct replay rows")
            return distinct

        report = index(data)
        alignment, diagnostics = {}, {}
        if mode == "physics":
            specs = read(directory / "sites.json")
            require(digest(specs) == meta["binding"]["sites"], "source map")
            for key, output_table in (("alignment", alignment), ("reach", diagnostics)):
                path = directory / (key + ".csv")
                require(sha(path.read_bytes()) == meta["summary"][key], "independent telemetry")
                output_table.update(index(path))
        count = Counter()
        for t, name, detail in batches(directory, mode, meta, rows):
            if mode == "physics":
                flags = core.conditions(t, detail["values"], report.pop(name))
                unpack(t, detail, alignment.pop(name), flags)
                count["states"] += detail["states"]
                count["trajectories"] += 1
                require(("reach" in detail) == (t["arm"] != "anchor"), "new programs observed")
                if "reach" in detail:
                    spec = specs[t["unit"]][t["version"][0]]
                    coverage(t, spec, detail["reach"], diagnostics.pop(name))
                    count["shadows"] += 1
                    count["matched"] += detail["reach"]["status"] == "matched"
                if on_physics:
                    on_physics(t, detail)
            else:
                repeat = report.pop(name)
                require(
                    repeat["repeat_digest"] == detail["digest"]
                    and repeat["match"] == str("new" not in detail)
                    and all(repeat[k] == str(v) for k, v in core.replay_job(t).items()),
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
            and not alignment
            and not diagnostics
            and all(
                count[k] == v for k, v in meta["summary"].items() if k not in ("alignment", "reach")
            ),
            "repeat accounting",
        )
        output[mode] = dict(count)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HERE)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--replays", action="store_true")
    args = parser.parse_args()
    audit = verify(args.home)
    summary = read(args.home / "results" / "summary.json")["primary"]
    require(audit["assignment"] == summary["assignment_test"], "published randomization test")
    print("Independent verification", audit, flush=True)
    also = {} if args.raw and args.replays else None
    if args.replays:
        print("Replays", replays(args.home, repeats=also), flush=True)
    if args.raw:
        print("Evidence", raw(args.home, repeats=also), flush=True)


if __name__ == "__main__":
    main()
