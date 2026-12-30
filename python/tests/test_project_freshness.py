"""Fresh project imports in separate worker processes across rapid edits."""

import json
import os
from pathlib import Path
import py_compile
import subprocess
import sys

import pytest


@pytest.mark.parametrize("fixture", [False, True], ids=["helper", "conftest"])
@pytest.mark.parametrize("delta", [0, 10_000_000], ids=["same-time", "same-second"])
def test_project_source_beats_stale_timestamp_bytecode(
    tmp_path: Path, fixture: bool, delta: int
) -> None:
    if fixture:
        module = tmp_path / "conftest.py"
        source = "import pytest\n@pytest.fixture\ndef value(): return 0\n"
        test = "def test_it(value): assert value == 0\n"
    else:
        module = tmp_path / "helper.py"
        source = "value = 0\n"
        test = "import helper\ndef test_it(): assert helper.value == 0\n"
    (tmp_path / "test_it.py").write_text(test)
    stamp = 1_700_000_000_000_000_000
    module.write_text(source)
    os.utime(module, ns=(stamp, stamp))
    # Another program may have already created a conventional timestamp pyc.
    py_compile.compile(
        str(module), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP
    )

    def check(expected: int, *args: str) -> None:
        report = tmp_path / "report.json"
        report.write_text("")
        proc = subprocess.run(
            [sys.executable, "-m", "rustest", "-n1", "--report-json", str(report), *args, "."],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == expected, proc.stdout + proc.stderr
        data = json.loads(report.read_text())
        assert data["exit_code"] == expected
        assert [(item["id"], item["status"]) for item in data["tests"]] == [
            ("test_it.py::test_it", "failed" if expected else "passed")
        ]

    check(0)
    check(0)
    module.write_text(source.replace("0", "1"))
    os.utime(module, ns=(stamp + delta, stamp + delta))
    check(1)
    check(1, "-p", "no:cacheprovider")


def test_project_loader_respects_import_boundaries(tmp_path: Path) -> None:
    # Run outside pytest's own assertion finder, with a higher-priority
    # custom finder and a simulated dependency installed inside the project.
    (tmp_path / "plain.py").write_text("answer = 1\n")
    (tmp_path / "custom.py").write_text("answer = 2\n")
    deps = tmp_path / ".venv" / "site-packages"
    deps.mkdir(parents=True)
    (deps / "installed.py").write_text("answer = 3\n")
    script = """
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import spec_from_loader
from rustest import _assertion_rewrite

class Custom(SourceFileLoader):
    def get_code(self, fullname):
        return compile("answer = 4", self.path, "exec")

class Finder:
    def find_spec(self, name, path, target=None):
        if name == "custom":
            return spec_from_loader(name, Custom(name, "custom.py"))

sys.meta_path.insert(0, Finder())
sys.path.insert(0, ".venv/site-packages")
hook = _assertion_rewrite.install_hook(None, rootdir=".")
import plain, custom, installed
assert (plain.answer, custom.answer, installed.answer) == (1, 4, 3)
assert type(installed.__loader__) is SourceFileLoader
assert isinstance(custom.__loader__, Custom)
assert hook.find_spec("json") is None
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
