"""Instrument the outer act's return sites, without importing or executing a proposal."""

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


def mark(text):
    tree = ast.parse(text, "<policy>")
    (act,) = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "act"]
    marks = Locations()
    marks.generic_visit(act)
    return {"lines": sorted(marks.lines), "text": ast.unparse(tree) + "\n"}


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    data = sys.stdin.buffer.read(24577)
    if len(data) > 24576:
        raise SystemExit(1)
    print(json.dumps(mark(data.decode("utf-8")), ensure_ascii=True))
