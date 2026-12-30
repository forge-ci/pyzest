"""Native rehearsal for the installed launchers and checkout-built engine."""

import json
import os
import subprocess
import sys
from pathlib import Path


def run(*command: str) -> None:
    subprocess.run(command, check=True)


def build_launcher() -> Path:
    """Use the build's own artifact path, including any target triple and suffix."""
    output = subprocess.check_output(
        [
            "soldr",
            "cargo",
            "build",
            "--locked",
            "-p",
            "pyzest",
            "-j",
            "2",
            "--message-format=json-render-diagnostics",
        ],
        encoding="utf-8",
    )
    (binary,) = (
        Path(event["executable"])
        for event in map(json.loads, output.splitlines())
        if event["reason"] == "compiler-artifact"
        and event["target"]["name"] == "pyzest"
        and event["executable"]
    )
    print(f"Testing launcher at {binary}", flush=True)
    return binary.resolve(strict=True)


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
    os.environ["PYZEST_BINARY"] = str(build_launcher())
    dist = Path("target/native-wheels")
    run(sys.executable, "ci/wheel.py", str(dist))
    (wheel,) = dist.glob("*.whl")
    run(
        "uv",
        "run",
        "--no-project",
        "--isolated",
        "--with",
        str(wheel),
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
