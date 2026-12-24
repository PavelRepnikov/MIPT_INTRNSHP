"""Instrument statements for a diagnostic shadow, with no execution during parsing."""

import ast
import json
import resource
import sys

# Six exact 20-bit words per step. The final 12 bits are for six camera helpers.
SLOTS = 108


def tag(stmt):
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        f, args = stmt.value.func, stmt.value.args
        if isinstance(f, ast.Name) and f.id == "trace":
            if args and isinstance(args[0], ast.Constant) and args[0].value == 255:
                return "trace255"
            return "debug"
    return None


def sites(tree):
    for root in tree.body:
        if not isinstance(root, ast.FunctionDef):
            continue
        for node in ast.walk(root):
            if isinstance(node, ast.If):
                yield node, "then", ast.dump(node.test)
                if node.orelse:
                    yield node, "else", ast.dump(node.test)
            elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return, ast.Expr)):
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                    continue
                label = tag(node)
                if label != "debug":
                    yield node, label or type(node).__name__, ast.dump(node)


class Enter(ast.NodeTransformer):
    def __init__(self, targets):
        self.targets = targets

    def visit(self, node):
        result = self.generic_visit(node)
        for group, i in self.targets.get(node, []):
            counter = ast.Expr(
                value=ast.Call(
                    func=ast.Name("__hit", ast.Load()), args=[ast.Constant(i)], keywords=[]
                )
            )
            ast.copy_location(counter, node)
            if group == "then":
                node.body.insert(0, counter)
            elif group == "else":
                node.orelse.insert(0, counter)
            else:
                return [counter, result]
        return result


def build(base, text):
    prior = {(k, value) for _, k, value in sites(ast.parse(base))}
    tree = ast.parse(text)
    eligible = [
        (node, k) for node, k, value in sites(tree) if k == "trace255" or (k, value) not in prior
    ]
    eligible.sort(key=lambda t: (t[0].lineno, t[0].col_offset, t[1]))
    probes = [s for s in eligible if s[1] == "trace255"][:SLOTS]
    pool = [s for s in eligible if s[1] != "trace255"]
    n = min(len(pool), SLOTS - len(probes))
    selected = probes + [pool[(2 * i + 1) * len(pool) // (2 * n)] for i in range(n)]
    outline = []
    targets = {}
    for i, (node, kind) in enumerate(selected):
        targets.setdefault(node, []).append((kind, i))
        outline.append({"kind": kind, "line": node.lineno, "column": node.col_offset})
    Enter(targets).visit(tree)
    output = ast.unparse(ast.fix_missing_locations(tree))
    return {"text": output, "eligible": len(eligible), "sites": outline}


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (192 << 20, 192 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parent, program = json.loads(sys.stdin.buffer.read(384 << 10))
    print(json.dumps(build(parent, program), ensure_ascii=False))
