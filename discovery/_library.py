"""Inspect admitted function definitions or insert entry markers. Never run model code."""

import ast
import builtins
import json
import re
import resource
import symtable
import sys

INPUTS = {"robot", "mem", "np", "V", "trace"}


def references(scope):
    names = {s.get_name() for s in scope.get_symbols() if s.is_global() and s.is_referenced()}
    for child in scope.get_children():
        names.update(references(child))
    return names


def simple(fn):
    args = fn.args
    params = [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]
    defaults = [*args.defaults, *args.kw_defaults]
    return (
        re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,63}", fn.name)
        and not fn.decorator_list
        and not fn.returns
        and not fn.type_params
        and not any(p.annotation for p in params if p)
        and all(value is None or isinstance(value, ast.Constant) for value in defaults)
    )


def functions(text, tree):
    """Call only for code that has already passed normal admission."""
    source = text.splitlines()
    declared = {s.targets[0].id for s in tree.body if isinstance(s, ast.Assign)}
    functions = [s for s in tree.body if isinstance(s, ast.FunctionDef)]
    available = set(vars(builtins)).difference(declared, (fn.name for fn in functions)) | INPUTS
    symbols = symtable.symtable(text, "<policy>", "exec")
    tables = {(s.get_name(), s.get_lineno()): s for s in symbols.get_children()}
    dependencies = {}
    records = {}
    for fn in functions:
        if fn.name == "act" or not simple(fn):
            continue
        table = tables[fn.name, fn.lineno]
        dependencies[fn.name] = references(table) - available
        # The candidate formatter standardizes newlines. Keep all lexical
        # content of the original definition, including internal comments.
        block = "\n".join(source[fn.lineno - 1 : fn.end_lineno]).rstrip()
        records[fn.name] = {
            "source": block,
            "start": fn.lineno,
            "end": fn.end_lineno,
        }
    usable = {}
    for name, record in records.items():
        needed = {name}
        pending = [name]
        while pending:
            current = pending.pop()
            if current not in dependencies:
                break
            extra = dependencies[current] - needed
            needed.update(extra)
            pending.extend(extra)
        else:
            usable[name] = {**record, "needs": sorted(needed - {name})}
    return usable


def instrument(tree, names):
    if not 1 <= len(names) <= 60 or len(set(names)) != len(names):
        raise ValueError("Invalid function set")
    marked = set()
    for fn in tree.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in names and fn.name != "act":
            mark = ast.Expr(
                value=ast.Call(
                    func=ast.Name("__helper_entry", ast.Load()),
                    args=[ast.Constant(value=names.index(fn.name))],
                    keywords=[],
                )
            )
            fn.body.insert(int(ast.get_docstring(fn) is not None), mark)
            marked.add(fn.name)
    if marked != set(names):
        raise ValueError("Unknown function")
    return ast.unparse(ast.fix_missing_locations(tree)) + "\n"


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (192 << 20, 192 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    raw = sys.stdin.buffer.read(24577)
    if len(raw) > 24576:
        raise SystemExit(1)
    source = raw.decode()
    tree = ast.parse(source, "<policy>")
    if sys.argv[1:]:
        data = instrument(tree, sys.argv[1:])
    else:
        data = functions(source, tree)
    print(json.dumps(data, ensure_ascii=True, separators=(",", ":")))
