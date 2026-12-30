import unittest

from platform_boundary import probes


class PlatformBoundary(unittest.TestCase):
    def test_aliases_and_inactive_code(self):
        self.assertEqual(probes("import sys as s\nif False: print(s.platform)"), ["s.platform"])
        self.assertEqual(len(probes("import os\nx = os.name\ny = os.name")), 2)
        self.assertEqual(len(probes("from sys import platform as host")), 1)
        self.assertEqual(len(probes("from ctypes import wintypes")), 1)

    def test_inert_examples(self):
        self.assertEqual(probes('"""sys.platform"""\n# os.name\n'), [])


if __name__ == "__main__":
    unittest.main()
