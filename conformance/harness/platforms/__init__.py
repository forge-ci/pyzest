"""Virtual environment layout for real-suite probes."""

import os
from pathlib import Path


def interpreter(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
