"""Isolated source location pass. No name changes or execution."""

import ast
import json
import resource
import sys


def locate(text):
    tree = ast.parse(text)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            name, kind = node.arg, "parameter"
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            name, kind = node.id, "assignment"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name, kind = node.name, "function"
        elif isinstance(node, ast.ExceptHandler):
            name, kind = node.name, "exception"
        else:
            continue
        if name in ("robot", "trace", "V", "mem", "np"):
            found.append(
                {"symbol": name, "kind": kind, "line": node.lineno, "column": node.col_offset + 1}
            )
    return sorted(found, key=lambda r: (r["line"], r["column"]))[:60]


def unread(text):
    """Names of top-level helpers with no load in the syntax tree, even in dead code."""
    tree = ast.parse(text)
    loaded = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }
    return [
        {"symbol": node.name, "line": node.lineno}
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name != "act" and node.name not in loaded
    ]


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    data = sys.stdin.buffer.read(24577)
    if len(data) > 24576:
        raise SystemExit(1)
    inspect = unread if sys.argv[1:] == ["--helpers"] else locate
    print(json.dumps(inspect(data.decode("utf8"))))
