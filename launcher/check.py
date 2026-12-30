"""Smoke-test an installed PyZest command and optionally a second binary."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import pyzest


class LauncherTest(unittest.TestCase):
    def test_precedence(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(pyzest, "_auto_workers", return_value=3):
            self.assertEqual(pyzest.worker_args([]), ["-n", "3"])
            os.environ["PYZEST_WORKERS"] = "1"
            self.assertEqual(pyzest.worker_args([]), ["-n", "1"])
            self.assertEqual(pyzest.worker_args(["-nauto"]), ["-n", "3"])
            os.environ["PYZEST_WORKERS"] = "auto"
            self.assertEqual(pyzest.worker_args(["-n2"]), ["-n", "2"])
            self.assertEqual(pyzest.worker_args(["--", "-n0"]), ["-n", "3", "--", "-n0"])

    def test_nested_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            member = root / "membership"
            member.write_text("0::/parent/child")
            (root / "parent/child").mkdir(parents=True)
            (root / "parent/cpu.max").write_text("250000 100000")
            (root / "parent/child/cpu.max").write_text("max 100000")
            self.assertEqual(pyzest._quota_limit(8, member, root), 2)
            self.assertEqual(pyzest._quota_limit(1, member, root), 1)
            (root / "cpu.max").write_text("50000 100000")
            self.assertEqual(pyzest._quota_limit(8, member, root), 1)

    def test_commands(self):
        for command in filter(None, ["pyzest", os.environ.get("PYZEST_BINARY")]):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "test_good.py").write_text("def test_ok(): assert True\n")
                (root / "test_bad.py").write_text("def test_bad(): assert False\n")
                for args, expected in [
                    (["test_good.py"], 0),
                    (["-n", "2"], 1),
                    (["--workers=auto"], 1),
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
