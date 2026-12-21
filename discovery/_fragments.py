"""Syntax fingerprints in a bounded subprocess. Treat generated source as data only."""

import ast
import builtins
import hashlib
import json
import resource
import sys

FIXED = {"np", "mem", "robot", "trace", "V"} | set(vars(builtins))
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
IDENTIFIERS = {
    ast.Name: "id",
    ast.arg: "arg",
    ast.FunctionDef: "name",
    ast.AsyncFunctionDef: "name",
    ast.ClassDef: "name",
    ast.ExceptHandler: "name",
    ast.alias: "asname",
    ast.MatchAs: "name",
    ast.MatchStar: "name",
    ast.MatchMapping: "rest",
}


def fingerprint(statements, mask):
    """First-occurrence renaming within one segment, without inferring data flow."""
    names = {}

    def symbol(text):
        if text is None or text in FIXED:
            return text
        return names.setdefault(text, len(names))

    def visit(node):
        if type(node) is list:
            return [visit(child) for child in node]
        if not isinstance(node, ast.AST):
            if mask and type(node) in (int, float, complex):
                return type(node).__name__
            return repr(node)
        fields = []
        for field, value in ast.iter_fields(node):
            if field == IDENTIFIERS.get(type(node)):
                item = symbol(value)
            elif isinstance(node, (ast.Global, ast.Nonlocal)) and field == "names":
                item = [symbol(v) for v in value]
            else:
                item = visit(value)
            fields.append((field, item))
        return (type(node).__name__, fields)

    return hashlib.sha256(repr(visit(statements)).encode()).hexdigest()


def segments(tree):
    for fn in ast.walk(tree):
        if not isinstance(fn, FUNCTIONS):
            continue
        if fn.name != "act":
            yield fn.body
        for node in ast.walk(fn):
            for _, items in ast.iter_fields(node):
                if type(items) is list and len(items) >= 4 and isinstance(items[0], ast.stmt):
                    for i in range(len(items) - 3):
                        yield items[i : i + 4]


def extract(source):
    tree = ast.parse(source)
    raw = source.encode().splitlines()
    result = []
    used = set()
    for block in segments(tree):
        first, last = block[0], block[-1]
        key = (first.lineno, first.col_offset, last.end_lineno, last.end_col_offset)
        if key in used:
            continue
        used.add(key)
        lines = raw[first.lineno - 1 : last.end_lineno]
        lines[-1] = lines[-1][: last.end_col_offset]
        lines[0] = lines[0][first.col_offset :]
        text = [r.decode().strip() for r in lines]
        code = [s for s in text if s and not s.startswith("#")]
        result.append(
            {
                "start": first.lineno,
                "end": last.end_lineno,
                "lines": len(code),
                "chars": sum(map(len, code)),
                "nodes": sum(1 for stmt in block for _ in ast.walk(stmt)),
                "renamed": fingerprint(block, False),
                "numeric": fingerprint(block, True),
            }
        )
    return result


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (192 << 20, 192 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    payload = sys.stdin.buffer.read(24577)
    if len(payload) > 24576:
        raise SystemExit(1)
    try:
        blocks = extract(payload.decode())
    except (SyntaxError, ValueError, UnicodeError, RecursionError):
        blocks = None
    print(json.dumps(blocks, separators=(",", ":")))
