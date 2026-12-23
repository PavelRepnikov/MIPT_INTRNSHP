"""Locate the actual code shared exclusively with a cross-task example in a prompt.

This is a second, standard-library implementation of donor attribution. It emits
readable excerpts for review and checks their coverage against descent.csv.
"""

import io
import tokenize
from collections import defaultdict

from . import check

WIDTH = 12


def tokens(text):
    return [
        (t.string, t.start[0], t.end[0])
        for t in tokenize.generate_tokens(io.StringIO(text).readline)
        if t.type
        not in {
            tokenize.ENCODING,
            tokenize.COMMENT,
            tokenize.NL,
            tokenize.NEWLINE,
            tokenize.INDENT,
            tokenize.DEDENT,
            tokenize.ENDMARKER,
        }
    ]


def words(seq):
    return tuple(t[0] for t in seq)


def windows(seq):
    for i in range(len(seq) - WIDTH + 1):
        yield i, words(seq[i : i + WIDTH])


def matches(child, donor, others):
    """Match contiguous windows, retaining child and donor line numbers.

    Prefer a longest run and the earliest donor position on ties. Windows
    shared with any local source break the run. A single child token can
    be in two excerpts, e.g. when a phrase spans an adjacent statement.
    Only count it once.
    """
    child, donor = tokens(child), tokens(donor)
    local = {w for source in others for _, w in windows(tokens(source))}
    index = defaultdict(list)
    for j, w in windows(donor):
        if w not in local:
            index[w].append(j)
    starts = {i: index[w] for i, w in windows(child) if w in index}
    covered = set()
    excerpts = []
    for i, positions in starts.items():
        if i + WIDTH - 1 in covered:
            continue
        best_j, best_length = None, 0
        for j in positions:
            delta = 1
            while j + delta in starts.get(i + delta, ()):
                delta += 1
            length = WIDTH + delta - 1
            if length > best_length:
                best_j, best_length = j, length
        j, n = best_j, best_length
        check.require(n >= WIDTH and words(child[i : i + n]) == words(donor[j : j + n]), "donor")
        excerpts.append(
            {
                "child": [child[i][1], child[i + n - 1][2]],
                "donor": [donor[j][1], donor[j + n - 1][2]],
                "text": " ".join(words(child[i : i + n])),
                "tokens": n,
            }
        )
        covered.update(range(i, i + n))
    return len(covered), excerpts


def locate(req, rows, card, child, comparison):
    shown = set(req["shown"]) - set(req["cuts"])
    value = comparison["donor_overlap"]
    if "X" not in shown or not child["versions"]:
        check.require(value == "", "no donor comparison")
        return None
    local = [rows[key]["text"] for key in sorted(shown - {"X"})]
    prompt = req["body"]["messages"][1]["content"]
    check.require(
        all(s.strip() and s.strip() in prompt for s in [card["text"], *local]),
        "source shown verbatim",
    )
    count, samples = matches(child["text"], card["text"], local)
    check.require(str(count) == value, "transfer token coverage")
    return samples
