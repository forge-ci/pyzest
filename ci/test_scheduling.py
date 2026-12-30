"""Keep PyZest build entrypoints on Soldr's automatic scheduling policy."""

import re
import subprocess
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Check command examples as well as executable code. The published rustest
# try-it example targets a user's own project, not this checkout.
OVERRIDE = re.compile(
    r"\b(?:CARGO_BUILD_JOBS|RAYON_NUM_THREADS|PYTHON_CPU_COUNT|RUST_TEST_THREADS|"
    r"SOLDR_JOBS|SOLDR_ADAPTIVE_ADMISSION|SOLDR_NATIVE_CACHE|ZCCACHE_DISABLE|"
    r"ZCCACHE_FRONTEND_JOBS|ZCCACHE_MAX_PARALLEL_COMPILES|RUSTC_WRAPPER|"
    r"RUSTC_WORKSPACE_WRAPPER|CARGO_BUILD_RUSTC_(?:WORKSPACE_)?WRAPPER|SOLDR_RUSTC_WRAPPER)\b"
    # Match the option itself, including computed values such as -j "$(nproc)".
    r"""|(?<![\w-])-j(?=[\s\d$'"=])"""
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


FIXED_WORKERS = re.compile(
    r"""\bpyzest\s+(?:[^;&|]*?\s)?(?:-n\s*|--(?:workers|numprocesses)[=\s]+)['"]?[\d$]"""
)


def violations(path: Path, source: str) -> list[str]:
    # Join consecutive string arguments, including multiline subprocess argv.
    commands = re.sub(r"""['"],\s*['"]""", " ", source)
    commands = commands.replace("\\\n", " ")
    errors = [line.strip() for line in commands.splitlines() if OVERRIDE.search(line)]
    if path.name in {"config", "config.toml", "Cargo.toml"} and CARGO_SETTING.search(source):
        errors.append("Cargo build override")
    if path.suffix in {".yaml", ".yml", ".sh"} and any(
        FIXED_WORKERS.search(line) for line in commands.splitlines()
    ):
        errors.append("fixed PyZest worker count")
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

    def test_entrypoint_overrides(self) -> None:
        for name, command in (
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
