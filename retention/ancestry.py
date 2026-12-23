"""Explore explicit reference, exclusive token overlap and shared command prefixes."""

import argparse
import io
import tokenize
from collections import defaultdict
from pathlib import Path

import numpy as np

from discovery import collect
from discovery.design import check
from search import logs

from . import archive, dataset, export, plan

N = 12
IGNORE = {
    tokenize.ENCODING,
    tokenize.COMMENT,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.NEWLINE,
    tokenize.NL,
    tokenize.ENDMARKER,
}


def code(text):
    """Only tokenize previously admitted source. Never execute it."""
    return tuple(
        tok.string
        for tok in tokenize.generate_tokens(io.StringIO(text).readline)
        if tok.type not in IGNORE
    )


def spans(tokens):
    for i in range(len(tokens) - N + 1):
        yield i, tokens[i : i + N]


def attribution(child, sources):
    index = defaultdict(set)
    for name, text in sources.items():
        for _, window in spans(code(text)):
            index[window].add(name)
    covered = {k: set() for k in sources}
    tokens = code(child)
    for i, window in spans(tokens):
        owners = index.get(window)
        if owners and len(owners) == 1:
            covered[next(iter(owners))].update(range(i, i + N))
    return len(tokens), {k: len(v) for k, v in covered.items()}


def prefix(a, b):
    if a is None or b is None:
        return None
    n = min(len(a), len(b))
    if n == 0:
        return 0
    diff = np.abs(np.asarray(a[:n]) - np.asarray(b[:n]))
    indices = np.flatnonzero((diff > 1e-5).any(axis=1))
    return int(indices[0]) if indices.size else n


def vote(a, b):
    if a is None or b is None:
        return "missing"
    if a == b:
        return "tie"
    return "recommended" if a > b else "other"


def panel(root, path, unit, rows):
    variants = dataset.versions(rows)
    actions = {}
    folder = root / path / "fork" / unit["task"]
    for k, (_, v) in variants.items():
        group = []
        for seed in unit["panels"]["fork"]:
            packet = logs.read(collect.path_for(folder, v["policy"], seed))
            check(
                packet["binding"]["policy"] == v["policy"] and packet["binding"]["seed"] == seed,
                "motion binding",
            )
            item = packet["result"]
            group.append(item["episode"]["actions"] if item else None)
        actions[k] = group
    return actions


def behavior(a, b):
    data = [prefix(x, y) for x, y in zip(a, b, strict=True)]
    if None in data or len(data) != plan.SIZES["fork"]:
        return None, None
    return sum(data), sum(x == y for x, y in zip(a, b, strict=True))


def unit_rows(root, path, unit, rows, donor, files):
    actions = panel(root, path, unit, rows)
    for pair in unit["pairs"]:
        for name in pair["send"]:
            row = rows[name]
            other = next(k for k in pair["send"] if k != name)
            ref, alt = row["parent"], rows[other]["parent"]
            req = files[f"{path}/requests/{name}/request.json"]
            sources = {
                k: donor if k == "X" else rows[k]["text"]
                for k in req["shown"]
                if k not in req["cuts"]
            }
            tokens = None
            coverage = {}
            own = vs = exact = other_exact = None
            if row["versions"]:
                tokens, coverage = attribution(row["text"], sources)
                own, exact = behavior(actions[name + ".0"], actions[ref])
                vs, other_exact = behavior(actions[name + ".0"], actions[alt])
            a, b = (coverage.get(k[0]) for k in (ref, alt))
            yield {
                **dataset.metadata(path, unit),
                "turn": pair["turn"],
                "arm": row["arm"],
                "name": name,
                "recommended": ref,
                "alternative": alt,
                "different": int(ref != alt),
                "different_code": int(ref[0] != alt[0]),
                "accepted": int(bool(row["versions"])),
                "reported": export.parent(
                    row,
                    dataset.versions({k: v for k, v in rows.items() if v["turn"] < pair["turn"]}),
                ),
                "tokens": tokens,
                "recommended_overlap": a,
                "alternate_overlap": b,
                "donor_overlap": coverage.get("X"),
                "mentions_X": export.transfer(row),
                "code_vote": vote(a, b) if ref[0] != alt[0] else "same",
                "recommended_prefix": own,
                "alternate_prefix": vs,
                "whole_recommended": exact,
                "whole_alternate": other_exact,
                "motion_vote": vote(own, vs) if ref != alt else "same",
            }


def generate(root):
    dataset.chain(root, "fork")
    cases = {c["case"]: c for c in logs.read(archive.FILE)["cases"]}
    data = []
    for path, unit, _seal, rows in dataset.panels(root, "fork"):
        donor = cases[unit["donor"]]["cards"]["hold"]["text"]
        files = {
            f"{path}/requests/{n}/request.json": logs.read(
                root / path / "requests" / n / "request.json"
            )
            for p in unit["pairs"]
            for n in p["send"]
        }
        data.extend(unit_rows(root, path, unit, rows, donor, files))
    check(len(data) == plan.CAP, "all generation slots")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--out", type=Path, default=export.OUT)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    data = generate(args.root)
    export.write(args.out, "descent", data, args.save)
    print("Different sources", sum(x["different_code"] for x in data))
    for k in ("code_vote", "motion_vote"):
        print(
            k,
            {
                v: sum(r[k] == v for r in data)
                for v in ("recommended", "other", "tie", "same", "missing")
            },
        )


if __name__ == "__main__":
    main()
