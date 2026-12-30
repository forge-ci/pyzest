from pathlib import Path
import tomllib
import unittest

from release import candidate, version


class ReleaseTest(unittest.TestCase):
    def test_lint_targets(self):
        cargo = tomllib.loads(Path("Cargo.toml").read_text())
        ci = tomllib.loads(Path("ci.toml").read_text())
        declared = cargo["workspace"]["metadata"]["soldr"]["targets"]
        self.assertTrue(declared)
        self.assertCountEqual(declared, [spec["target"] for spec in ci["platforms"].values()])

    def test_versions(self):
        self.assertEqual(version("0.1.2", "0.1.2"), "0.1.2")
        for bad in ("0.1.1", "0.1.2-test", "0.1.2\n", "v0.1.2", "0.01.2"):
            with self.assertRaises(ValueError):
                version("0.1.2", bad)
        with self.assertRaises(ValueError):
            version("v0.1.2", "v0.1.2")

    def test_main_bump(self):
        self.assertTrue(candidate("0.1.9", "0.1.10", "refs/heads/main", False))
        self.assertFalse(candidate("0.1.9", "0.1.9", "refs/heads/main", False))
        self.assertFalse(candidate("0.1.9", "0.1.10", "refs/heads/topic", False))
        self.assertFalse(candidate("0.1.9", "0.1.10", "refs/heads/main", True))
        with self.assertRaises(ValueError):
            candidate("0.1.9", "0.1.8", "refs/heads/main", False)


if __name__ == "__main__":
    unittest.main()
