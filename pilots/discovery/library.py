"""Model-selected, verbatim inclusion of visible helpers from another task."""

import hashlib
import json
import re
import subprocess
import sys
from functools import lru_cache

from search.program import functions

from . import _library, contrast, evolution, program, prompts
from . import design as d

ARMS = ("contrast", "library")
MODES = ("library", "compare-library")
DIRECTIVE = re.compile(r"^#\s*USE\s*:\s*(.*)$")
LEGEND = """If reported, helper_steps lists step counts for exact shared definitions
on one training layout (zero-based helper_layout), ordered V=0 then V=1. Null means unverified.
A call can be incidental. Check whether commands and outcomes changed."""
INCLUDE = """Optional code library. Only the complete peer source in this request is eligible.
You decide whether to reuse any of its helpers. To ask for verbatim definitions,
use the same source ID in TRANSFER and put this extra comment before the code:
# USE: source-ID | helper_a,helper_b
Replace the ID and names. The available names and any dependencies automatically
included are listed below. Do not define those names yourself. Call the requested
helpers in V=1 only. They share your robot, mem, V and trace. The combined program
must still fit 24 KiB. No import statements. To rewrite an idea yourself or skip
this feature, omit the USE comment. The directive is valid only on this turn."""


def parse(text, names=()):
    """Bound syntax analysis independently of the policy worker."""
    raw = text.encode()
    if len(raw) > 24576:
        raise ValueError("Helper source exceeds 24 KiB")
    try:
        job = subprocess.run(
            [sys.executable, "-IBS", _library.__file__, *names],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            timeout=8,
            check=True,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Unable to inspect helper definitions") from exc
    return json.loads(job.stdout)


@lru_cache(maxsize=64)
def definitions(text):
    return parse(text)


def menu(slot, rows):
    cards = prompts.donor_cards(slot, rows)
    if not cards:
        return None, {}
    name = cards["one_source"]["id"]
    row = rows[name]
    d.check(
        row["task"] != slot.key
        and row["versions"]
        and row["text"] == cards["one_source"]["source"],
        "full admitted example from another task",
    )
    return name, definitions(row["text"])


def request(slot, rows):
    name, available = menu(slot, rows)
    offer = None
    if slot.context == "library" and available:
        candidates = {key: definition["needs"] for key, definition in available.items()}
        offer = {"id": name, "helpers": candidates}
    instruction = INCLUDE + "\n" + prompts.compact(offer) if offer else ""
    req = contrast.request(slot, rows, helper_note=LEGEND, include=instruction)
    if offer and not req["abridged"]:
        text = req["body"]["messages"][-1]["content"]
        d.check(
            instruction in text and prompts.compact(rows[name]["text"]) in text,
            "actual exposed code",
        )
        req["library"] = offer
    return req


def chosen(text):
    declarations = []
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            break
        match = DIRECTIVE.fullmatch(line.strip())
        if match:
            declarations.append(match.group(1))
    if not declarations:
        return None
    if len(declarations) != 1:
        raise ValueError("Use one USE header or omit it")
    source, sep, names = declarations[0].partition("|")
    requested = [s.strip() for s in names.split(",")]
    if not sep or not source.strip() or not all(requested) or len(requested) != len(set(requested)):
        raise ValueError("Expected # USE: source-ID | name1,name2")
    return source.strip(), requested


def sha(source):
    return hashlib.sha256(source.encode()).hexdigest()


def include(text, slot, rows, req, choice):
    name, requested = choice
    offer = req.get("library") or {}
    if slot.context != "library" or req["abridged"] or name != offer.get("id"):
        raise ValueError("USE requires the full peer program offered on this turn")
    actual, catalog = menu(slot, rows)
    if (
        name != actual
        or not set(requested) <= set(catalog).intersection(offer["helpers"])
        or prompts.compact(rows[name]["text"]) not in req["body"]["messages"][-1]["content"]
    ):
        raise ValueError("Select only the listed peer helpers")
    claim = program.notes(text).get("transfer", "")
    source, _, why = claim.partition("|")
    if name != source.strip() or not why.strip():
        raise ValueError("TRANSFER must attribute the USE source and specify a change")
    wanted = set(requested)
    for symbol in requested:
        wanted.update(catalog[symbol]["needs"])
    if len(wanted) > 60:
        raise ValueError("The helper observer supports 60 definitions")
    added = {n: sha(v["source"]) for n, v in catalog.items() if n in wanted}
    merged = text + "".join("\n" + catalog[n]["source"] + "\n" for n in added)
    return merged, {
        "source": name,
        "requested": requested,
        "included": added,
        "reply": sha(text),
        "program": sha(merged),
    }


def family(slot, generation, rows, req):
    """Keep the original provider packet unchanged. Admit the entire assembled source."""
    previous = [rows[n] for n in slot.history()]
    if generation is None or generation["finish_reason"] != "stop":
        return evolution.family(slot, generation, previous)
    text = functions(generation["source"])
    try:
        choice = chosen(text)
        if not choice:
            return evolution.family(slot, generation, previous)
        merged, metadata = include(text, slot, rows, req, choice)
    except ValueError as exc:
        row = evolution.family(slot, None, previous)
        row.update(text=text, claims=program.notes(text), problem=str(exc))
        return row
    row = evolution.family(slot, {**generation, "source": merged}, previous)
    row["claims"] = program.notes(text)
    row["link"] = metadata
    if row["text"] != merged:
        row.update(
            versions=[],
            code={},
            problem="Use a complete program with no nested fences or leading blank lines",
        )
        return row
    if row["versions"]:
        compiled = definitions(row["text"])
        original = definitions(rows[metadata["source"]]["text"])
        if any(
            n not in compiled
            or sha(compiled[n]["source"]) != h
            or compiled[n]["needs"] != original[n]["needs"]
            for n, h in metadata["included"].items()
        ):
            row.update(
                versions=[],
                code={},
                problem="A receiver binding changed the linked helper dependencies",
            )
    return row


def shared(slot, rows, row):
    """The control may copy helpers verbatim too. Use precisely the same matching rule."""
    name = row["reuse"]["full_example"]
    if not name or not row["versions"]:
        return {}
    donor, catalog = menu(slot, rows)
    d.check(name == donor, "observed peer")
    actual = definitions(row["text"])
    earlier = [rows[n]["text"] for n in slot.history()]
    return {
        fn: {
            "sha256": sha(v["source"]),
            "source_lines": [v["start"], v["end"]],
            "lines": [actual[fn]["start"], actual[fn]["end"]],
            "new": not any(v["source"] in prev for prev in earlier),
        }
        for fn, v in catalog.items()
        if fn in actual and actual[fn]["source"] == v["source"]
    }
