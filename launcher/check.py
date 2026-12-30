"""Smoke-test an installed PyZest command and optionally a second binary."""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pyzest
from pyzest.platforms import _quota_limit


class LauncherTest(unittest.TestCase):
    def test_precedence(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(pyzest, "_auto_workers", return_value=3),
        ):
            self.assertEqual(pyzest.worker_args([]), ["-n", "3"])
            os.environ["PYZEST_WORKERS"] = "1"
            self.assertEqual(pyzest.worker_args([]), ["-n", "1"])
            self.assertEqual(pyzest.worker_args(["-nauto"]), ["-n", "3"])
            os.environ["PYZEST_WORKERS"] = "auto"
            self.assertEqual(pyzest.worker_args(["-n2"]), ["-n", "2"])
            self.assertEqual(pyzest.worker_args(["--", "-n0"]), ["-n", "3", "--", "-n0"])

    def test_stock_invocation(self):
        # Keep the bare command equivalent to an explicit automatic width.
        # In particular, do not inject selection, fail-fast or fallback flags.
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(pyzest, "_auto_workers", return_value=2),
            patch.object(sys, "argv", ["pyzest"]),
            patch("rustest.cli.main", return_value=1) as engine,
        ):
            self.assertEqual(pyzest.main(), 1)
            engine.assert_called_once_with(["-n", "2"])
            self.assertEqual(pyzest.worker_args(["-n", "auto"]), ["-n", "2"])

    def test_nested_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            member = root / "membership"
            member.write_text("0::/parent/child")
            (root / "parent/child").mkdir(parents=True)
            (root / "parent/cpu.max").write_text("250000 100000")
            (root / "parent/child/cpu.max").write_text("max 100000")
            self.assertEqual(_quota_limit(8, member, root), 2)
            self.assertEqual(_quota_limit(1, member, root), 1)
            (root / "cpu.max").write_text("50000 100000")
            self.assertEqual(_quota_limit(8, member, root), 1)

    def test_unreadable_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing"
            self.assertEqual(_quota_limit(7, missing, missing), 7)

    def test_interpreter_override(self):
        binary = os.environ.get("PYZEST_BINARY")
        if binary is None:
            self.skipTest("requires Rust launcher")
        with tempfile.TemporaryDirectory() as directory:
            missing = (Path(directory) / "missing").as_posix()
            result = subprocess.run(
                [binary, "--version"],
                env=dict(os.environ, PYZEST_PYTHON=missing),
                cwd=directory,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(missing, result.stderr)

    def test_small_boundaries(self):
        from pyzest.small import try_small

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / "test_plain.py"
            args = [path.name]
            good = "def test_one(): assert 1 == 1\n"
            with contextlib.chdir(directory), patch("pyzest.small._plugins", return_value=False):
                path.write_text(good)
                self.assertEqual(try_small(args), 0)
                path.write_text(good.replace("==", "!="))
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(try_small(args), 1)
                for extra in (
                    "def setup_module(): assert False",
                    "def test_fixture(tmp_path): pass",
                    "import pytest",
                    "async def test_async(): pass",
                    "def test_other(): yield 1",
                    "def test_one(): pass",
                    "def testWithoutUnderscore(): assert False",
                ):
                    path.write_text(good + extra)
                    self.assertIsNone(try_small(args), extra)
                path.write_text(good)
                self.assertIsNone(try_small([path.name + "::missing"]))
                self.assertIsNone(try_small(args * 2))
                with patch("pyzest.small._plugins", return_value=True):
                    self.assertIsNone(try_small(args))
                Path("conftest.py").write_text("raise AssertionError")
                self.assertIsNone(try_small(args))

    def test_commands(self):
        for command in filter(None, ["pyzest", os.environ.get("PYZEST_BINARY")]):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "test_good.py").write_text("def test_ok(): assert True\n")
                (root / "test_bad.py").write_text("def test_bad(): assert False\n")
                (root / "test_bad_sub.py").write_text(
                    "import unittest\n"
                    "class Cases(unittest.TestCase):\n"
                    "    def test_bad(self):\n"
                    "        for i in range(3):\n"
                    "            with self.subTest(i=i):\n"
                    "                if i == 0: self.skipTest('first')\n"
                    "                self.assertNotEqual(i, 1)\n"
                )
                (root / "empty").mkdir()
                (root / "broken.py").write_text("def test_invalid(\n")
                for args, expected in [
                    (["empty"], 5),
                    (["test_bad_sub.py"], 1),
                    (["test_good.py", "broken.py"], 2),
                    (["test_good.py"], 0),
                    (["-n", "2", "test_good.py", "test_bad.py"], 1),
                    (["--workers=auto", "test_bad.py"], 1),
                    (["-n", "auto", "test_good.py"], 0),
                    (["--numprocesses", "logical", "test_good.py"], 0),
                    (["-nwrong"], 2),
                    (["-n0"], 2),
                ]:
                    result = subprocess.run(
                        [command, *args],
                        cwd=root,
                        env=dict(os.environ, PYZEST_PYTHON=sys.executable, PYZEST_WORKERS="1"),
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                    if expected == 1:
                        self.assertIn("test_bad", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
