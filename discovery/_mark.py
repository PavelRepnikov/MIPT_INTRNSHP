"""Locate direct trace calls or instrument returns without executing a proposal."""

import ast
import json
import resource
import sys


class Locations(ast.NodeTransformer):
    def __init__(self):
        self.lines = set()

    def visit_FunctionDef(self, node):
        # A nested helper is not the top-level controller, even if it is named act.
        return node

    def visit_Return(self, node):
        if node.value is not None:
            self.lines.add(node.lineno)
            node.value = ast.Call(
                func=ast.Name(id="__record_output", ctx=ast.Load()),
                args=[ast.Constant(value=node.lineno), node.value],
                keywords=[],
            )
        return node


def mark(text, *, signals=False):
    tree = ast.parse(text, "<policy>")
    (act,) = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "act"]
    if signals:
        # A trace through an alias still works, but has no reliable call site.
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "trace"
            ):
                node.func.id = "__capture"
                node.args.insert(0, ast.Constant(value=node.lineno))
    marks = Locations()
    marks.generic_visit(act)
    return {"lines": sorted(marks.lines), "text": ast.unparse(tree) + "\n"}


def sites(text):
    rows = []
    for node in ast.walk(ast.parse(text, "<policy>")):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != "trace":
            continue
        arg = node.args[0] if node.args else None
        value = arg.value if isinstance(arg, ast.Constant) else None
        tag = value if type(value) is int and 1 <= value <= 255 else None
        rows.append((node.lineno, tag))
    return sorted(rows, key=lambda x: x[0])


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    data = sys.stdin.buffer.read(24577)
    if len(data) > 24576:
        raise SystemExit(1)
    text = data.decode("utf-8")
    result = (
        sites(text)
        if sys.argv[1:] == ["--sites"]
        else mark(text, signals=sys.argv[1:] == ["--signals"])
    )
    print(json.dumps(result, ensure_ascii=True))
