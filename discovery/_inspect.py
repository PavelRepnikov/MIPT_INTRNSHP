"""Static inspection only, invoked with -IBS under resource limits."""

import ast
import builtins
import hashlib
import json
import resource
import symtable
import sys

MAX_SOURCE = 24 * 1024
INPUTS = {"np", "robot", "mem", "trace", "V"}
BANNED = {
    "open",
    "input",
    "print",
    "breakpoint",
    "eval",
    "exec",
    "compile",
    "globals",
    "locals",
    "vars",
    "setattr",
    "getattr",
    "delattr",
    "help",
    "exit",
    "quit",
    "dir",
    "license",
    "credits",
    "copyright",
    "memoryview",
}
AVAILABLE = {n for n in vars(builtins) if not n.startswith("_")} - BANNED
ROBOT = {
    "fk",
    "ik",
    "move",
    "point_cloud",
    "box_pose",
    "gripper",
    "OPEN",
    "CLOSE",
    "landmarks",
    "track_peg",
    "track_piece",
    "hook",
}


def names(table, declared):
    for symbol in table.get_symbols():
        key = symbol.get_name()
        if key in INPUTS and (symbol.is_assigned() or symbol.is_parameter()):
            raise ValueError(f"{key} is provided by the worker and cannot be rebound")
        if (
            symbol.is_global()
            and symbol.is_referenced()
            and key not in declared | AVAILABLE | INPUTS
        ):
            raise ValueError(f"Unknown name {key[:42]} in {table.get_name()[:42]}")
    for child in table.get_children():
        names(child, declared)


def inspect(source):
    tree = ast.parse(source, "<policy>")
    declared = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        if isinstance(stmt, ast.FunctionDef):
            key = stmt.name
            if key == "act":
                args = stmt.args
                if (
                    len(args.posonlyargs + args.args) != 1
                    or args.kwonlyargs
                    or args.vararg
                    or args.kwarg
                    or args.defaults
                ):
                    raise ValueError("Define act(obs) with one argument")
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            key = stmt.targets[0].id
            if key == "act":
                raise ValueError("Use def act(obs)")
        else:
            raise ValueError(
                f"line {stmt.lineno}: use only functions or named assignments at module level"
            )
        if key in declared or key in INPUTS or key in BANNED or key.startswith("__"):
            raise ValueError(f"Duplicate or reserved global {key[:42]}")
        declared.add(key)
    if "act" not in declared:
        raise ValueError("Missing def act(obs)")
    used = set()
    helpers = []
    calls = set()
    branches = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            helpers.append(node.name[:60])
            if node.decorator_list:
                raise ValueError(f"line {node.lineno}: remove decorators")
        if isinstance(node, ast.Name):
            if node.id in BANNED or node.id.startswith("__"):
                raise ValueError(f"line {node.lineno}: unavailable name {node.id[:42]}")
            if isinstance(node.ctx, ast.Load):
                used.add(node.id)
        if isinstance(node, (ast.If, ast.IfExp, ast.Match, ast.While, ast.For)):
            branches += 1
        if isinstance(
            node,
            (
                ast.Import,
                ast.ImportFrom,
                ast.ClassDef,
                ast.AsyncFunctionDef,
                ast.Await,
                ast.Yield,
                ast.YieldFrom,
                ast.Global,
            ),
        ):
            raise TypeError(
                f"line {node.lineno}: {type(node).__name__} unavailable, use mem for state"
            )
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or not isinstance(node.ctx, ast.Load):
                raise ValueError(f"line {node.lineno}: only public attribute reads")
            if isinstance(node.value, ast.Name) and node.value.id == "robot":
                if node.attr not in ROBOT:
                    raise ValueError(f"line {node.lineno}: unknown robot.{node.attr[:40]}")
                calls.add(node.attr)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            owner = node.func.value
            if isinstance(owner, ast.Name) and owner.id == "robot":
                if node.func.attr == "move" and len(node.args) > 3:
                    raise ValueError(f"line {node.lineno}: pass grip= as a keyword in robot.move")
                if (
                    node.func.attr in {"box_pose", "point_cloud"}
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                ):
                    raise ValueError(f"line {node.lineno}: use a camera object from obs.cameras")
    names(symtable.symtable(source, "<policy>", "exec"), declared)
    compile(tree, "<policy>", "exec")  # syntax checks only

    def digest():
        return hashlib.sha256(ast.dump(tree).encode()).hexdigest()

    identity = digest()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) in (float, int, complex):
            node.value = 0
    return {
        "identity": identity,
        "without_numbers": digest(),
        "variants": 3 if "V" in used else 1,
        "probe": "trace" in used,
        "functions": helpers[:64],
        "branches": branches,
        "robot": sorted(calls),
    }


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        raw = sys.stdin.buffer.read(MAX_SOURCE + 1)
        if len(raw) > MAX_SOURCE:
            raise ValueError("Source exceeds 24 KiB")
        result = inspect(raw.decode("utf8"))
    except SyntaxError as exc:
        result = {"error": f"syntax on line {exc.lineno}: {exc.msg[:100]}"}
    except (ValueError, TypeError) as exc:
        result = {"error": str(exc)[:160]}
    except (MemoryError, RecursionError):
        result = {"error": "source too complex"}
    print(json.dumps(result))
