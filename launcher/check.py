"""Smoke-test an installed PyZest command and optionally a second binary."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class LauncherTest(unittest.TestCase):
    def test_commands(self):
        for command in filter(None, ["pyzest", os.environ.get("PYZEST_BINARY")]):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "test_good.py").write_text("def test_ok(): assert True\n")
                (root / "test_bad.py").write_text("def test_bad(): assert False\n")
                for args, expected in [
                    (["test_good.py"], 0),
                    (["-n", "2"], 1),
                    (["--workers=auto"], 2),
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
