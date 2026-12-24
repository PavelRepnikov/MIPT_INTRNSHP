"""Follow the observed exception site through the original and revised programs."""

import argparse
import hashlib
import io
import json
import tempfile
import tokenize
from collections import Counter, defaultdict
from pathlib import Path

from report.diagnostics import _csv, _json

from . import check
from . import protocol as p
from .protocol import require

OUTPUT = p.HERE / "locations"
PHASES = ("perceive", "grasp", "transport", "place")


def lines(source):
    """Identify top-level declarations in accepted definitions, without running any source."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    headers = {}
    for token in tokens:
        if token.type == tokenize.NAME and token.string == "def" and token.start[1] == 0:
            headers[token.start[0]] = next(tokens).string
    require(len(headers) == len(PHASES) and set(headers.values()) == set(PHASES), "four functions")
    active = None
    result = {}
    for i, text in enumerate(source.splitlines(), 1):
        active = headers.get(i, active)
        result[i] = active, text.strip()
    return result


def site(trial):
    return trial["exception"], int(trial["line"] or 0)


def original(diagnostics, assessment, source):
    errors = [r for r in diagnostics if r["outcome"] == "policy_error"]
    observed = set(map(site, errors))
    require(len(observed) == 1, "one observed exception location per parent")
    name, line = key = observed.pop()
    phase, expression = lines(source)[line]
    require(name in check.EXCEPTIONS and phase in PHASES and expression, "parent site")
    recurring = [r for r in assessment if r["outcome"] == "policy_error" and site(r) == key]
    info = {
        "pair": int(errors[0]["pair"]),
        "slot": int(errors[0]["slot"]),
        "phase": phase,
        "exception": name,
        "line": line,
        "line_sha256": hashlib.sha256(expression.encode()).hexdigest(),
        "screen_exceptions": len(errors),
        "recurrences": len(recurring),
        "other_exceptions": sum(r["outcome"] == "policy_error" for r in assessment)
        - len(recurring),
        "other_faults": sum(r["outcome"] in check.ERRORS - {"policy_error"} for r in assessment),
        "missing": sum(r["outcome"] in check.MISSING for r in assessment),
    }
    return info, expression, recurring


def revision(parent, expression, recurring, source, request, before, after, changes):
    code = lines(source)
    matched = [i for i, t in code.items() if t == (parent["phase"], expression)]
    funcs = request["changed"].split()
    touched = parent["phase"] in funcs
    counts = Counter()
    for ref, now, delta in zip(before, after, changes, strict=True):
        require(
            ref["scene"] == now["scene"] == delta["scene"]
            and ref["outcome"] == delta["before"]
            and now["outcome"] == delta["proposed"],
            "source comparison alignment",
        )
        outcome = now["outcome"]
        if ref in recurring:
            if outcome in check.MISSING:
                counts["unobserved"] += 1
            elif outcome in check.ERRORS:
                counts["another_fault"] += 1
                name, line = site(now)
                if outcome == "policy_error" and name == parent["exception"] and line in matched:
                    counts["same_statement_fault"] += 1
            else:
                counts["insertions" if outcome == "success" else "completed_misses"] += 1
                counts["continued"] += int(delta["continuation"])
        if ref["outcome"] not in check.MISSING | check.ERRORS:
            counts["original_clean"] += 1
            counts["clean_to_missing"] += outcome in check.MISSING
            counts["clean_to_fault"] += outcome in check.ERRORS
            counts["clean_wins_gained"] += ref["outcome"] != "success" and outcome == "success"
            counts["clean_wins_lost"] += ref["outcome"] == "success" and outcome != "success"
    return {
        "pair": parent["pair"],
        "slot": parent["slot"],
        "arm": request["arm"],
        "phase": parent["phase"],
        "gate": request["gate"],
        "phase_changed": int(touched),
        "only_faulting_phase": int(touched and len(funcs) == 1),
        "other_phases_changed": len(funcs) - int(touched),
        "text_remains": int(bool(matched)),
        "recurrences": len(recurring),
        **{
            k: counts[k]
            for k in (
                "another_fault",
                "same_statement_fault",
                "completed_misses",
                "insertions",
                "unobserved",
                "continued",
                "original_clean",
                "clean_to_missing",
                "clean_to_fault",
                "clean_wins_gained",
                "clean_wins_lost",
            )
        },
    }


def totals(rows):
    fields = (
        "phase_changed",
        "only_faulting_phase",
        "text_remains",
        "recurrences",
        "another_fault",
        "same_statement_fault",
        "completed_misses",
        "insertions",
        "unobserved",
        "continued",
        "original_clean",
        "clean_to_missing",
        "clean_to_fault",
        "clean_wins_gained",
        "clean_wins_lost",
    )
    return {
        "programs": len(rows),
        "parents_with_recurrence": sum(r["recurrences"] > 0 for r in rows),
        **{k: sum(r[k] for r in rows) for k in fields},
    }


def derive(results, out):
    tables, summary, sources, _ = check.files(results)
    diag, test, delta = (defaultdict(list) for _ in range(3))
    for target, name in ((diag, "diagnostics"), (test, "assessment"), (delta, "changes")):
        for t in tables[name]:
            if t["pair"]:
                target[int(t["pair"]), t["arm"]].append(t)
    info = {(int(r["pair"]), r["arm"]): r for r in tables["proposals"] if r["pair"]}
    parents, edits = [], []
    for i in range(1, summary["registered"]["parents"] + 1):
        k = i, "parent"
        base, text, recurs = original(diag[k], test[k], sources[info[k]["source"]]["definitions"])
        parents.append(base)
        for arm in p.ARMS:
            key = i, arm
            r = info[key]
            if r["policy"]:
                edits.append(
                    revision(
                        base,
                        text,
                        recurs,
                        sources[r["source"]]["definitions"],
                        r,
                        test[k],
                        test[key],
                        delta[key],
                    )
                )
    result = {
        "assessment": summary["receipts"]["test"],
        "parents": len(parents),
        "parents_with_recurrence": sum(r["recurrences"] > 0 for r in parents),
        "phases": dict(Counter(r["phase"] for r in parents)),
        **{
            k: sum(r[k] for r in parents)
            for k in (
                "screen_exceptions",
                "recurrences",
                "other_exceptions",
                "other_faults",
                "missing",
            )
        },
        "arms": {},
    }
    for arm in p.ARMS:
        group = [r for r in edits if r["arm"] == arm]
        result["arms"][arm] = {
            "runnable": totals(group),
            "adopted": totals([r for r in group if r["gate"] == "adopt"]),
        }
    _csv(out / "parents.csv", parents)
    if edits:
        _csv(out / "revisions.csv", edits)
    _json(out / "summary.json", result)
    return result


def build(results=p.HERE / "results", output=OUTPUT, *, verify=False):
    if not verify and (output.exists() or output.is_symlink()):
        raise FileExistsError("Use a new directory")
    with tempfile.TemporaryDirectory(dir=None if verify else output.parent) as tmp:
        dest = Path(tmp) / "computed"
        dest.mkdir()
        result = derive(results, dest)
        if verify:
            require(
                {f.name: f.read_bytes() for f in dest.iterdir()}
                == {f.name: f.read_bytes() for f in output.iterdir()},
                "source location tables",
            )
        else:
            dest.rename(output)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    print(json.dumps(build(verify=parser.parse_args().verify), indent=2))
