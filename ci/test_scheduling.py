"""Keep PyZest build entrypoints on Soldr's automatic scheduling policy."""

import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SchedulingTests(unittest.TestCase):
    def test_no_consumer_limits(self) -> None:
        limits = re.compile(
            r"\b(?:CARGO_BUILD_JOBS|RAYON_NUM_THREADS|PYTHON_CPU_COUNT|RUST_TEST_THREADS|"
            r"SOLDR_JOBS|SOLDR_ADAPTIVE_ADMISSION|ZCCACHE_MAX_PARALLEL_COMPILES)\b"
            r"|(?<!\w)(?:-j\d*|--jobs|--test-threads|-Zthreads)\b"
            r"|pyzest -n \d"
        )
        for path in [
            *ROOT.glob(".github/**/*.yml"),
            *ROOT.glob(".github/**/*.yaml"),
            *ROOT.glob("ci/*.sh"),
            ROOT / "pyproject.toml",
            ROOT / ".pre-commit-config.yaml",
            ROOT / "scripts/record_demos.py",
            ROOT / "ci/native.py",
            ROOT / "ci/wheel.py",
            ROOT / "push",
        ]:
            with self.subTest(path=path):
                self.assertNotRegex(path.read_text(encoding="utf-8"), limits)

    def test_developer_commands(self) -> None:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        poe = project["tool"]["poe"]
        self.assertEqual(poe["executor"]["type"], "simple")
        for name in (".pre-commit-config.yaml", "pyproject.toml", "scripts/record_demos.py"):
            with self.subTest(path=name):
                source = (ROOT / name).read_text(encoding="utf-8")
                self.assertNotRegex(source, r'entry: cargo |"cargo fmt"|uv build|uv run maturin')
                self.assertNotIn('"run", "maturin"', source)


if __name__ == "__main__":
    unittest.main()
