"""Native rehearsal for the installed launchers and checkout-built engine."""

import os
from pathlib import Path
import subprocess
import sys
import sysconfig


def run(*command: str) -> None:
    subprocess.run(command, check=True)


def main() -> None:
    # uv runs this in the native project environment. Use its interpreter
    # and dynamic library directory for embedded CPython in Rust tests.
    python = Path(sys.executable)
    os.environ.update(PYO3_PYTHON=str(python), RUSTEST_TEST_PYTHON=str(python))
    lib = str(Path(sys.base_prefix) / "lib")
    for key, directory in (
        ("PATH", sys.base_prefix),
        ("LD_LIBRARY_PATH", lib),
        ("DYLD_LIBRARY_PATH", lib),
    ):
        os.environ[key] = os.pathsep.join(filter(None, [directory, os.environ.get(key)]))
    run("soldr", "cargo", "build", "--locked", "-p", "pyzest", "-j", "2")
    suffix = sysconfig.get_config_var("EXE") or ""
    binary = Path("target", "debug", f"pyzest{suffix}").absolute()
    os.environ["PYZEST_BINARY"] = str(binary)
    run(
        "uv",
        "run",
        "--no-project",
        "--isolated",
        "--with",
        "./launcher",
        "python",
        "launcher/check.py",
    )
    run("soldr", "maturin", "develop", "--locked")
    run(
        "soldr",
        "cargo",
        "test",
        "-p",
        "rustest-core",
        "--lib",
        "--locked",
        "--no-default-features",
        "--",
        "fnmatch",
        "expand_vars",
        "separator_pattern",
        "a_worker_that_cannot_spawn",
        "grandchildren",
        "ctrl_c",
        "capitalised_test_directory",
        "normcase_kelvin",
        "--test-threads=1",
    )


if __name__ == "__main__":
    main()
