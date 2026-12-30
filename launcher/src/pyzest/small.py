"""Run isolated, self-contained synchronous functions in the fresh CLI process."""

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


def _configured() -> bool:
    directory = os.getcwd()
    while True:
        if any(os.path.lexists(os.path.join(directory, name)) for name in _CONFIG):
            return True
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent


def _functions(source: bytes, path: str) -> list[str] | None:
    import ast

    module = ast.parse(source, path)
    names: list[str] = []
    for node in module.body:
        if not isinstance(node, ast.FunctionDef):
            return None
        if (
            node.name in names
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
        names = _functions(source, path)
        if names is None:
            return None
        tests = [name for name in names if name.startswith("test_")]
        if args == [path]:
            selected = tests
        if not selected or len(selected) > 8 or not set(selected).issubset(tests):
            return None
        code = compile(source, path, "exec", dont_inherit=True)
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
