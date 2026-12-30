"""Check the shipped package before release."""

from pathlib import Path
import sys
import tarfile
import zipfile


def check(dist: Path) -> None:
    (wheel,) = dist.glob("*.whl")
    (sdist,) = dist.glob("*.tar.gz")
    with zipfile.ZipFile(wheel) as binary, tarfile.open(sdist) as source:
        for name in ("__init__.py", "__main__.py", "platforms/__init__.py"):
            path = f"pyzest/{name}"
            contents = binary.read(path)
            member = source.extractfile(f"{sdist.name.removesuffix('.tar.gz')}/src/{path}")
            if member is None or contents != member.read():
                raise ValueError(f"wheel and sdist disagree on {path}")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
