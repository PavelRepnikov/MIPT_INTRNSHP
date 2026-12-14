"""Parse generated source in a bounded subprocess. Never execute it."""

import ast
import builtins
import hashlib
import json
import resource
import symtable
import sys

PHASES = ("perceive", "grasp", "transport", "place")
ARGS = ("obs", "mem", "tick", "cycle")
MAX_BYTES = 18 * 1024
_FORBIDDEN = {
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
}
_ALLOWED = {"np", "robot"} | {
    key for key in vars(builtins) if not key.startswith("_") and key not in _FORBIDDEN
}
_FIELDS = {
    "obs": {"qpos", "qvel", "cameras"},
    "robot": {
        "fk",
        "ik",
        "move",
        "point_cloud",
        "box_pose",
        "gripper",
        "OPEN",
        "CLOSE",
        "landmarks",
        "peg_opening",
        "track_peg",
        "track_piece",
        "hook",
    },
}


def check_names(table):
    for symbol in table.get_symbols():
        name = symbol.get_name()
        if symbol.is_global() and symbol.is_referenced() and name not in _ALLOWED:
            raise ValueError(f"{table.get_name()}: undefined or unavailable name {name[:48]}")
        if name == "np" and (symbol.is_imported() or symbol.is_free()) and not symbol.is_assigned():
            continue
        if name in {"np", "robot"} and not symbol.is_global():
            raise ValueError(f"{table.get_name()}: cannot rebind {name}")
    for child in table.get_children():
        check_names(child)


def check_call(call):
    match call.func:
        case ast.Attribute(value=ast.Name(id="robot"), attr=helper):
            pass
        case _:
            return
    if helper in ("box_pose", "point_cloud"):
        camera = next((kw.value for kw in call.keywords if kw.arg == "camera"), None)
        if call.args:
            camera = call.args[0]
        if isinstance(camera, ast.Constant):
            raise ValueError(
                f"line {call.lineno}: robot.{helper} needs a camera object such as "
                "obs.cameras['base_camera'], never a camera name"
            )
    if helper == "move" and len(call.args) > 3:
        raise ValueError(f"line {call.lineno}: pass grip= as a keyword in robot.move")


def inspect_source(source):
    tree = ast.parse(source, "<candidate>")
    functions = {}
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or fn.name not in PHASES:
            raise ValueError(f"line {fn.lineno}: only the four phase definitions may be top-level")
        if fn.name in functions:
            raise ValueError(f"duplicate phase {fn.name}")
        args = fn.args
        if (
            tuple(a.arg for a in args.args) != ARGS
            or args.posonlyargs
            or args.kwonlyargs
            or args.vararg
            or args.kwarg
            or args.defaults
            or fn.decorator_list
            or fn.returns
            or fn.type_params
            or any(a.annotation for a in args.args)
        ):
            raise ValueError(f"expected plain def {fn.name}({', '.join(ARGS)})")
        functions[fn.name] = fn
    missing = [name for name in PHASES if name not in functions]
    if missing:
        raise ValueError("missing phase definitions: " + ", ".join(missing))

    forbidden = (
        ast.Global,
        ast.Nonlocal,
        ast.ClassDef,
        ast.AsyncFunctionDef,
        ast.Await,
        ast.Yield,
        ast.YieldFrom,
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            check_call(node)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            # The worker already loaded NumPy and exposes this exact alias.
            if isinstance(node, ast.Import) and [(a.name, a.asname) for a in node.names] == [
                ("numpy", "np")
            ]:
                continue
            raise TypeError(
                f"line {node.lineno}: remove imports, np and robot are already supplied"
            )
        if isinstance(node, forbidden):
            raise TypeError(f"line {node.lineno}: {type(node).__name__} is unavailable")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or not isinstance(node.ctx, ast.Load):
                raise ValueError(f"line {node.lineno}: use only public attribute reads")
            if isinstance(node.value, ast.Name):
                fields = _FIELDS.get(node.value.id)
                if fields and node.attr not in fields:
                    raise ValueError(
                        f"line {node.lineno}: unknown {node.value.id}.{node.attr[:48]}"
                    )
    check_names(symtable.symtable(source, "<candidate>", "exec"))
    # Parsing alone accepts invalid control flow such as break outside a loop.
    # Check it here in the bounded parser, never execute the resulting code.
    compile(tree, "<candidate>", "exec")
    # Ignore top-level ordering, comments, formatting and location information.
    canonical = [ast.dump(functions[name]) for name in PHASES]
    return {
        "digest": hashlib.sha256("\n".join(canonical).encode()).hexdigest(),
        "phases": {
            name: {
                "hash": hashlib.sha256(body.encode()).hexdigest(),
                "start": functions[name].lineno,
                "end": functions[name].end_lineno,
            }
            for name, body in zip(PHASES, canonical, strict=True)
        },
    }


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (160 << 20, 160 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        text = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(text) > MAX_BYTES:
            raise ValueError("source exceeds length limit")
        result = inspect_source(text.decode())
    except SyntaxError as exc:
        result = {"error": f"syntax on line {exc.lineno}: {exc.msg[:100]}"}
    except (TypeError, ValueError) as exc:
        result = {"error": str(exc)[:160]}
    except (MemoryError, RecursionError):
        result = {"error": "source is too complex"}
    print(json.dumps(result))
