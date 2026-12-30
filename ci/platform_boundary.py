"""Check executable Python syntax, including aliases and inactive branches."""

import ast
from collections import Counter
from pathlib import Path
import tomllib

NATIVE = {"msvcrt", "winreg", "ctypes", "fcntl", "resource", "termios", "pwd", "grp"}
PROBES = {
    "sys.platform",
    "os.name",
    "os.sched_getaffinity",
    "os.uname",
    "os.fork",
    "platform.system",
    "platform.machine",
    "platform.uname",
    "ctypes.windll",
}
ROOTS = ("launcher", "python/rustest", "tests", "ci", "conformance/harness", "conformance/tests")


def os_path(name: str) -> str:
    return f"/{name}/"


def probes(source: str) -> list[str]:
    tree = ast.parse(source)
    aliases = {}
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = alias.name
                if isinstance(node, ast.ImportFrom) and node.module is not None:
                    name = f"{node.module}.{name}"
                aliases[alias.asname or alias.name] = name
                if name.split(".")[0] in NATIVE or name in PROBES:
                    hits.append(ast.unparse(node))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            name = node.value.id
            if f"{aliases.get(name, name)}.{node.attr}" in PROBES:
                hits.append(ast.unparse(node))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            match node.args:
                case [ast.Name(id=name), ast.Constant(value=str(attr)), *_]:
                    if (
                        node.func.id in {"hasattr", "getattr"}
                        and f"{aliases.get(name, name)}.{attr}" in PROBES
                    ):
                        hits.append(ast.unparse(node))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if (node.value + "/").startswith((os_path("proc"), os_path("sys/fs/cgroup"))):
                hits.append(repr(node.value))
    return hits


def inventory() -> list[str]:
    allow = tomllib.loads(Path("ci.toml").read_text())["allow"]["platform-code"]
    found = []
    for root in ROOTS:
        for path in Path(root).rglob("*.py"):
            if "target" in path.parts or any(
                path.is_relative_to(p.removesuffix("/**")) for p in allow if p.endswith("/**")
            ):
                continue
            for probe, count in Counter(probes(path.read_text(encoding="utf-8"))).items():
                found.extend(f"{path.as_posix()}\t{probe}\t{i}" for i in range(count))
    return sorted(found)


if __name__ == "__main__":
    actual = inventory()
    expected = Path("ci/platform-baseline.txt").read_text().splitlines()
    if actual != expected:
        for hit in sorted(set(expected) ^ set(actual)):
            print("new" if hit in actual else "stale", hit)
        raise SystemExit("Platform inventory changed. Move new probes into platforms/.")
