"""Run isolated, self-contained synchronous functions in the fresh CLI process."""

import ast
import os
import sys


_CONFIG = frozenset(
    (
        "conftest.py",
        "__init__.py",
        "pyproject.toml",
        "pytest.ini",
        ".pytest.ini",
        "pytest.toml",
        ".pytest.toml",
        "setup.cfg",
        "tox.ini",
        "rustest.toml",
    )
)
_PURE = frozenset(
    (
        "abs",
        "all",
        "any",
        "bool",
        "dict",
        "enumerate",
        "float",
        "int",
        "len",
        "list",
        "max",
        "min",
        "range",
        "reversed",
        "round",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
        "zip",
    )
)


def _plugins() -> bool:
    for location in sys.path:
        if not os.path.isdir(location or "."):
            if os.path.exists(location):
                return True
            continue
        with os.scandir(location or ".") as entries:
            for entry in entries:
                if not entry.name.endswith((".dist-info", ".egg-info")):
                    continue
                try:
                    with open(os.path.join(entry.path, "entry_points.txt"), "rb") as stream:
                        if b"pytest11" in stream.read():
                            return True
                except FileNotFoundError:
                    continue
    return False


def _configured() -> bool:
    directory = os.getcwd()
    while True:
        if any(os.path.lexists(os.path.join(directory, name)) for name in _CONFIG):
            return True
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent


def _functions(module: "ast.Module") -> list[str] | None:
    names: list[str] = []
    for node in module.body:
        if not isinstance(node, ast.FunctionDef):
            return None
        if (
            not node.name.startswith("test_")
            or node.name in names
            or node.decorator_list
            or node.returns
            or node.type_params
            or node.args.args
            or node.args.posonlyargs
            or node.args.kwonlyargs
            or node.args.vararg
            or node.args.kwarg
        ):
            return None
        names.append(node.name)
    if not 0 < len(names) <= 32:
        return None
    for part in ast.walk(module):
        if isinstance(part, ast.Name) and part.id.startswith("__"):
            return None
        if isinstance(
            part,
            (
                ast.Import,
                ast.ImportFrom,
                ast.Attribute,
                ast.Yield,
                ast.YieldFrom,
                ast.Global,
                ast.Nonlocal,
                ast.ClassDef,
                ast.AsyncFunctionDef,
                ast.Lambda,
                ast.Return,
                ast.Try,
                ast.TryStar,
                ast.Raise,
                ast.With,
                ast.While,
                ast.NamedExpr,
            ),
        ):
            return None
        if isinstance(part, ast.FunctionDef) and part not in module.body:
            return None
        if isinstance(part, ast.Call) and (
            not isinstance(part.func, ast.Name) or part.func.id not in _PURE
        ):
            return None
    return names


def try_small(args: list[str]) -> int | None:
    if not args or len(args) > 8 or sys.flags.optimize or sys.gettrace() or sys.getprofile():
        return None
    if any(key.startswith(("PYTEST_", "RUSTEST_", "PYZEST_")) for key in os.environ):
        return None
    path = args[0].partition("::")[0]
    if not path.startswith("test_") or not path.endswith(".py") or os.path.basename(path) != path:
        return None
    if not path[:-3].isidentifier():
        return None
    selected = [arg.removeprefix(path + "::") for arg in args]
    if args != [path] and (
        len(set(selected)) != len(args) or any(not arg.startswith(path + "::") for arg in args)
    ):
        return None
    try:
        if os.path.islink(path) or not os.path.isfile(path) or _configured():
            return None
        with open(path, "rb") as stream:
            source = stream.read(16385)
        if len(source) > 16384:
            return None

        tree = ast.parse(source, path)
        names = _functions(tree)
        if names is None:
            return None
        tests = [name for name in names if name.startswith("test_")]
        if args == [path]:
            selected = tests
        if not selected or len(selected) > 8 or not set(selected).issubset(tests):
            return None
        if _plugins():
            return None
        code = compile(tree, path, "exec", dont_inherit=True)
    except (OSError, SyntaxError, ValueError, RecursionError):
        return None

    import time
    from types import ModuleType

    start = time.perf_counter()
    module = ModuleType(path[:-3])
    exec(code, vars(module))
    failed = 0
    for name in selected:
        try:
            getattr(module, name)()
        except Exception:
            import traceback

            failed += 1
            print(f"FAILED {path}::{name}", file=sys.stderr)
            traceback.print_exc()
    passed = len(selected) - failed
    summary = [f"{failed} failed"] if failed else []
    if passed:
        summary.append(f"{passed} passed")
    print(f"{', '.join(summary)} in {time.perf_counter() - start:.2f}s")
    return int(bool(failed))
