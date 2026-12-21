"""Locate and mark reads of V in a diagnostic copy. Run under -IBS with tight limits."""

import ast
import json
import resource
import sys


def variant(test):
    """Recognize only a direct equality. Leave complex predicates uninterpreted."""
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
        a, b = test.left, test.comparators[0]
        if isinstance(a, ast.Constant):
            a, b = b, a
        if (
            isinstance(a, ast.Name)
            and a.id == "V"
            and isinstance(b, ast.Constant)
            and type(b.value) is int
            and b.value in (1, 2)
        ):
            return b.value
    return None


class Mark(ast.NodeTransformer):
    def __init__(self, tree):
        self.sites = []
        self.roles = {}
        for node in ast.walk(tree):
            role = variant(node)
            if role:
                for n in (node.left, node.comparators[0]):
                    if isinstance(n, ast.Name):
                        self.roles[n] = "eq" + str(role)

    def visit_Name(self, node):
        if node.id == "V" and isinstance(node.ctx, ast.Load):
            return self.mark(node, self.roles.get(node, "other"), node)
        return node

    def mark(self, node, kind, value):
        idx = len(self.sites)
        self.sites.append({"line": node.lineno, "byte": node.col_offset, "kind": kind})
        if len(self.sites) > 60:
            raise ValueError("too many sites")
        return ast.Call(ast.Name("__seen_v", ast.Load()), [ast.Constant(idx), value], [])

    def visit_If(self, node):
        simple = variant(node.test) == 1
        self.generic_visit(node)
        if simple:
            node.body.insert(0, ast.Expr(self.mark(node, "entered", ast.Constant(None))))
        return node

    def visit_IfExp(self, node):
        simple = variant(node.test) == 1
        self.generic_visit(node)
        if simple:
            node.body = self.mark(node, "entered", node.body)
        return node


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    data = sys.stdin.buffer.read(24577)
    if len(data) > 24576:
        raise SystemExit(1)
    tree = ast.parse(data.decode("utf8"))
    visitor = Mark(tree)
    visitor.visit(tree)
    print(json.dumps({"sites": visitor.sites, "text": ast.unparse(tree) + "\n"}))
