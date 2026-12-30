"""Reject a launcher-only or mismatched native distribution before publishing."""

import sys
import zipfile
from email.parser import BytesParser
from hashlib import file_digest
from pathlib import Path

from release import launcher_version


def check(dist: Path) -> None:
    (wheel,) = dist.glob("*.whl")
    with zipfile.ZipFile(wheel) as binary:
        (metadata,) = (p for p in binary.namelist() if p.endswith(".dist-info/METADATA"))
        info = BytesParser().parsebytes(binary.read(metadata))
        if info["Name"] != "pyzest" or info["Version"] != launcher_version():
            raise ValueError("unexpected distribution identity")
        if any(req.lower().startswith("rustest") for req in info.get_all("Requires-Dist", [])):
            raise ValueError("the engine must be bundled")
        for directory in (Path("launcher/src/pyzest"), Path("python/rustest")):
            for source in directory.rglob("*.py"):
                path = source.relative_to(directory.parent).as_posix()
                if source.read_bytes() != binary.read(path):
                    raise ValueError(f"wheel does not match {source}")
        if not any(
            path.startswith("rustest/rust.") and path.endswith((".so", ".pyd"))
            for path in binary.namelist()
        ):
            raise ValueError("native engine missing")
    with wheel.open("rb") as handle:
        checksum = file_digest(handle, "sha256").hexdigest()
    _ = wheel.with_suffix(".sha256").write_bytes(f"{checksum}  {wheel.name}\n".encode())


if __name__ == "__main__":
    check(Path(sys.argv[1]))
