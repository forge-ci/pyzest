"""Keep PyZest build entrypoints on Soldr's automatic scheduling policy."""

import ast
import re
import shlex
import subprocess
import sys
import tomllib
import unittest
from collections.abc import Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ci/check.sh runs before the wheel is installed. Always test the checkout.
sys.path.insert(0, str(ROOT / "launcher/src"))

# Check command examples as well as executable code. The published rustest
# try-it example targets a user's own project, not this checkout.
OVERRIDE = re.compile(
    r"\b(?:CARGO_BUILD_JOBS|RAYON_NUM_THREADS|PYTHON_CPU_COUNT|RUST_TEST_THREADS|"
    r"SOLDR_JOBS|SOLDR_ADAPTIVE_ADMISSION|SOLDR_NATIVE_CACHE|ZCCACHE_DISABLE|"
    r"ZCCACHE_FRONTEND_JOBS|ZCCACHE_MAX_PARALLEL_COMPILES|RUSTC_WRAPPER|"
    r"RUSTC_WORKSPACE_WRAPPER|CARGO_BUILD_RUSTC_(?:WORKSPACE_)?WRAPPER|SOLDR_RUSTC_WRAPPER)\b"
    # Cargo accepts signed nonzero counts (negative means relative to CPU count)
    # and clusters like -qj+2. Keep separate, quoted and computed arguments covered.
    r"""|(?<![\w-])-[qrv]*j(?=[\s$'"=]|[+-]?0*[1-9][0-9]*\b)"""
    r"|(?<!\w)(?:--jobs|--test-threads|-Z\s*threads)\b"
    r"|--config(?:=|\s+)['\"]?build\.jobs\s*="
    r"|\bsoldr\b.*?--no-cache\b"
    r"|^\s*(?:build-)?cache:\s*['\"]?false\b"
    r"|(?<!soldr )\b(?:cargo (?:build|test|check|fmt|clippy|run)|maturin (?:develop|build))\b"
    # A local project install invokes Maturin. Installing a staged wheel is safe.
    r"""|\bpip3? install\b[^;&|]*?[\s=]['"]?\./?(?:\[[^\]]+\])?(?=$|[\s'";&|`])"""
    r"|\buv build\b"
    r"|\buv run (?![^;&|`]*?--(?:no-sync|no-project|only-group)\b|--with rustest rustest\b)"
    r"|\buv sync\b(?![^;&|`]*?--no-install-project\b)"
)
CARGO_SETTING = re.compile(r"(?:^|[.{,\s])(?:jobs|rustc-(?:workspace-)?wrapper)\s*=", re.M)


# Keep Soldr admission and compiler caching automatic. Review new tool settings
# here, alongside the full-LTO backend and pinned Dylint toolchain exceptions.
ALLOWED_ENV = {
    "SOLDR_CODEGEN_BACKEND": {"llvm"},
    "SOLDR_COMMAND_OUTPUT_TIMEOUT_SECS": {"300"},
    "SOLDR_DYLINT_TOOLCHAIN": {"nightly-2026-11-13"},
    "SOLDR_MATURIN_PROVISIONER": {"binary"},
    "SOLDR_CACHE_ENABLED": {"1", "true"},
    "PYZEST_WORKERS": {"auto", "logical"},
}

# Shell exports, workflow env mappings and Python environment assignments.
SETTING = re.compile(r"""\b([A-Z][A-Z0-9_]*)\b['"]?\]?\s*[:=]\s*['"]?([\w$-]+)""")


def environment_errors(settings: Iterable[tuple[str, object]]) -> list[str]:
    errors: list[str] = []
    for key, value in settings:
        if key.startswith(("SOLDR_", "ZCCACHE_")) or key == "PYZEST_WORKERS":
            if not isinstance(value, str) or value not in ALLOWED_ENV.get(key, set()):
                errors.append(f"unapproved operational setting: {key}")
    return errors


def command_args(source: str, *, python: bool) -> Iterator[list[str]]:
    if python:
        # Keep Python argument boundaries, including a nonliteral sys.executable.
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, (ast.List, ast.Tuple, ast.Call)):
                expressions = node.args if isinstance(node, ast.Call) else node.elts
                yield [
                    arg.value
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                    else "<expression>"
                    for arg in expressions
                ]
        return
    for line in source.splitlines():
        if "pyzest" not in line and "PYZEST_BINARY" not in line:
            continue
        # A quoted Actions run scalar wraps the entire shell command.
        line = line.strip().removeprefix("- ").removeprefix("run:").strip()
        if len(line) > 1 and line[0] == line[-1] and line[0] in {"'", '"'}:
            line = line[1:-1]
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";&|")
        lexer.whitespace_split = True
        args: list[str] = []
        try:
            for token in lexer:
                if token in {";", "&&", "||", "|", "&"}:
                    yield args
                    args = []
                else:
                    args.append(token)
        except ValueError:
            continue  # Incomplete shell fragment.
        yield args


def check_defaults(source: str, *, python: bool) -> list[str]:
    from pyzest import parse_worker_args

    errors = environment_errors(SETTING.findall(source))
    for args in command_args(source, python=python):
        for i, arg in enumerate(args):
            if arg.rsplit("/", 1)[-1] in {"pyzest", "pyzest.exe", "$PYZEST_BINARY"}:
                count, _ = parse_worker_args(args[i + 1 :])
                if count not in {"auto", "logical"}:
                    errors.append("fixed PyZest worker count")
                break
    return errors


def violations(path: Path, source: str) -> list[str]:
    # Join consecutive string arguments, including multiline subprocess argv.
    commands = re.sub(r"""['"],\s*['"]""", " ", source)
    commands = commands.replace("\\\n", " ")
    errors = [line.strip() for line in commands.splitlines() if OVERRIDE.search(line)]
    if path.name in {"config", "config.toml", "Cargo.toml"} and CARGO_SETTING.search(source):
        errors.append("Cargo build override")
    if path.parent.name == ".cargo" and path.name in {"config", "config.toml"}:
        errors.extend(environment_errors(SETTING.findall(source)))
    if path.name == "pyproject.toml":
        poe = tomllib.loads(source).get("tool", {}).get("poe", {})
        errors.extend(environment_errors(poe.get("env", {}).items()))
        for task in poe.get("tasks", {}).values():
            if isinstance(task, str):
                command = task
            else:
                errors.extend(environment_errors(task.get("env", {}).items()))
                command = task.get("cmd", "")
            errors.extend(check_defaults(command, python=False))
    elif path.suffix in {".yaml", ".yml", ".sh"} or path.name == "push":
        # Actions folds equally indented run lines into a single shell command.
        commands = re.sub(
            r"run: *>[-+]? *\n( +)([^\n]+(?:\n\1\S[^\n]*)*)",
            lambda match: " ".join(match[2].split()),
            commands,
        )
        errors.extend(check_defaults(commands, python=False))
    elif path.as_posix().endswith("python/tests/helpers.py") or (
        path.parent.name in {"ci", "scripts"}
        and path.suffix == ".py"
        and not path.name.startswith(("bench_", "test_"))
    ):
        errors.extend(check_defaults(source, python=True))
    return errors


class SchedulingTests(unittest.TestCase):
    def test_no_consumer_limits(self) -> None:
        tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True)
        paths = {ROOT / name for name in tracked.split("\0") if name}
        paths.update((ROOT / ".cargo").glob("config*"))
        for path in sorted(paths):
            if path == Path(__file__).resolve() or path.is_relative_to(ROOT / "conformance/corpus"):
                continue
            if path.suffix not in {".md", ".py", ".rs", ".sh", ".toml", ".yaml", ".yml"}:
                if path.name not in {"push", "config"}:
                    continue
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertEqual(violations(path, path.read_text(encoding="utf-8")), [])

    def test_developer_commands(self) -> None:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(project["tool"]["poe"]["executor"]["type"], "simple")

    def test_poe_environment(self) -> None:
        path = Path("pyproject.toml")
        project = """
[tool.poe]
env.PYZEST_PYTHON = "python"
[tool.poe.tasks]
build.cmd = "soldr maturin build --locked --release --sdist --out dist"
build.env.SOLDR_CODEGEN_BACKEND = "llvm"
"""
        self.assertEqual(violations(path, project), [])
        for section, prefix in (("tool.poe", ""), ("tool.poe.tasks", "build.")):
            for key, value in (
                ("SOLDR_CACHE_ENABLED", "0"),
                ("SOLDR_LINT_PARALLELISM", "1"),
                ("PYZEST_WORKERS", "1"),
            ):
                with self.subTest(section=section, key=key):
                    header = f"[{section}]"
                    setting = f'{prefix}env.{key} = "{value}"'
                    changed = project.replace(header, f"{header}\n{setting}", 1)
                    self.assertTrue(violations(path, changed))

    def test_lint_admission(self) -> None:
        path = Path("ci/lint.sh")
        command = 'soldr lint rust --workspace --locked --check --cross-dylint "$@"'
        self.assertEqual(violations(path, command), [])
        self.assertTrue(violations(path, f"SOLDR_LINT_PARALLELISM=1 {command}"))

    def test_scoped_controls(self) -> None:
        for command in (
            "cargo-registry-cache: false",
            'enable-cache: "false"',
            'uv pip install --python "$env/bin/python" "$dist"/*.whl',
            "uv pip install ./dist/pyzest.whl",
            "pyzest --workers=auto conformance/tests",
            "soldr cargo build -p pyzest\npytest -n 2",
            "uv pip install pytest",
            "pyzest --numprocesses logical conformance/tests",
            'soldr cargo build --config "build.target-dir=target"',
            "enable-cache: false",
            "uv sync --frozen --no-install-project",
            "uv run --no-sync soldr maturin develop --locked",
            '["soldr", "cargo", "build"]',
        ):
            with self.subTest(command=command):
                self.assertEqual(violations(Path("ci.yml"), command), [])

    def test_worker_policy(self) -> None:
        workflow = Path(".github/workflows/conformance.yml")
        for option in (
            "-n 1",
            "-n1",
            "-n=1",
            "--workers 1",
            "--workers=1",
            "--numprocesses 1",
            "--numprocesses=1",
            '-n "$COUNT"',
        ):
            with self.subTest(option=option):
                command = f"python -m pyzest {option} conformance/tests -v"
                self.assertTrue(violations(workflow, command))
        for command in (
            "pyzest -n1 --workers=auto",
            "pyzest -- -n=1",
            "pyzest -n=logical",
            'PYZEST_WORKERS: "auto"',
            "export PYZEST_WORKERS=logical",
            "export SOLDR_CACHE_ENABLED=1",
            "pyzest tests && pytest -n 2",
        ):
            with self.subTest(command=command):
                self.assertEqual(violations(workflow, command), [])
        for name in ("README.md", "launcher/check.py", "ci/bench_runner.py"):
            self.assertEqual(violations(Path(name), "PYZEST_WORKERS=1 pyzest -n=1"), [])

    def test_short_cargo_jobs(self) -> None:
        path = Path("ci/check.sh")
        for option in ("-j2", "-j+2", "-j-1", "-j+02", "-j=-1", "-qj+2", "-rj-1"):
            with self.subTest(option=option):
                self.assertTrue(violations(path, f"soldr cargo build {option} --locked -p pyzest"))
        for option in ("-jbad", "-j+0", "-j-0", "--message-format=json"):
            with self.subTest(option=option):
                self.assertEqual(violations(path, f"soldr cargo build {option}"), [])

    def test_entrypoint_overrides(self) -> None:
        for name, command in (
            (".cargo/config.toml", '[env]\nSOLDR_CACHE_ENABLED = "0"'),
            ("ci/check.sh", "export SOLDR_CACHE_ENABLED=0"),
            ("ci.yml", "run: >-\n  python -m pyzest\n  -n=1 tests"),
            ("python/tests/helpers.py", 'os.environ["SOLDR_CACHE_ENABLED"] = "0"'),
            ("pyproject.toml", '[tool.poe.tasks]\ntests = "pyzest -n=1 tests"'),
            (".github/workflows/conformance.yml", 'PYZEST_WORKERS: "1"'),
            ("ci/check.sh", "export PYZEST_WORKERS=2"),
            ("ci.yml", 'run: "python -m pyzest --workers=3 tests"'),
            ("ci.yml", 'SOLDR_CACHE_ENABLED: "false"'),
            ("ci/native.py", 'os.environ["PYZEST_WORKERS"] = "2"'),
            ("ci/native.py", '["python", "-m", "pyzest", "-n=1", "tests"]'),
            ("ci/check.sh", 'soldr cargo build -j "$(nproc)" --release'),
            ("ci/check.sh", 'soldr cargo build -j"$JOBS"'),
            ("ci/native.py", '"--config", "build.jobs=2"'),
            ("ci/lint.sh", "soldr cargo test --config='build.jobs = 2'"),
            (".github/actions/soldr/action.yml", 'build-cache: "false"'),
            (".github/workflows/conformance.yml", "pyzest --workers=1 conformance/tests"),
            ("ci/check.sh", "python -m pyzest -v --numprocesses 2 tests"),
            ("ci/check.sh", "pyzest -n2 tests"),
            ("ci/lint.sh", "uv pip install -e ."),
            ("ci/lint.sh", 'python -m pip install ".[dev]"'),
        ):
            with self.subTest(command=command):
                self.assertTrue(violations(Path(name), command))

    def test_reject_overrides(self) -> None:
        for command in (
            "ZCCACHE_DISABLE=1",
            "SOLDR_NATIVE_CACHE=0",
            "ZCCACHE_FRONTEND_JOBS=1",
            "soldr cargo build --no-cache",
            "soldr cargo build -j 2",
            "soldr cargo build --jobs 2",
            "RUSTFLAGS=--jobs-frontend=1",
            "build-cache: false",
            "uv sync --frozen",
            "uv run pytest && uv run --no-sync pytest",
            "uv run python -m conformance --collect",
            '["uv", "run", "python"]',
            '["maturin", "develop"]',
            "[build]\njobs = 2",
        ):
            with self.subTest(command=command):
                self.assertTrue(violations(Path(".cargo/config.toml"), command))


if __name__ == "__main__":
    unittest.main()
