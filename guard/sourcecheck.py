"""Audit policy bytes and prompt pairs as data, without importing the controller stack."""

import ast
import hashlib
import json
import lzma
from collections import Counter
from pathlib import Path

from . import planning
from .scoring import require

HERE = Path(__file__).resolve().parent


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def read(path):
    item = json.loads(path.read_bytes())
    require(item.pop("checksum", None) == digest(item), "checksum " + path.name)
    return item


def compressed(path):
    with lzma.open(path, "rt", encoding="utf-8") as file:
        return json.load(file)


def policy(source):
    return "candidate:" + hashlib.sha256(source.encode()).hexdigest()


def literal(path, name):
    """Read trusted source constants. Generated code is only compared as strings."""
    for node in ast.parse((HERE.parent / path).read_bytes()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing {name}")


DRIVER = literal("search/program.py", "DRIVER")
POINT = literal("guard/branch.py", "POINT")
SWITCH = literal("guard/branch.py", "SWITCH")
EXCEPTIONS = literal("evaluator/protocol.py", "EXCEPTIONS")


def assemble(parent, span, proposed):
    """Reconstruct both byte strings from a recorded definition and the original."""
    require(parent.endswith(DRIVER) and DRIVER.count(POINT) == 1, "original driver")
    raw = parent.removesuffix(DRIVER)
    lines = raw.splitlines(keepends=True)
    lo, hi = span
    require(
        1 <= lo <= hi <= len(lines)
        and lines[lo - 1].startswith("def perceive")
        and proposed.startswith("def perceive")
        and proposed.endswith("\n"),
        "perception offsets",
    )
    lines[lo - 1 : hi] = [proposed]
    direct = "".join(lines) + DRIVER
    guarded = (
        proposed + "\n_when_missing = perceive\n\n" + raw + DRIVER.replace(POINT, SWITCH + POINT)
    )
    return direct, guarded


def fixed(lock, archive):
    originals = HERE.parent / "recovery/confirmation/programs"
    before = (originals / "parent.py.txt").read_text()
    edited = (originals / "subset.py.txt").read_text()
    direct, guarded = assemble(before, archive["span"], archive["definition"])
    require(
        direct == edited
        and archive["sources"] == {"parent": before, "open": direct, "guard": guarded}
        and {k: policy(v) for k, v in archive["sources"].items()} == lock["policies"],
        "fixed policy bytes",
    )


def normalized(text):
    return "\n".join(text.strip().splitlines()) + "\n"


def proposal(original, span, frame, record, call, mapping):
    """Require the model's actual lines and exact old motion definitions."""
    text = frame["source"] if frame else ""
    if call["status"] == "accepted":
        part = record["definition"]
        require(
            frame["finish_reason"] == "stop" and part in normalized(text),
            "verbatim perception",
        )
        direct, guarded = assemble(original, span, part)
        require(
            (policy(direct), policy(guarded)) == (call["plain"], call["guarded"]),
            "policy pair",
        )
    else:
        require(
            record["definition"] is None and not call["plain"] and not call["guarded"],
            "unavailable policy",
        )
    i = call["round"]
    rules = ("open", "wrapped") if call["arm"] == "open" else ("focused",)
    for rule in rules:
        require(
            mapping[f"{rule}{i}"]["policy"] == call["plain" if rule == "open" else "guarded"],
            "evaluated form",
        )


def calls(lock, enrollment, repairs, parents, archive):
    """Pair every call to its slot. Check the prompt and the only allowed difference."""
    order = [(r["slot"], r["round"], arm) for r in enrollment["schedule"] for arm in r["order"]]
    require(order == [(r["slot"], r["round"], r["arm"]) for r in repairs["calls"]], "call order")
    proposals = {d["slot"]: d["proposals"] for d in repairs["decisions"]}
    shared = {}
    counts = {arm: Counter() for arm in planning.ARMS}
    usage = {arm: Counter() for arm in planning.ARMS}
    for call, entry in zip(repairs["calls"], archive["records"], strict=True):
        s, arm = call["slot"], call["arm"]
        req, resp = entry["request"], entry["response"]
        src = parents[s]
        body = req["body"]
        require(
            req
            == {"slot": s, "arm": arm, "round": call["round"], "parent": policy(src), "body": body}
            and len(json.dumps(body).encode()) == call["bytes"]
            and digest(req) == call["request"] == resp["request"]
            and digest(body) == enrollment["prompts"][str(s)][arm],
            "request match",
        )
        message = body["messages"][-1]
        scope = lock["scope"][arm]
        require(message["content"].endswith(scope), "specified scope")
        former = {**message, "content": message["content"].removesuffix(scope)}
        base = {**body, "messages": [*body["messages"][:-1], former]}
        require(shared.setdefault(s, base) == base, "matched prompts")
        frame = resp["generation"]
        actual = (
            None
            if frame is None
            else {k: frame[k] for k in ("input_tokens", "output_tokens", "seconds")}
        )
        require(actual == call["usage"], "call charges")
        proposal(src, archive["spans"][str(s)], frame, entry, call, proposals[s])
        counts[arm][call["status"]] += 1
        usage[arm].update(slots=1)
        if call["origin"] == "live":
            usage[arm].update(calls=1, request_bytes=call["bytes"])
            if frame:
                require(
                    frame["model"] == lock["model"]
                    and 0 <= frame["output_tokens"] <= lock["max_tokens"],
                    "model",
                )
        if actual is None:
            usage[arm].update(unknown=1)
        else:
            usage[arm].update(actual)
    totals = sum(usage.values(), Counter())
    require(
        {k: v for k, v in totals.items() if k != "seconds"}
        == {k: v for k, v in repairs["usage"].items() if k != "seconds" and v}
        and abs(totals["seconds"] - repairs["usage"].get("seconds", 0)) < 1e-6
        and dict(sum(counts.values(), Counter())) == repairs["status"]
        and shared.keys() == set(enrollment["selected"]),
        "proposal accounting",
    )
    return {arm: {"status": dict(counts[arm]), "usage": dict(usage[arm])} for arm in planning.ARMS}
