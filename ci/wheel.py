"""Stage only tracked inputs for one native PyZest wheel."""

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def build(destination: Path, options: list[str]) -> None:
    output = destination.resolve()
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        files = subprocess.check_output(
            [
                "git",
                "ls-files",
                "-z",
                "Cargo.toml",
                "Cargo.lock",
                "rust-toolchain.toml",
                "src",
                "crates",
                "launcher",
                "python/rustest",
                "LICENSE",
            ],
            text=True,
        )
        for name in files.split("\0"):
            if name:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                _ = shutil.copyfile(name, path)
        for name in ("pyproject.toml", "README.md"):
            _ = shutil.copyfile(root / "launcher" / name, root / name)
        _ = shutil.copytree(root / "launcher/src/pyzest", root / "python/pyzest")
        subprocess.run(
            [
                "soldr",
                "maturin",
                "build",
                "--locked",
                "--release",
                "--out",
                str(output),
                "--interpreter",
                sys.executable,
                *options,
            ],
            cwd=root,
            check=True,
        )


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2:])
